"""ImageItem - one file, sequence or movie to ingest - and the helpers around it.

No Qt here: items are built by the scanner thread, saved in project files and
read by core/ and the CLI. The Qt table model that shows them is in
logic/image_model.py (which re-exports everything below, so old imports work).
"""
import os
import re
import logging
from utils import strip_sequence_counter, app_dir
from logic import tokens
from logic import paths as item_paths

def parse_version_folder(directory, version_regex):
    if not directory:
        return None, None
    base = os.path.basename(directory)
    try:
        match = re.match(r"^(?:" + version_regex + r")$", base, re.IGNORECASE)
    except re.error:
        return None, None
    if match:
        from logic.seqparse import version_from_match
        ver = version_from_match(match)
        if ver is not None:
            return os.path.dirname(directory), ver
    return None, None

# Fields a paired review takes from its main file (logic/pairing.py). While the
# review is paired they are read live from the main file, so any change there -
# cell edit, Replace, AYON assignment, version check, project load - shows on the
# review at once. Writes to a paired review are ignored (the fields are read-only
# on the review); on unpair the review shows its own values again.
INHERITED_FIELDS = ("ayon_path", "ayon_task_name", "ayon_task_type", "ayon_task_assignee",
                    "ayon_assigned_by", "variant", "variant_user", "version", "version_user",
                    "last_ayon_version", "comment", "is_tagged")
# Inherited fields whose writes on a paired review go to the main file instead of
# being ignored: enabling/disabling a review enables/disables the whole pair.
FORWARDED_FIELDS = ("is_tagged",)


def _inherited_field(name):
    own = "_own_" + name
    forward = name in FORWARDED_FIELDS

    def fget(self):
        main = self.__dict__.get("pair_main")
        if main is not None:
            return getattr(main, name)
        return self.__dict__.get(own)

    def fset(self, value):
        main = self.__dict__.get("pair_main")
        if main is not None:
            if forward:
                setattr(main, name, value)
            return  # read-only while paired: edit the main file instead
        self.__dict__[own] = value

    return property(fget, fset, doc=f"{name} (inherited from the main file while paired)")


class ImageItem:
    def __init__(self, file_path, label=None, version=1, category="Other", 
                 preset_name=None, variant=None, product_type=None, camel_case=True,
                 representation=None, colorspace=None, rep_tags=None, is_sequence=False,
                 preset_data=None, frame_start=None, frame_end=None, metadata=None, comment="", variant_user="", version_user="", is_ayon_item=False):
        self.file_path = file_path
        self.filename = os.path.basename(file_path)
        self.label = label or os.path.splitext(self.filename)[0]
        self.version = version
        self.version_user = str(version_user) if version_user is not None else ""
        self.category = category
        self.ayon_path = ""
        self.ayon_task_name = ""
        self.ayon_task_type = ""
        self.ayon_task_assignee = ""
        self.conversion_thumb_path = ""
        self.review_status = "do not convert" # ["do not convert", "waiting", "processing", "done", "failed"]
        self.last_ayon_version = None
        self.is_tagged = True
        self.is_selected = False
        self.thumbnail = None
        self.high_res_thumbnail = None
        self.is_high_res_loading = False
        self.high_res_failed = False
        self.creation_time = 0
        self.modification_time = 0
        self.age_minutes = 0 
        self.position = (0, 0) # (x, y)
        self.size = 150
        self.is_manually_moved = False
        self.has_placed_position = False
        self.is_custom_size = False
        self.preset_name = preset_name
        self.variant = variant
        self.variant_user = variant_user or ""
        self.product_type = product_type
        self.camel_case = camel_case
        self.representation = representation
        self.is_sequence = is_sequence
        self.colorspace = colorspace
        self.rep_tags = rep_tags
        self.preset_data = preset_data or {}
        self.frame_start = frame_start
        self.frame_end = frame_end
        self.metadata = metadata or {}
        self.is_duplicate = False
        self.version_collision = None
        self.check_errors = []    # failed Error checks of the preset (logic/checks.py)
        self.check_warnings = []  # failed Warning checks
        self.comment = comment
        self.ingest_status = "unknown"
        self.is_review_repre = False
        self.is_ayon_item = is_ayon_item
        # who set the AYON folder/task: "user" (by hand - golden, never overwritten by the
        # Assign / Guess Assign buttons), "exact" (Assign: exact name match), "guess"
        # (Guess Assign without asking), "" (not assigned)
        self.ayon_assigned_by = ""
        self.model = None
        # Values copied from the AYON folder/task the item is assigned to
        # (wins over parsed values while assigned), and the values parsed from
        # the file name (restored when the assignment is cleared).
        self.ayon_context = {}
        self.parsed_tags = {}

    # -- pairing (review movie <-> main file) ------------------------------
    pair_main = None  # main ImageItem this review is paired to

    @property
    def paired_reviews(self):
        """Review items paired to this main file."""
        return self.__dict__.setdefault("_paired_reviews", [])

    def pair_review(self, review):
        """Pair `review` to this item: it inherits INHERITED_FIELDS live."""
        if review is self or review is None:
            return
        if review.pair_main is not None:
            review.pair_main.unpair_review(review)
        review.pair_main = self
        review.is_review_repre = True
        md = review.metadata
        md["paired_review_of"] = (self.file_path or "").replace("\\", "/")
        md["is_paired_review"] = True
        if review not in self.paired_reviews:
            self.paired_reviews.append(review)
        rp = (review.file_path or "").replace("\\", "/")
        self.metadata["paired_reviews"] = [(r.file_path or "").replace("\\", "/") for r in self.paired_reviews]
        if len(self.paired_reviews) == 1:
            self.review_file_path = rp
            self.metadata["paired_review"] = rp

    def unpair_review(self, review):
        """Undo pair_review: the review shows its own values again."""
        if review in self.paired_reviews:
            self.paired_reviews.remove(review)
        if review.pair_main is self:
            review.pair_main = None
            review.metadata.pop("paired_review_of", None)
            review.metadata.pop("is_paired_review", None)
            review.is_review_repre = False  # the grouping decides again (logic/grouping_engine.py)
        rp = (review.file_path or "").replace("\\", "/")
        self.metadata["paired_reviews"] = [(r.file_path or "").replace("\\", "/") for r in self.paired_reviews]
        if not self.metadata["paired_reviews"]:
            self.metadata.pop("paired_reviews", None)
        if (getattr(self, "review_file_path", "") or "").replace("\\", "/") == rp:
            nxt = self.paired_reviews[0].file_path.replace("\\", "/") if self.paired_reviews else ""
            self.review_file_path = nxt
            if nxt:
                self.metadata["paired_review"] = nxt
            else:
                self.metadata.pop("paired_review", None)

    def pair_members(self):
        """The main file and all its paired reviews (just [self] when not paired)."""
        main = self.pair_main if self.pair_main is not None else self
        return [main] + list(main.paired_reviews)

    def own_fields(self):
        """The item's own values of INHERITED_FIELDS (what it shows when not paired)."""
        return {n: self.__dict__.get("_own_" + n) for n in INHERITED_FIELDS}

    def unpair_all(self):
        """Unpair every review of this item, or this review from its main file."""
        if self.pair_main is not None:
            self.pair_main.unpair_review(self)
        for r in list(self.paired_reviews):
            self.unpair_review(r)

    @property
    def is_review(self):
        """A review movie: marked as a review representation, or paired with footage by name."""
        return bool(getattr(self, "is_review_repre", False) or (self.metadata or {}).get("is_paired_review")
                    or (self.metadata or {}).get("paired_review_of"))

    @property
    def is_hidden_paired_review(self):
        """A review movie that was paired by name with footage (logic/pairing.py).
        It stays in the model so it is published with the footage (CSV), but it is
        not shown as its own item in the canvas or the right panel."""
        return bool((self.metadata or {}).get("paired_review_of"))

    AYON_CONTEXT_KEYS = ("folder_path", "folder_name", "folder_type", "folder_status",
                         "folder_description", "task_name", "task_type",
                         "task_description", "task_status")

    AYON_ATTRIB_PREFIXES = ("ayon_folder_", "ayon_task_", "ayon_project_")

    def set_ayon_attribs(self, folder=None, task=None, project=None):
        """Copy the AYON attributes of the assigned folder and task (and of the project:
        attributes such as client_name often exist only there) into the key & value
        pairs: ayon_folder_frameStart, ayon_task_fps, ayon_project_client_name...
        ({metadata.ayon_folder_frameStart} in checks). Earlier ones are removed first."""
        for k in [k for k in self.metadata if k.startswith(self.AYON_ATTRIB_PREFIXES)]:
            del self.metadata[k]
        ctx = {k: v for k, v in (self.ayon_context or {}).items()
               if not k.startswith(self.AYON_ATTRIB_PREFIXES)}
        for prefix, entity in (("ayon_project_", project), ("ayon_folder_", folder), ("ayon_task_", task)):
            for k, v in sorted(((entity or {}).get("attrib") or {}).items()):
                if v is None or v == "" or isinstance(v, dict):
                    continue
                if isinstance(v, (list, tuple)):
                    if not v:
                        continue
                    v = ", ".join(str(x) for x in v)
                self.metadata[prefix + k] = v
                ctx[prefix + k] = v
        self.ayon_context = ctx

    def remember_ayon_context(self):
        """Snapshot the AYON values currently written into metadata by an assignment."""
        attribs = {k: v for k, v in (self.ayon_context or {}).items()
                   if k.startswith(self.AYON_ATTRIB_PREFIXES)}
        self.ayon_context = {k: self.metadata.get(k, "") for k in self.AYON_CONTEXT_KEYS
                             if self.metadata.get(k)}
        self.ayon_context.update(attribs)

    def clear_ayon_assignment(self):
        """Remove the AYON assignment and fall back to values parsed from the file name."""
        self.ayon_path = ""
        self.ayon_task_name = ""
        self.ayon_task_type = ""
        self.ayon_task_assignee = ""
        self.ayon_assigned_by = ""
        self.ayon_context = {}
        for k in [k for k in self.metadata if k.startswith(self.AYON_ATTRIB_PREFIXES)]:
            del self.metadata[k]  # the AYON folder / task attributes
        if not self.parsed_tags:
            return  # unknown origin (e.g. old project file): leave metadata as it is
        for k in self.AYON_CONTEXT_KEYS:
            if k in self.parsed_tags:
                self.metadata[k] = self.parsed_tags[k]
            else:
                self.metadata.pop(k, None)

    @property
    def effective_version(self):
        v_user = str(getattr(self, "version_user", "")).strip()
        if v_user:
            try:
                return int(v_user)
            except ValueError:
                return v_user
        return self.version

    @property
    def effective_variant(self):
        if self.pair_main is not None:
            return self.pair_main.effective_variant
        v_user = getattr(self, "variant_user", "") or ""
        if v_user.strip():
            return v_user.strip()

        parsed_v = (self.metadata.get("variant_parsed", "") if self.metadata else "") or ""
        var_template = getattr(self, "variant", "") or ""

        if parsed_v and (not var_template or var_template in ("{variant_parsed}", "{variant}")):
            return parsed_v

        if parsed_v and "{variant_parsed}" in var_template:
            return var_template.replace("{variant_parsed}", parsed_v)

        if var_template:
            return var_template

        return parsed_v

for _name in INHERITED_FIELDS:
    setattr(ImageItem, _name, _inherited_field(_name))
del _name


def _norm_fp(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p))) if p else ""


def link_pairs_from_metadata(items):
    """Re-link reviews to their main files from metadata["paired_review_of"]
    (after loading a project or adding rescanned items). Returns the number linked."""
    by_path = {}
    ids = {id(it) for it in items}
    for it in items:
        by_path.setdefault(_norm_fp(getattr(it, "file_path", "")), it)
    n = 0
    for it in items:
        md = getattr(it, "metadata", None) or {}
        target = md.get("paired_review_of")
        if not target or (it.pair_main is not None and id(it.pair_main) in ids):
            continue  # not a review, or already linked to an item of this list
        main = by_path.get(_norm_fp(target))
        if main is None or main is it or main.pair_main is not None:
            continue
        main.pair_review(it)
        n += 1
    return n




# -- File panel category filter (Stills / Sequences / Containers / Other) ------------------
CATEGORY_KINDS = ("stills", "sequences", "containers", "other")


def category_kind(item):
    """Which category toggle an item belongs to: stills, sequences, containers (movies) or other."""
    c = (getattr(item, "category", "") or "").lower()
    if c.startswith("stil"):
        return "stills"
    if c.startswith("vide"):
        return "containers"
    if "seq" in c:
        return "sequences"
    return "other"


def hidden_by_category(item, hidden_kinds):
    """Filtered out by the category toggles. Never a review (paired or its group's movie)
    or an AYON item: those follow their footage / the AYON panel."""
    if not hidden_kinds or getattr(item, "is_ayon_item", False):
        return False
    if getattr(item, "pair_main", None) is not None or getattr(item, "is_review", False):
        return False
    return category_kind(item) in hidden_kinds


def single_main(items):
    """The one item a selection stands for, a paired review counting as its main item
    (Show Reviews selects the pair together) - e.g. for the Inspector. None when the
    selection is more than one item (or empty)."""
    mains = []
    for it in items or []:
        main = getattr(it, "pair_main", None) or it
        if main not in mains:
            mains.append(main)
    return mains[0] if len(mains) == 1 else None
