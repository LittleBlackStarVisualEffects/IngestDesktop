import os
import re
from logic.settings import value
import logging

def repre_of(item):
    """Representation with tokens filled in (a preset may use "{extension}"), lower-case, no dot."""
    from logic import tokens
    return tokens.expand("{representation}", item).lower().lstrip(".")


MOVIE_EXTENSIONS = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".mpg", ".mpeg", ".wmv",
                    ".ogg", ".ogv", ".mxf")
DEFAULT_REVIEW_EXTENSIONS = ".mp4"


def review_extensions(config):
    """Preferences > Grouping > Review File Extensions as a set: {"mp4", "mov"}."""
    raw = value(config, "review_extensions") if isinstance(config, dict) else DEFAULT_REVIEW_EXTENSIONS
    if isinstance(raw, (list, tuple)):
        raw = " ".join(str(x) for x in raw)
    return {e.strip().lower().lstrip(".") for e in str(raw).replace(",", " ").split() if e.strip()}


def is_movie(item):
    """A movie file (by category or extension) - a review candidate, not a review by itself."""
    fp = (getattr(item, "file_path", "") or "").lower()
    return (getattr(item, "category", "") or "") == "Video" or fp.endswith(MOVIE_EXTENSIONS)


def is_paired_review(item):
    md = getattr(item, "metadata", None) or {}
    return getattr(item, "pair_main", None) is not None or bool(md.get("is_paired_review"))


def is_unpaired(footage, movie, unpaired):
    """The user unpaired this movie from this footage (config "unpaired_reviews")."""
    if not unpaired:
        return False
    from logic.pairing import key_matches
    return any(key_matches(k, footage.file_path, movie.file_path) for k in unpaired)


def flag_reviews(group_items, review_exts, group_review_repres=None, unpaired=None):
    """Set item.is_review_repre for one group. A movie is a review only when it has
    something to review:
      * it is paired by name with footage (logic/pairing.py), or
      * its group also has non-movie footage (a sequence or still) and the movie
        matches the group definition's review representations or, without those,
        Review File Extensions (default .mp4).
    A movie alone, or a group of only movies, is normal footage. `unpaired`: remembered
    unpair keys (config "unpaired_reviews") - a movie the user unpaired from all the
    group's footage is normal footage too."""
    footage = [it for it in group_items if not is_movie(it) and not is_paired_review(it)]
    has_footage = bool(footage)
    wanted = {r.lower().lstrip(".") for r in (group_review_repres or []) if r}
    for it in group_items:
        if is_paired_review(it):
            it.is_review_repre = True
            continue
        flag = False
        if has_footage and is_movie(it) and not all(is_unpaired(f, it, unpaired) for f in footage):
            ext = os.path.splitext(getattr(it, "file_path", "") or "")[1].lower().lstrip(".")
            flag = (repre_of(it) in wanted or ext in wanted) if wanted else ext in review_exts
        it.is_review_repre = flag


def compute_group_key(item, template=None, settings=None):
    """Compute the group key for an ImageItem from a token template.

    Uses the shared token engine (logic/tokens.py), so {variant}, {version},
    {folder_name}... mean exactly the same here as in the CSV and product names.
    """
    from logic import tokens
    import re
    if not template:
        template = "{folder_name}{task_name}{variant}{version}"
    key = tokens.expand(template, item, settings)
    # Only the version (or nothing) parsed: the key says nothing about the item, and every
    # such file would land in one group (and movies would become reviews of unrelated
    # footage). Such an item is a group of its own.
    ident = re.sub(r"\{(version|frame|ext|extension)[^}]*\}", "", template)
    if ident != template or not key:
        rest = tokens.expand(ident, item, settings) if ident.strip() else ""
        if not (rest or "").strip(" _-.|/\\"):
            return SOLO_PREFIX + (getattr(item, "file_path", "") or str(id(item))).replace("\\", "/")
    return key


SOLO_PREFIX = "solo:"  # group key of an item that nothing identifying was parsed for

def _item_task(item):
    """(task name, task type) of an item, lower case: its AYON assignment first, then
    the values parsed from the file name (items have no plain task_name attribute)."""
    md = getattr(item, "metadata", None) or {}
    name = (getattr(item, "ayon_task_name", "") or getattr(item, "task_name", "")
            or md.get("task_name") or "")
    ttype = (getattr(item, "ayon_task_type", "") or getattr(item, "task_type", "")
             or md.get("task_type") or "")
    return str(name).lower(), str(ttype).lower()


def _words(text):
    return {w.lower() for w in re.split(r"[\s,;]+", text or "") if w}


def find_matching_group_def(group_items, group_defs):
    """Find the first matching enabled group definition for a list of items in a group.
    Task Type(s) / Task Name(s): space or comma separated; the item's AYON task (else
    the task parsed from the file name) must be one of them - for any item of the group."""
    if not group_defs or not group_items:
        return None

    for g_def in group_defs:
        if not g_def.get("enabled", True):
            continue

        allowed_types = _words(g_def.get("task_types", ""))
        allowed_names = _words(g_def.get("task_names", ""))

        type_match = True
        if allowed_types:
            type_match = any(
                (_item_task(item)[1] in allowed_types or
                 str(getattr(item, "product_type", "") or "").lower() in allowed_types)
                for item in group_items
            )

        name_match = True
        if allowed_names:
            name_match = any(_item_task(item)[0] in allowed_names for item in group_items)

        if type_match and name_match:
            return g_def

    return None

def validate_group_representations(group_items, group_def, config=None):
    """
    Validate whether all required representations are present in group_items according to group_def.
    Returns: (is_error, missing_repres)
    """
    if not group_def or not group_items:
        return False, []

    always_repres = [r.strip().lower() for r in group_def.get("always_repres", "").split() if r.strip()]
    always_or_convert = [r.strip().lower() for r in group_def.get("always_or_convert_repres", "").split() if r.strip()]

    if not always_repres and not always_or_convert:
        return False, []

    # Collect direct representations
    direct_repres = set()
    for item in group_items:
        repre = repre_of(item)
        if repre:
            direct_repres.add(repre.lower().lstrip("."))

    # Collect converted representations
    converted_repres = set(direct_repres)
    for item in group_items:
        if getattr(item, "convert_thumb", False) or (config and value(config, "run_thumb_after_scan")):
            converted_repres.add("jpg")
            converted_repres.add("png")

        if getattr(item, "convert_review", False) or (config and value(config, "run_review_after_scan")):
            rev_rep = (getattr(item, "review_representation", "") or "h264").lower().lstrip(".")
            converted_repres.add(rev_rep)
            converted_repres.add("mp4")
            converted_repres.add("mov")

    missing = []
    for req in always_repres:
        if req not in direct_repres:
            missing.append(req)

    for req in always_or_convert:
        if req not in converted_repres:
            missing.append(req)

    is_error = len(missing) > 0
    return is_error, missing

def get_item_priority(item, priority_list):
    """Get priority index for an item based on its representation in priority_list."""
    if not priority_list:
        return 999
    repre = repre_of(item)
    if repre in priority_list:
        return priority_list.index(repre)
    return 999

def apply_group_inheritance(group_items, group_def):
    """Inherit non-empty column values from higher-priority items to lower-priority items in group."""
    if not group_def or not group_items:
        return

    priority_str = group_def.get("inheritance_repre_priority", "")
    inherit_cols_str = group_def.get("inherit_columns", "")

    priority_list = [p.strip().lower() for p in priority_str.split() if p.strip()]
    inherit_cols = [c.strip() for c in inherit_cols_str.split() if c.strip()]

    if not priority_list or not inherit_cols:
        return

    sorted_items = sorted(group_items, key=lambda it: get_item_priority(it, priority_list))

    for col in inherit_cols:
        # Find non-empty source value from highest priority item
        source_val = None
        for item in sorted_items:
            val = get_item_column_value(item, col)
            if val is not None and str(val).strip() != "":
                source_val = val
                break

        if source_val is not None:
            # Propagate to items that have empty/default values
            for item in sorted_items:
                cur_val = get_item_column_value(item, col)
                if cur_val is None or str(cur_val).strip() == "":
                    set_item_column_value(item, col, source_val)

def get_item_column_value(item, col_name):
    """Retrieve attribute or metadata value for a column name."""
    col_clean = col_name.lower().replace(" ", "_")
    if hasattr(item, col_clean):
        return getattr(item, col_clean)
    if hasattr(item, col_name):
        return getattr(item, col_name)
    if col_clean in item.metadata:
        return item.metadata[col_clean]
    if col_name in item.metadata:
        return item.metadata[col_name]
    return None

def set_item_column_value(item, col_name, val):
    """Set attribute or metadata value for a column name."""
    col_clean = col_name.lower().replace(" ", "_")
    if hasattr(item, col_clean):
        setattr(item, col_clean, val)
    elif hasattr(item, col_name):
        setattr(item, col_name, val)
    else:
        item.metadata[col_clean] = val

def pair_group_reviews(group_items, config=None):
    """
    Pair non-video items in a group with video items in the same group based on matching group keys.
    This replaces hardcoded file name filtering (e.g. _review) with dynamic grouping rules.
    Respects 'review_repre' in group definitions if specified.
    """
    import os
    if not group_items:
        return

    MEDIA_EXTENSIONS = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".mpg", ".mpeg", ".wmv", ".ogg", ".ogv", ".mxf")

    group_defs = value(config, "group_definitions") if (config and isinstance(config, dict)) else []
    g_def = find_matching_group_def(group_items, group_defs) if group_defs else None

    target_review_repres = []
    if g_def:
        r_str = g_def.get("review_repre", "").strip()
        if r_str:
            target_review_repres = [r.lower().lstrip(".") for r in r_str.split()]

    video_items = []
    non_video_items = []

    for item in group_items:
        cat = getattr(item, "category", "") or ""
        fp = (getattr(item, "file_path", "") or "").lower()
        repre = repre_of(item)
        
        is_video = (cat == "Video" or fp.endswith(MEDIA_EXTENSIONS) or repre in ("mp4", "mov", "webm", "mxf", "h264"))
        if target_review_repres and repre in target_review_repres:
            is_video = True

        if is_video:
            video_items.append(item)
        else:
            non_video_items.append(item)

    if video_items:
        # Select primary video item in the group
        primary_video = video_items[0]
        if target_review_repres:
            for tr in target_review_repres:
                found = False
                for v in video_items:
                    repre = repre_of(v)
                    if repre == tr:
                        primary_video = v
                        found = True
                        break
                if found:
                    break
        else:
            for v in video_items:
                repre = repre_of(v)
                if repre in ("mp4", "h264", "mov"):
                    primary_video = v
                    break

        video_path = primary_video.file_path.replace("\\", "/")

        from logic.pairing import key_matches, unpaired_set
        unpaired = unpaired_set(config.get("unpaired_reviews")) if isinstance(config, dict) else set()
        for nv in non_video_items:
            if (getattr(nv, "metadata", None) or {}).get("paired_review"):
                continue  # already paired by name with its own review (logic/pairing.py)
            if unpaired and any(key_matches(k, nv.file_path, primary_video.file_path) for k in unpaired):
                # the user unpaired this review from this footage
                if (getattr(nv, "review_file_path", "") or "").replace("\\", "/") == video_path:
                    nv.review_file_path = ""
                    nv.review_status = "waiting"
                continue
            nv.review_file_path = video_path
            nv.review_status = "done"

        from logic.paths import is_self_review
        if not non_video_items:
            # only movies in the group: they are footage, never their own review. An mp4
            # (already in its review format) needs nothing; another movie may use the
            # group's mp4 as its review.
            self_reviews = [v for v in video_items if is_self_review(v)]
            for v in video_items:
                own = (v.file_path or "").replace("\\", "/")
                if getattr(v, "pair_main", None) is not None:
                    v.review_file_path, v.review_status = own, "done"
                elif v in self_reviews:
                    v.review_file_path, v.review_status = "", "do not convert"
                else:
                    other = next((o for o in self_reviews if o is not v), None)
                    if other is not None:
                        v.review_file_path = (other.file_path or "").replace("\\", "/")
                        v.review_status = "done"
                    elif (getattr(v, "review_file_path", "") or "").replace("\\", "/") == own:
                        v.review_file_path = ""
            return
        for v in video_items:
            own = (v.file_path or "").replace("\\", "/")
            # a review paired by name keeps playing / publishing its own movie
            v.review_file_path = own if getattr(v, "pair_main", None) is not None else video_path
            v.review_status = "done"
            v_repre = repre_of(v)
            # whether it is a review is decided by flag_reviews (needs footage in the group)
    else:
        for nv in non_video_items:
            if (getattr(nv, "metadata", None) or {}).get("paired_review"):
                nv.review_status = "done"
                continue
            rev_fp = getattr(nv, "review_file_path", None)
            if rev_fp and os.path.exists(rev_fp) and os.path.getsize(rev_fp) > 0:
                nv.review_status = "done"
            else:
                p_data = getattr(nv, "preset_data", {}) or {}
                if p_data.get("Convert Review", True):
                    source_file = (getattr(nv, "file_path", "") or "").replace("\\", "/")
                    if source_file:
                        base_dir = os.path.dirname(source_file)
                        r_path = p_data.get("Review Path", "_reviews")
                        r_suf = p_data.get("Review Suffix", "_review")
                        r_fmt = p_data.get("Review Format", ".mp4")
                        filename = os.path.basename(source_file)
                        name_no_ext, _ = os.path.splitext(filename)
                        if getattr(nv, "is_sequence", False):
                            from logic.image_model import strip_sequence_counter
                            name_no_ext = strip_sequence_counter(name_no_ext)
                        exp_path = os.path.join(base_dir, r_path, f"{name_no_ext}{r_suf}{r_fmt}").replace("\\", "/")
                        if os.path.exists(exp_path) and os.path.getsize(exp_path) > 0:
                            nv.review_file_path = exp_path
                            nv.review_status = "done"
                        else:
                            nv.review_status = "waiting"
                    else:
                        nv.review_status = "waiting"
                else:
                    nv.review_status = "do not convert"

def apply_thumbnail_source_inheritance(group_items, g_def):
    """
    If g_def specifies 'thumb_source_repre', locate the source item matching the representation
    and share its thumbnail image / thumbnail path to other items in the group.
    """
    if not g_def or not group_items:
        return

    ts_str = g_def.get("thumb_source_repre", "").strip()
    if not ts_str:
        return

    target_repres = [r.lower().lstrip(".") for r in ts_str.split()]
    source_item = None
    for tr in target_repres:
        for item in group_items:
            repre = repre_of(item)
            if repre == tr:
                source_item = item
                break
        if source_item:
            break

    if source_item and getattr(source_item, "thumbnail_image", None):
        thumb_img = source_item.thumbnail_image
        thumb_path = getattr(source_item, "conversion_thumb_path", None)
        for item in group_items:
            if item != source_item and not getattr(item, "thumbnail_image", None):
                item.thumbnail_image = thumb_img
                if thumb_path:
                    item.conversion_thumb_path = thumb_path




def apply_grouping(items, config, context=None):
    """The grouping pass the app runs before export/publish, without Qt: group keys,
    group definitions (required repres, inheritance, thumbnail source), review flags,
    group-review pairing and the presets' error / warning checks (item.check_errors,
    item.check_warnings). Sets on every item: group_key, group_name (the matched group
    definition's name, "" for none), group_index, group_error, group_missing_repres. `context` expands tokens (an ItemContext, or the Qt model that
    inherits it). Returns {group_key: [items]}."""
    from logic.pairing import unpaired_set
    config = config or {}
    template = value(config, "group_by")
    group_defs = value(config, "group_definitions") or []
    groups, g_defs = {}, {}
    for item in items:
        key = compute_group_key(item, template, context)
        item.group_key = key
        groups.setdefault(key, []).append(item)

    rev_exts = review_extensions(config)
    unpaired = unpaired_set(config.get("unpaired_reviews"))
    for idx, key in enumerate(sorted(groups)):
        g_items = groups[key]
        g_def = find_matching_group_def(g_items, group_defs)
        g_defs[key] = g_def
        is_err, missing = validate_group_representations(g_items, g_def, config)
        for item in g_items:
            item.group_index = idx
            item.group_error = is_err
            item.group_missing_repres = missing
            item.group_name = (g_def.get("name") or "") if g_def else ""  # matched group definition
        g_repres = (g_def.get("review_repre", "") or "").split() if g_def else []
        flag_reviews(g_items, rev_exts, g_repres, unpaired)
        if g_def:
            apply_group_inheritance(g_items, g_def)
            apply_thumbnail_source_inheritance(g_items, g_def)
        pair_group_reviews(g_items, config)
        flag_reviews(g_items, rev_exts, g_repres, unpaired)  # pairing may have changed it

    # error / warning checks of the presets (logic/checks.py); after the inheritance,
    # so checks see the values the item is published with
    from logic import checks, tokens
    checks.apply(items, lambda it: (lambda t: tokens.expand(t, it, context)))

    # a group definition can hold back the whole group when one of its repres has errors
    for key, g_items in groups.items():
        reason = group_check_block(g_items, g_defs.get(key))
        for item in g_items:
            item.group_blocked = reason
    return groups


# Group definition switches (Preferences > Grouping): do not publish any item of the group
# when an item of these representations has failed Error checks. All on by default.
GROUP_BLOCK_KEYS = (("no_publish_on_always_errors", "Always"),
                    ("no_publish_on_optional_errors", "Optional"),
                    ("no_publish_on_review_errors", "Review"))


def _repre_set(text):
    return {r.strip().lower().lstrip(".") for r in (text or "").split() if r.strip()}


def group_check_block(group_items, g_def):
    """Why the group's items must not be published ("" = they may): an item with failed
    Error checks (item.check_errors) whose representation is one of the group definition's
    Always (Always + Always/Convert), Optional or Review repres, where its switch is on."""
    if not g_def:
        return ""
    kinds = {
        "Always": _repre_set(g_def.get("always_repres")) | _repre_set(g_def.get("always_or_convert_repres")),
        "Optional": _repre_set(g_def.get("optional_repres")),
        "Review": _repre_set(g_def.get("review_repre")),
    }
    for key, kind in GROUP_BLOCK_KEYS:
        if not g_def.get(key, True):
            continue
        for it in group_items:
            if not getattr(it, "check_errors", None):
                continue
            r = repre_of(it)
            ext = os.path.splitext(getattr(it, "file_path", "") or "")[1].lower().lstrip(".")
            hit = r in kinds[kind] or ext in kinds[kind]
            if kind == "Review" and getattr(it, "is_review_repre", False):
                hit = True
            if hit:
                return (f"{kind} repre '{r or ext}' ({getattr(it, 'label', '')}) has errors - "
                        f"group '{g_def.get('name', '')}' is not published")
    return ""
