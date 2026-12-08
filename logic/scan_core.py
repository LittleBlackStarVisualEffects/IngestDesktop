"""Folder scanning without Qt: walk, sequences, pairing, tags, presets, metadata.

ScanCore holds the whole scan (see its docstring for the order of operations).
It reports through `events` callbacks - {"progress": fn(current, total),
"status_text": fn(str), "finished": fn(items), "item_updated": fn(item),
"metadata_done": fn(), "canceled": fn(), "log": fn(str)} - so it runs in a
plain thread, a CLI or core.Session.

logic.scanner.ImageScanner is the same class on a QThread: the callbacks become
Qt signals and it also makes the preview images the views show.
"""
import os
from logic.settings import value
import time
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

from utils import get_all_files, generate_video_thumbnail, evaluate_preset, calculate_thumbnail_time
from logic.items import ImageItem
from logic.metadata import get_image_info_metadata
from logic import paths as item_paths
from logic.seqparse import split_name, frame_range_info, format_frame
from logic.tag_parser import parse_item_tags
from logic.pairing import PairIndex, footage_stem, footage_id, strip_suffixes, unpair_key, unpaired_set, VIDEO_EXTS


def sequence_key(file_path, base, ext, version):
    """Identity of a sequence/still independent of which frame represents it."""
    return (os.path.normcase(os.path.normpath(os.path.dirname(file_path))),
            os.path.normcase(base), ext.lower(), version)


class ScanCore:
    """Scan a folder and build ImageItems.

    Order of operations
    -------------------
    Phase 1 (fast, items are shown as soon as it ends):
      1. walk the folder, drop ignored / drawing-cache / generated-thumbnail files
      2. group image files into sequences (logic/seqparse.py rules)
      3. per item: parse version + tags from the name (logic/tag_parser.py)
      4. per item: pick the preset (may use the label), fill preset fields
      5. per item: existing review/thumbnail on disk, file times, preview image
      -> emit `finished(items)`  (name kept for compatibility; this is NOT QThread.finished)
    Phase 2 (background):
      6. ffprobe/oiiotool metadata per item (timeout per call, not per scan),
         video thumbnails, video frame range, thumbnail time
      -> emit `item_updated(item)` per item, then `metadata_done()`
    Grouping / review pairing is done by the main window after phase 1, with the
    final tags, so it is never computed from half-filled items.
    """

    def __init__(self, directory, recursive=True, version_regex=r"([._]v|v)(\d+)",
                 thumbnail_size=150, age_source="Modification Date",
                 detect_sequences=True, seq_thumb_frame="Middle",
                 extensions=None, presets=None,
                 stills_start_frame=1001, stills_end_frame=1001,
                 video_start_from_tc=False, video_start_frame=1001,
                 ffmpeg_path="ffmpeg.exe", ffprobe_path="ffprobe.exe",
                 oiiotool_path="oiiotool.exe", ocio_config="", stills_thumb_same=True,
                 thumb_suffix="_thumbnail", thumb_format=".jpg",
                 thumb_location="Relative to Source Folder", thumb_location_path="_thumbs",
                 timeout=6, default_fps=25.0, use_fps_from_metadata=True,
                 drawing_cache_location="relative to source folder",
                 drawing_cache_path="_drawcache",
                 ignore_enabled=True, ignore_text="", config=None, pair_existing_media=True,
                 events=None):
        self.directory = directory
        self.recursive = recursive
        self.version_regex = version_regex
        self.thumbnail_size = thumbnail_size
        self.age_source = age_source
        self.detect_sequences = detect_sequences
        self.seq_thumb_frame = seq_thumb_frame
        self.extensions = extensions or {}
        self.presets = presets or {}
        self.stills_start_frame = stills_start_frame
        self.stills_end_frame = stills_end_frame
        self.video_start_from_tc = video_start_from_tc
        self.video_start_frame = video_start_frame
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
        self.oiiotool_path = oiiotool_path
        self.ocio_config = ocio_config
        self.stills_thumb_same = stills_thumb_same
        self.thumb_suffix = thumb_suffix
        self.thumb_format = thumb_format
        self.thumb_location = thumb_location
        self.thumb_location_path = thumb_location_path
        self.timeout = timeout  # seconds per external tool call (ffprobe/ffmpeg/oiiotool)
        self.default_fps = default_fps
        self.use_fps_from_metadata = use_fps_from_metadata
        self.drawing_cache_location = drawing_cache_location
        self.drawing_cache_path = drawing_cache_path
        self.ignore_enabled = ignore_enabled
        self.ignore_text = ignore_text
        # Full preferences (tag parsing rules). When None, tags are parsed by the GUI.
        self.config = config
        # Link footage to thumbnails / review movies that already exist (logic/pairing.py)
        self.pair_existing_media = pair_existing_media
        self._pairs = None
        self._paired = {}  # footage path (normcase, every file of a sequence) -> (thumb_path, [review paths])
        self._paired_reviews = {}  # review movie path (normcase) -> footage path
        self._is_canceled = False
        # name -> callable, for running without Qt (see _emit); ImageScanner uses signals
        self.events = events or {}

    def cancel(self):
        self._is_canceled = True

    # -- hooks: plain callbacks here, Qt signals / images in logic.scanner.ImageScanner --
    def _emit(self, name, *args):
        cb = self.events.get(name)
        if cb is not None:
            cb(*args)

    def _preview(self, path, size):
        """Preview image for the GUI; none without Qt."""
        return None

    def _placeholder(self, size, color):
        return None


    # ------------------------------------------------------------------
    def scan(self):
        """Run the whole scan (both phases) in this thread."""
        try:
            self._run()
        except Exception as e:  # never leave the UI waiting in "scanning"
            msg = f"[Error] Scan failed: {e}"
            print(msg)
            traceback.print_exc()
            self._emit("log", msg)
            self._emit("status_text", msg)
            self._emit("finished", [])
            self._emit("metadata_done")

    def _canceled(self):
        if self._is_canceled:
            self._emit("canceled")
            return True
        return False

    def _run(self):
        if not os.path.exists(self.directory):
            self._emit("finished", [])
            self._emit("metadata_done")
            return

        start_time = time.perf_counter()
        self._emit("status_text", "Scanning Files...")
        all_files = get_all_files(self.directory, self.recursive)
        if not all_files:
            self._emit("finished", [])
            self._emit("metadata_done")
            return
        self._emit("status_text", f"Scanning Files, {len(all_files)} files found")

        groups, videos, others = self._classify(all_files)
        if groups is None:
            return  # canceled
        if self.pair_existing_media:
            groups = self._pair_existing_media(all_files, groups, videos)

        total_units = len(groups) + len(videos) + len(others)
        current = 0
        final_items = []

        footage_items = {}  # normcase path of every footage file -> its item (for review links)

        # 1. Image groups (stills and sequences)
        for key, entries in groups.items():
            if self._canceled():
                return
            img_item = self._make_image_item(entries)
            final_items.append(img_item)
            for e in entries:
                footage_items[os.path.normcase(os.path.abspath(e[2]))] = img_item
            current += 1
            self._emit("progress", current, total_units)

        # 2. Videos
        for f in videos:
            if self._canceled():
                return
            item = ImageItem(f, category="Video", frame_start=self.video_start_frame,
                             frame_end=self.video_start_frame,
                             version=split_name(f, self.version_regex).version or 1)
            item._meta_source = f
            item._video_start_from_tc = self.video_start_from_tc
            item._video_default_start = self.video_start_frame
            item.seq_key = sequence_key(f, os.path.basename(f), "", None)
            self._finish_item(item, "videos", f)
            final_items.append(item)
            footage_items[os.path.normcase(os.path.abspath(f))] = item
            current += 1
            self._emit("progress", current, total_units)

        # 3. Others
        for f in others:
            if self._canceled():
                return
            item = ImageItem(f, category="Other", version=split_name(f, self.version_regex).version or 1)
            item.seq_key = sequence_key(f, os.path.basename(f), "", None)
            self._finish_item(item, "other", f)
            final_items.append(item)
            current += 1
            self._emit("progress", current, total_units)

        self._link_paired_reviews(footage_items)

        elapsed = time.perf_counter() - start_time
        self._emit("status_text", f"Scan files took {elapsed:.2f} seconds.")
        self._emit("log", f"[Timer] Scan files took {elapsed:.4f} seconds.")
        self._emit("finished", final_items)

        self._fetch_metadata(final_items)
        self._rematch_presets(final_items)
        self._emit("metadata_done")

    # ------------------------------------------------------------------
    def _link_paired_reviews(self, footage_items):
        """Link every paired review item to its footage item (inherits its fields)."""
        n = 0
        review_items = {id(footage_items.get(r)) for r in self._paired_reviews}
        for review_norm, footage_path in self._paired_reviews.items():
            review = footage_items.get(review_norm)
            main = footage_items.get(os.path.normcase(os.path.abspath(footage_path)))
            if review is None or main is None or review is main or id(main) in review_items:
                continue  # (a movie that is itself someone's review is not a main file)
            main.pair_review(review)
            n += 1
        if n:
            self._emit("log", f"Paired {n} existing review movie(s) with their footage.")
        self._apply_manual_pairs(footage_items)

    def _apply_manual_pairs(self, footage_items):
        """Pairs made by hand ("Pair" / "Pair as main", config "manual_pairs") win
        over the automatic ones."""
        keys = unpaired_set((self.config or {}).get("manual_pairs"))
        if not keys:
            return
        by_id = {}
        for it in footage_items.values():
            by_id.setdefault(footage_id(it.file_path), it)
        n = 0
        for k in keys:
            f_key, r_key = k.split("|", 1)
            main, review = by_id.get(footage_id(f_key)), by_id.get(footage_id(r_key))
            if main is None or review is None or main is review or review.pair_main is main:
                continue
            if main.pair_main is not None:
                main.pair_main.unpair_review(main)
            for r in list(review.paired_reviews):
                review.unpair_review(r)
            main.pair_review(review)
            n += 1
        if n:
            self._emit("log", f"Applied {n} pairing(s) made by hand.")

    def _pair_existing_media(self, all_files, groups, videos):
        """Find existing thumbnails/reviews for every footage item; files used as
        thumbnails are removed from the item list."""
        review_suffixes = {p.get("Review Suffix") for plist in self.presets.values()
                           for p in plist if isinstance(p, dict) and p.get("Review Suffix")}
        cfg = self.config or {}
        self._pairs = PairIndex(all_files, self.directory, (self.thumb_suffix, *review_suffixes),
                                name_mode=value(cfg, "pair_name_mode"),
                                review_word=value(cfg, "pair_review_folder"),
                                thumb_word=value(cfg, "pair_thumb_folder"),
                                max_reviews=value(cfg, "pair_max_reviews"))
        # remembered unpairs: review -> footage files it must not pair with. A sequence
        # is remembered by whichever frame its item showed, so every frame counts.
        unpaired_by_review = {}
        for k in unpaired_set(cfg.get("unpaired_reviews")):
            f_key, r_key = k.split("|", 1)
            unpaired_by_review.setdefault(r_key, set()).add(footage_id(f_key))
        norm = lambda p: os.path.normcase(os.path.abspath(p))
        key_path = lambda p: unpair_key(p, p).split("|", 1)[0]
        consumed = set()
        footage = [(sorted(e[2] for e in entries), len(entries) > 1) for entries in groups.values()]
        footage += [([v], False) for v in videos]
        thumbs = {}
        offers = []  # (footage is a movie, inexact name, rank, footage first path, review path)
        unpaired_thumbs = unpaired_set(cfg.get("unpaired_thumbnails"))
        from logic.pairing import key_matches
        # thumbnails set by hand (File panel > Set as Thumbnail) win
        manual_thumbs = {}
        by_norm = {key_path(f): f for f in all_files}
        for k in unpaired_set(cfg.get("manual_thumbnails")):
            f_key, t_key = k.split("|", 1)
            if t_key in by_norm:
                manual_thumbs[footage_id(f_key)] = by_norm[t_key]
        for paths, is_seq in footage:
            first = paths[0]
            mt = manual_thumbs.get(footage_id(first))
            if mt:
                consumed.add(norm(mt))
                thumbs[first] = mt
                continue
            thumb = self._pairs.thumbnail_for(first, is_seq)
            if thumb:
                consumed.add(norm(thumb))  # still a thumbnail file, not footage
                if any(key_matches(k, first, thumb) for k in unpaired_thumbs):
                    continue  # the user unpaired this thumbnail
                thumbs[first] = thumb
        for paths, is_seq in footage:
            first = paths[0]
            if len(paths) == 1 and norm(first) in consumed:
                continue  # this file is a thumbnail of other footage, not footage
            fstem = footage_stem(first, is_seq)
            is_movie = not is_seq and os.path.splitext(first)[1].lower() in VIDEO_EXTS
            for rank, review in enumerate(self._pairs.reviews_for(first, is_seq)):
                blocked = unpaired_by_review.get(key_path(review))
                if blocked and footage_id(first) in blocked:
                    continue  # the user unpaired these two
                rstem = strip_suffixes(os.path.splitext(os.path.basename(review))[0], self._pairs.suffixes).lower()
                offers.append((is_movie, rstem != fstem, rank, first, review))
        # A review goes to one footage only. Image footage (sequences, stills) picks
        # first, so a movie that is itself a review of a sequence cannot take that
        # sequence's other reviews; then equal names, then the closest match.
        reviews_of = {}
        for _movie, _inexact, _rank, first, review in sorted(offers, key=lambda o: (o[0], o[1], o[2])):
            if norm(review) in self._paired_reviews:
                continue
            if norm(first) in self._paired_reviews:
                continue  # this movie is already a review of other footage, not a main file
            got = reviews_of.setdefault(first, [])
            if len(got) >= self._pairs.max_reviews:
                continue
            got.append(review)
            self._paired_reviews[norm(review)] = first
        for paths, _is_seq in footage:
            first = paths[0]
            entry = (thumbs.get(first), reviews_of.get(first, []))
            if entry[0] or entry[1]:
                for p in paths:
                    self._paired[norm(p)] = entry
        if consumed:
            kept = {}
            for key, entries in groups.items():
                if len(entries) == 1 and os.path.normcase(os.path.abspath(entries[0][2])) in consumed:
                    continue  # this file is a thumbnail of other footage, not an item
                kept[key] = entries
            n = len(groups) - len(kept)
            if n:
                self._emit("log", f"Paired {n} existing thumbnail file(s) with their footage.")
            groups = kept
        return groups

    def _classify(self, all_files):
        def parse_exts(s, default):
            if not s:
                return default
            return {e.strip().lower() if e.strip().startswith(".") else "." + e.strip().lower()
                    for e in s.split() if e.strip()}

        img_exts = parse_exts(self.extensions.get("stills"), {".jpg", ".jpeg", ".png", ".tga", ".exr", ".dpx", ".psd"})
        img_exts |= parse_exts(self.extensions.get("sequences"), set())
        vid_exts = parse_exts(self.extensions.get("videos"), {".mov", ".mp4", ".mxf"})
        other_exts = parse_exts(self.extensions.get("other"), set())

        cache_dir = None
        if self.drawing_cache_path:
            if self.drawing_cache_location == "relative to source folder":
                cache_dir = os.path.join(self.directory, self.drawing_cache_path)
            else:
                cache_dir = os.path.abspath(self.drawing_cache_path)
            cache_dir = os.path.normcase(os.path.normpath(cache_dir))

        ignore_patterns = []
        if self.ignore_enabled and self.ignore_text:
            ignore_patterns = [p.strip().lower() for p in self.ignore_text.split() if p.strip()]

        thumb_tail = (self.thumb_suffix + self.thumb_format).lower() if self.thumb_suffix and self.thumb_format else None
        # the folder thumbnails are written to (also AYON thumbnail downloads): never footage
        thumb_dir = None
        if self.thumb_location_path and self.thumb_location in ("Relative to Source Folder", "Custom"):
            td = (os.path.join(self.directory, self.thumb_location_path)
                  if self.thumb_location == "Relative to Source Folder" else self.thumb_location_path)
            thumb_dir = os.path.normcase(os.path.normpath(os.path.abspath(td)))

        groups = {}   # key -> [(frame, frame_str, path, parts)]
        videos, others = [], []
        for f in all_files:
            if self._canceled():
                return None, None, None
            norm = os.path.normcase(os.path.normpath(os.path.abspath(f)))
            if ignore_patterns and any(p in norm.lower() for p in ignore_patterns):
                continue
            if cache_dir and (norm == cache_dir or norm.startswith(cache_dir + os.sep)):
                continue
            if thumb_dir and norm.startswith(thumb_dir + os.sep):
                continue
            base_lower = os.path.basename(f).lower()
            # generated thumbnails: only the file NAME is checked (not folder names)
            if base_lower.endswith("_thumbnail.png") or (thumb_tail and base_lower.endswith(thumb_tail)):
                continue

            ext = os.path.splitext(f)[1].lower()
            if ext in img_exts:
                parts = split_name(f, self.version_regex)
                if self.detect_sequences and parts.frame is not None:
                    key = sequence_key(f, parts.base, ext, parts.version)
                else:
                    key = ("file", norm)
                groups.setdefault(key, []).append((parts.frame, parts.frame_str, f, parts))
            elif ext in vid_exts:
                videos.append(f)
            elif ext in other_exts:
                others.append(f)
            elif not (img_exts or vid_exts or other_exts):
                others.append(f)
        return groups, videos, others

    def _make_image_item(self, entries):
        entries = sorted(entries, key=lambda e: (e[0] is None, e[0] if e[0] is not None else 0, e[2]))
        paths = [e[2] for e in entries]
        first_path = paths[0]
        parts = entries[0][3]
        version = parts.version if parts.version is not None else 1

        if len(paths) > 1:
            frames = [e[0] for e in entries]
            pad = max(e[3].pad for e in entries)
            first_f, last_f, n_missing, missing_preview = frame_range_info(frames)
            label = parts.label
            category = f"sequence[{format_frame(first_f, pad)}-{format_frame(last_f, pad)}]"
            if self.seq_thumb_frame == "Middle":
                source_path = paths[len(paths) // 2]
            elif self.seq_thumb_frame == "Second":
                source_path = paths[1]
            else:
                source_path = first_path
            item = ImageItem(source_path, label=label, version=version, category=category,
                             is_sequence=True, frame_start=first_f, frame_end=last_f)
            item.metadata["nb_frames"] = len(paths)
            item.metadata["frame_padding"] = pad
            item.metadata["seq_thumbnail_path"] = source_path.replace("\\", "/")
            if n_missing:
                item.metadata["missing_frames"] = n_missing
                preview = ", ".join(str(m) for m in missing_preview)
                more = "..." if n_missing > len(missing_preview) else ""
                self._emit("log", f"[Warning] {label}: {n_missing} missing frame(s) in {first_f}-{last_f}: {preview}{more}")
            p_type = "sequences"
        else:
            source_path = first_path
            label = os.path.splitext(os.path.basename(first_path))[0]
            item = ImageItem(source_path, label=label, version=version, category="Still",
                             frame_start=self.stills_start_frame, frame_end=self.stills_end_frame)
            item.metadata["nb_frames"] = 1
            p_type = "stills"

        item.seq_key = sequence_key(first_path, parts.base, parts.ext, parts.version)
        item._meta_source = first_path
        self._finish_item(item, p_type, first_path, thumb_source=source_path)
        return item

    def _finish_item(self, item, p_type, first_path, thumb_source=None):
        # 3. version + tags from the name, before anything that depends on them
        if self.config is not None:
            try:
                parse_item_tags(item, self.config, self.directory)
                item._tags_parsed = True
            except Exception as e:
                self._emit("log", f"[Warning] Tag parsing failed for {item.filename}: {e}")

        # 4. preset (its Required / Remove checks included, logic/checks.py)
        item._p_type, item._first_path = p_type, first_path
        matched_p = evaluate_preset(first_path, self.presets, p_type, label=item.label,
                                    expand=self._expander(item)) or None
        self._set_preset_fields(item, matched_p)

        # 5. existing thumbnail / review found by pairing (same name, see logic/pairing.py)
        paired_thumb, paired_reviews = self._paired.get(os.path.normcase(os.path.abspath(first_path)), (None, []))
        if paired_thumb:
            item.conversion_thumb_path = paired_thumb.replace("\\", "/")
            same = lambda a, b: os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
            if not same(paired_thumb, self._get_expected_thumb_path(item)):
                # a thumbnail file of its own (e.g. from the vendor) - can be unpaired;
                # the one at the thumbnail path from Preferences is the app's own (generated)
                item.metadata["paired_thumbnail"] = item.conversion_thumb_path
        if paired_reviews:
            # the review items are linked at the end of the scan (_link_paired_reviews)
            item.review_file_path = paired_reviews[0].replace("\\", "/")
            item.metadata["paired_review"] = item.review_file_path
            item.review_status = "done"
        # 6. otherwise review status from the preset's expected location
        else:
            self._set_review_status(item, matched_p)

        self._fill_metadata(item, thumb_source or first_path)

    @staticmethod
    def _expander(item):
        from logic import tokens
        return lambda template: tokens.expand(template, item)

    @staticmethod
    def _set_preset_fields(item, matched_p):
        item.preset_data = matched_p or {}
        item.preset_name = matched_p.get("Name") if matched_p else None
        item.variant = matched_p.get("Variant") if matched_p else None
        item.product_type = matched_p.get("Product Type") if matched_p else None
        item.camel_case = matched_p.get("CamelCase", True) if matched_p else True
        item.representation = matched_p.get("Representation", "{extension}") if matched_p else "{extension}"
        item.colorspace = matched_p.get("Colorspace", "sRGB") if matched_p else "sRGB"
        item.rep_tags = matched_p.get("Tags", "passing") if matched_p else "passing"

    def _set_review_status(self, item, matched_p):
        if item_paths.is_self_review(item):   # an mp4 needs no mp4 made from it
            item.review_file_path = ""
            item.review_status = "do not convert"
            return
        if matched_p and matched_p.get("Convert Review", True):
            rev = item_paths.find_existing_review(item.file_path, item.is_sequence, self.directory, matched_p)
            if rev:
                item.review_file_path = rev
                item.review_status = "done"
            else:
                item.review_status = "waiting"
        else:
            item.review_status = "do not convert"

    def _rematch_presets(self, items):
        """After the metadata is read: presets with Required / Remove checks may now
        match differently (codec, resolution...). Returns how many items changed."""
        from logic.checks import has_preset_checks
        if not has_preset_checks(self.presets):
            return 0
        n = 0
        for item in items:
            p_type = getattr(item, "_p_type", None)
            if not p_type:
                continue
            new = evaluate_preset(getattr(item, "_first_path", item.file_path), self.presets, p_type,
                                  label=item.label, expand=self._expander(item)) or None
            if (new or {}) is (item.preset_data or {}) or (new or {}) == (item.preset_data or {}):
                continue
            self._set_preset_fields(item, new)
            if not (item.metadata or {}).get("paired_review"):
                self._set_review_status(item, new)
            n += 1
            self._emit("item_updated", item)
        if n:
            self._emit("log", f"Checks: {n} item(s) got another preset once the metadata was read.")
        return n

    # ------------------------------------------------------------------
    def _fetch_metadata(self, final_items):
        meta_queue = [it for it in final_items if hasattr(it, "_meta_source")]
        if not meta_queue or self._is_canceled:
            return
        start = time.perf_counter()
        total = len(meta_queue)
        done = [0]
        lock = threading.Lock()

        def work(item):
            if self._is_canceled:
                return
            metadata = get_image_info_metadata(item._meta_source, self.ffprobe_path,
                                               self.oiiotool_path, timeout=self.timeout)
            if metadata:
                item.metadata.update(metadata)
                if item.category == "Video":
                    self._video_postprocess(item, metadata)
            fps = self._resolve_fps(item)
            nb = item.metadata.get("nb_frames", 1)
            item.metadata["thumbnail_time"] = calculate_thumbnail_time(
                nb, fps, mode=self.seq_thumb_frame, default_fps=self.default_fps)
            with lock:
                done[0] += 1
                n = done[0]
            self._emit("status_text", f"Gathering metadata from Files, {n} from {total} files checked")
            self._emit("item_updated", item)

        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = {executor.submit(work, it): it for it in meta_queue}
            for fut in as_completed(futures):
                exc = fut.exception()
                if exc is not None:
                    self._emit("log", f"[Warning] Metadata failed for {futures[fut].filename}: {exc}")

        elapsed = time.perf_counter() - start
        self._emit("status_text", f"Metadata fetching took {elapsed:.2f} seconds.")
        self._emit("log", f"[Timer] Metadata fetching took {elapsed:.4f} seconds.")

    def _video_postprocess(self, item, metadata):
        if not getattr(item, "conversion_thumb_path", None):
            expected_thumb = self._get_expected_thumb_path(item)
            try:
                os.makedirs(os.path.dirname(expected_thumb), exist_ok=True)
            except OSError as e:
                self._emit("log", f"[Warning] Cannot create thumbnail folder: {e}")
            if not os.path.exists(expected_thumb):
                generate_video_thumbnail(item._meta_source, self.ffmpeg_path,
                                         frame_mode=self.seq_thumb_frame,
                                         duration=metadata.get("duration"),
                                         out_path=expected_thumb, timeout=self.timeout)
            if os.path.exists(expected_thumb):
                item.thumbnail_image = self._preview(expected_thumb, self.thumbnail_size)
                item.conversion_thumb_path = expected_thumb

        if getattr(item, "_video_start_from_tc", False):
            start_from_tc = metadata.get("start_from_tc")
            if start_from_tc is not None:
                item.frame_start = start_from_tc
        try:
            item.frame_end = item.frame_start + int(item.metadata.get("nb_frames")) - 1
        except (ValueError, TypeError):
            item.frame_end = item.frame_start

    def _resolve_fps(self, item):
        p_data = item.preset_data or {}
        if p_data.get("FPS Override", False):
            try:
                return float(p_data.get("FPS"))
            except (ValueError, TypeError):
                pass
        elif self.use_fps_from_metadata and p_data.get("FPS From Metadata", True):
            try:
                v = item.metadata.get("framerate")
                if v is not None:
                    return float(v)
            except (ValueError, TypeError):
                pass
        return self.default_fps

    def _get_expected_thumb_path(self, item):
        return item_paths.thumb_path(item.file_path, item.is_sequence, self.directory,
                                     self.thumb_location, self.thumb_location_path,
                                     self.thumb_suffix, self.thumb_format)

    def _get_expected_review_path(self, item, preset_data=None):
        found = item_paths.find_existing_review(item.file_path, item.is_sequence, self.directory,
                                                preset_data or item.preset_data)
        return found or item_paths.review_path(item.file_path, item.is_sequence, self.directory,
                                               preset_data or item.preset_data)

    def _fill_metadata(self, item, file_path):
        """Preview image, file times and age."""
        expected_thumb = self._get_expected_thumb_path(item)
        paired = getattr(item, "conversion_thumb_path", "")
        if paired and item_paths.existing_file(paired):
            item.thumbnail_image = self._preview(paired, self.thumbnail_size)
        elif item_paths.existing_file(expected_thumb):
            item.conversion_thumb_path = expected_thumb
            item.thumbnail_image = self._preview(expected_thumb, self.thumbnail_size)
        elif item.category == "Video":
            sidecar = file_path + "_thumbnail.png"
            if os.path.exists(sidecar):
                item.thumbnail_image = self._preview(sidecar, self.thumbnail_size)
            else:
                item.thumbnail_image = self._placeholder(self.thumbnail_size, "#555555")
        else:
            item.thumbnail_image = self._preview(file_path, self.thumbnail_size)

        try:
            item.modification_time = os.path.getmtime(file_path)
            item.creation_time = os.path.getctime(file_path)
            source_time = item.modification_time if self.age_source == "Modification Date" else item.creation_time
            item.age_minutes = int((time.time() - source_time) / 60)
        except OSError:
            pass
        if item.category != "Video":
            fps = self._resolve_fps(item)
            nb = item.metadata.get("nb_frames", 1)
            item.metadata["thumbnail_time"] = calculate_thumbnail_time(nb, fps, mode=self.seq_thumb_frame,
                                                                       default_fps=self.default_fps)
