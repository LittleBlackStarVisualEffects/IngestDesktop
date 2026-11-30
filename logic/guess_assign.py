"""Guess Assign: find the AYON folder, task and variant for items without an exact match.

AYON is the source of truth: every item should get one of the project's existing
folders (the best guess is always offered, even a weak one). How the folder is guessed
is a Rule the artist can change in the Guess window (gui/fuzzy_assign_dialog.py):

  Folder  - source text: "file" (file name), "label", "path" (folders of the file path)
            or "rules" (the Auto-Assign regexes - used by default when the active preset's
            name starts with the AYON project name); groups: which parts of the text to use,
            1 = first, -1 = last, several are joined ("" = try every part and pairs of parts).
  Task    - "type" or "name" + a list of wanted values (case-insensitive); the first task of
            the folder that matches, else the folder's first task.
  Variant - "parsed" (the item's variant), "user" (Variant User) or "pick" (one of the
            variants already published under the item's AYON task).

learn_rule() finds the folder rule that agrees with folders the artist picked by hand,
so the rest can be guessed again the same way. No Qt here.
"""
import os
import re
from difflib import SequenceMatcher

from logic.fuzzy_match import folder_candidates, score

FOLDER_SOURCES = ("file", "label", "path", "rules")
_SEP = re.compile(r"[_\-.\s]+")
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z][a-z])")   # plateBg -> plate Bg ("uppercase surrounded by lowercase")


class Rule:
    __slots__ = ("folder_on", "folder_source", "folder_groups", "task_on", "task_mode", "task_values",
                 "variant_on", "variant_mode", "include_path", "exclude_paths", "variant_value",
                 "variant_groups")

    def __init__(self, folder_on=True, folder_source="label", folder_groups="1 2", task_on=True,
                 task_mode="name", task_values="", variant_on=True, variant_mode="parsed",
                 include_path="/shots", exclude_paths="", variant_value="", variant_groups=""):
        self.variant_groups = variant_groups  # "Parsed" mode: parts of the folder text that make the variant
        self.folder_on, self.folder_source, self.folder_groups = folder_on, folder_source, folder_groups
        self.include_path, self.exclude_paths = include_path, exclude_paths
        self.variant_value = variant_value  # "Variant User" mode: the variant every row gets
        self.task_on, self.task_mode, self.task_values = task_on, task_mode, task_values
        self.variant_on, self.variant_mode = variant_on, variant_mode

    def to_config(self):
        return {f"guess_{k}": getattr(self, k) for k in self.__slots__}

    @classmethod
    def from_config(cls, cfg):
        r = cls()
        for k in cls.__slots__:
            if f"guess_{k}" in (cfg or {}):
                setattr(r, k, cfg[f"guess_{k}"])
        if r.folder_source not in FOLDER_SOURCES:
            r.folder_source = "label"
        return r

    def __repr__(self):
        return f"Rule({self.folder_source} {self.folder_groups!r})"


# -- which AYON folders may be used -------------------------------------------------
def norm_ayon_path(p):
    """'assets/props/' -> '/assets/props' (the leading slash is added when missing)."""
    p = (p or "").strip().replace("\\", "/").rstrip("/")
    if not p:
        return ""
    return p if p.startswith("/") else "/" + p


def _under(path, root):
    path, root = (path or "").lower(), root.lower()
    return path == root or path.startswith(root + "/")


def allowed_folders(folders, rule):
    """The folders the rule may guess: under 'Only under' (if set), not under any 'Skip' path."""
    inc = norm_ayon_path(getattr(rule, "include_path", ""))
    exc = [norm_ayon_path(x) for x in str(getattr(rule, "exclude_paths", "") or "").split()]
    exc = [x for x in exc if x]
    out = []
    for f in folders or []:
        path = f.get("path") or ""
        if inc and not _under(path, inc):
            continue
        if any(_under(path, x) for x in exc):
            continue
        out.append(f)
    return out


# -- text -> groups ---------------------------------------------------------------
def split_groups(text, source):
    """'sh010_plateBg_v003.exr' (file) -> ['sh010', 'plate', 'Bg', 'v003'];
    'D:/proj/sq010/sh0010/plates' (path) -> ['D:', 'proj', 'sq010', 'sh0010', 'plates']."""
    text = text or ""
    if source == "path":
        return [p for p in re.split(r"[\\/]+", text) if p]
    out = []
    for part in _SEP.split(text):
        if part:
            out += [p for p in _CAMEL.sub(" ", part).split(" ") if p]
    return out


def parse_groups(spec):
    """'1 -1' -> [1, -1]; anything that is not a non-zero number is skipped."""
    out = []
    for tok in str(spec or "").replace(",", " ").split():
        try:
            n = int(tok)
        except ValueError:
            continue
        if n != 0:
            out.append(n)
    return out


def pick(groups, indices):
    """Groups at the 1-based (or negative) indices, joined with '_'; '' if any is missing."""
    parts = []
    for n in indices:
        i = n - 1 if n > 0 else len(groups) + n
        if not 0 <= i < len(groups):
            return ""
        parts.append(groups[i])
    return "_".join(parts)


def source_text(item, source):
    fp = getattr(item, "file_path", "") or ""
    if source == "label":
        return getattr(item, "label", "") or ""
    if source == "path":
        return os.path.dirname(fp)
    if source == "rules":
        return (getattr(item, "metadata", None) or {}).get("folder_name", "") or ""
    name = os.path.basename(fp)
    name = re.sub(r"\.#+|\.%0\d+d|\.\d+(?=\.[^.]+$)", "", name)  # sequence counter
    return os.path.splitext(name)[0]


def queries(item, rule):
    """The texts to look the folder up with, best first."""
    text = source_text(item, rule.folder_source)
    if rule.folder_source == "rules":
        return [text] if text else []
    groups = split_groups(text, rule.folder_source)
    idx = parse_groups(rule.folder_groups)
    if idx:
        q = pick(groups, idx)
        return [q] if q else []
    # no groups given: every part and every pair of neighbouring parts, then the whole text
    out = list(groups)
    out += [f"{a}_{b}" for a, b in zip(groups, groups[1:])]
    if text:
        out.append(text)
    seen, uniq = set(), []
    for q in out:
        if q and q.lower() not in seen:
            seen.add(q.lower())
            uniq.append(q)
    return uniq


def folder_guesses(item, rule, folders, top=8):
    """[(score, folder), ...] best first. AYON is the truth: weak guesses are kept too, and
    when nothing is similar the closest folders are still offered. Only folders with tasks
    count (an item is assigned to a folder's task)."""
    folders = allowed_folders(folders, rule)
    usable = [f for f in folders if f.get("tasks")] or list(folders)
    if not usable:
        return []
    qs = queries(item, rule)
    best = {}
    for q in qs:
        for s, f in folder_candidates(q, usable, top=top, min_score=0.3):
            key = f.get("path")
            if key not in best or s > best[key][0]:
                best[key] = (s, f)
    if not best:  # nothing similar: still offer the closest ones
        text = source_text(item, rule.folder_source) or (qs[0] if qs else "")
        for s, f in folder_candidates(text or "x", usable, top=top, min_score=0.0):
            best.setdefault(f.get("path"), (s, f))
    out = sorted(best.values(), key=lambda sf: (-sf[0], sf[1].get("path") or ""))
    return out[:top]


# -- task / variant -----------------------------------------------------------------
def pick_task(tasks, rule):
    """The folder's task that fits the rule, else its first task (None without tasks)."""
    tasks = list(tasks or [])
    if not tasks:
        return None
    if rule.task_on:
        wanted = [v.lower() for v in str(rule.task_values or "").split() if v]
        key = "type" if rule.task_mode == "type" else "name"
        for w in wanted:
            for t in tasks:
                if (t.get(key) or "").lower() == w or (key == "name" and (t.get("label") or "").lower() == w):
                    return t
    return tasks[0]


def variant_of_product(product):
    """'renderMain' with type 'render' -> 'Main' (as the AYON panel does)."""
    name, ptype = product.get("name") or "", product.get("type") or ""
    return name[len(ptype):] if ptype and name.startswith(ptype) else name


def task_variants(products, task):
    """Variants of the products published under this task (sorted, unique)."""
    if not task:
        return []
    tid, tname = str(task.get("id") or ""), (task.get("name") or "").lower()
    out = set()
    for p in products or []:
        if (tid and str(p.get("task_id") or "") == tid) or (tname and (p.get("task_name") or "").lower() == tname):
            v = variant_of_product(p)
            if v:
                out.add(v)
    return sorted(out, key=str.lower)


def variant_source(rule):
    """The text the variant parts are taken from: the folder's text (the label for 'rules')."""
    return rule.folder_source if rule.folder_source in ("file", "label", "path") else "label"


def variant_from_parts(item, rule):
    """'Parsed' with Parts for the variant: those parts of the same text the folder is
    looked for in, e.g. label 'sh010_plate_bg_v003', parts '2 3' -> 'plate_bg'. '' = not set."""
    idx = parse_groups(getattr(rule, "variant_groups", "") or "")
    if not idx:
        return ""
    src = variant_source(rule)
    return pick(split_groups(source_text(item, src), src), idx)


def pick_variant(item, rule, existing=None, model=None):
    """The variant shown for the item: parsed / Variant User / best of the existing ones."""
    if not rule.variant_on:
        return ""
    parsed = ""
    try:
        parsed = model.variant_value(item) if model is not None else ""
    except Exception:
        parsed = ""
    parsed = parsed or getattr(item, "effective_variant", "") or ""
    from_parts = variant_from_parts(item, rule)
    if rule.variant_mode == "parsed" and from_parts:
        return from_parts
    if rule.variant_mode == "user":
        return (getattr(rule, "variant_value", "") or "").strip() or getattr(item, "variant_user", "") or parsed
    if rule.variant_mode == "pick" and existing:
        return max(existing, key=lambda v: SequenceMatcher(None, v.lower(), parsed.lower()).ratio())
    return parsed


# -- learning from the artist's picks -------------------------------------------------
def candidate_rules(items, base):
    """Folder rules worth trying: each source x each single group / pair / the whole text."""
    longest = max((len(split_groups(source_text(it, s), s)) for it in items for s in ("file", "label", "path")),
                  default=0)
    n = min(longest, 8)
    specs = [""]
    specs += [str(i) for i in range(1, n + 1)] + [str(-i) for i in range(1, n + 1)]
    specs += [f"{i} {i + 1}" for i in range(1, n)] + [f"{-i - 1} {-i}" for i in range(1, n)]
    out = []
    for src in ("file", "label", "path", "rules"):
        for spec in (specs if src != "rules" else [""]):
            r = Rule(**{k: getattr(base, k) for k in Rule.__slots__})
            r.folder_source, r.folder_groups = src, spec
            out.append(r)
    return out


def learn_rule(picked, folders, base):
    """picked: [(item, folder_dict)] chosen by hand. Returns (rule, hits) - the folder rule
    whose best guess is the picked folder for the most picked items (ties: the more
    specific rule, then the higher total score). (base, 0) when nothing agrees."""
    if not picked:
        return base, 0
    best, best_key = base, (0, 0, 0.0)
    for r in candidate_rules([it for it, _f in picked], base):
        hits, total = 0, 0.0
        for item, folder in picked:
            g = folder_guesses(item, r, folders, top=1)
            if g and g[0][1].get("path") == folder.get("path"):
                hits += 1
                total += g[0][0]
        key = (hits, 1 if r.folder_groups else 0, total)
        if key > best_key:
            best, best_key = r, key
    return best, best_key[0]


def preset_matches_project(preset_name, project_name):
    """The active preset is made for this AYON project (its name starts with the project's)."""
    p, proj = (preset_name or "").strip().lower(), (project_name or "").strip().lower()
    return bool(p and proj and p.startswith(proj))


def default_rule(cfg, preset_name="", project_name=""):
    """The rule from the config; with a preset made for this project, the Auto-Assign rules."""
    r = Rule.from_config(cfg)
    if not (cfg or {}).get("guess_folder_source") and preset_matches_project(preset_name, project_name):
        r.folder_source = "rules"
    return r


__all__ = ["Rule", "split_groups", "parse_groups", "pick", "queries", "folder_guesses", "pick_task",
           "task_variants", "pick_variant", "learn_rule", "default_rule", "preset_matches_project",
           "score"]
