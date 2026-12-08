"""Naming-convention wizard logic: from an example file name and the role of each part
to the Auto-Assign regexes (folder, task, variant, sequence, episode, version). No Qt.

    parts = split_example("sq010_sh020_comp_v003.1001.exr")
    # ['sq010', 'sh020', 'comp', 'v003', '1001', 'exr']
    roles = {"sequence": [0], "folder": [0, 1], "task": [2], "version": [3]}
    build_config(parts, roles, separators)  -> {"folder_regex": ..., "folder_parse": "File Name Only", ...}

Every regex is positional ("the 3rd part") and simple, written with the separators of
the example the way you would type it by hand:

    task of sq010_sh020_comp_v003.1001.exr     ^[^_]*_[^_]*_([^_]*)_.*$
    folder (sq010 + sh020)                     ^([^_]*_[^_]*)_.*$
    version                                    ^[^_]*_[^_]*_[^_]*_v(\\d+).*$

A role can also come from a whole folder of the file's path instead: the keys of
FOLDER_KEYS ("Folder +1" = first folder below the scanned folder, "Folder -1" = the
file's own folder...) - the same Parse modes as in Preferences (logic/tag_parser.py).
A role uses either file-name parts or one folder.
"""
import re

ROLES = ("episode", "sequence", "folder", "task", "variant", "version")
ROLE_LABELS = {"episode": "Episode", "sequence": "Sequence", "folder": "AYON Folder (shot / asset)",
               "task": "Task", "variant": "Variant", "version": "Version"}
FOLDER_KEYS = ("Folder +1", "Folder +2", "Folder +3", "Folder -1", "Folder -2", "Folder -3")
RULE_PREFIX = {"episode": "episode", "sequence": "sequence", "folder": "folder", "task": "task",
               "variant": "variant", "version": "version"}


def folder_parts(path, scan_folder=""):
    """{"Folder +1": name, ...} of a file path ("" where the path has no such folder)."""
    from logic.items import ImageItem
    from logic.tag_parser import get_parse_target
    item = ImageItem(path or "", label="x")
    return {k: get_parse_target(item, k, scan_folder) or "" for k in FOLDER_KEYS}


def split_example(name):
    """File name -> (parts, separators): the separators are the text between the parts,
    in order (len(parts) - 1 of them). The extension is the last part."""
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    pieces = re.split(r"([_.\-]+)", name)
    parts, seps = [], []
    for i, piece in enumerate(pieces):
        if i % 2 == 0:
            if piece == "":
                continue
            parts.append(piece)
        elif parts:
            seps.append(piece)
    return parts, seps[:max(0, len(parts) - 1)]


def _gaps(seps, n_parts):
    """Separators between the parts: the list from split_example, or (older callers) a
    string of separator characters - its first one is used between every part."""
    if isinstance(seps, (list, tuple)):
        gaps = list(seps)
    else:
        gaps = [(seps or "_")[0]] * max(0, n_parts - 1)
    return gaps + ["_"] * max(0, n_parts - 1 - len(gaps))


def _not(sep):
    """[^x]* for the separator `sep` (its first character: _ . or -, none needs escaping
    inside the brackets)."""
    return "[^" + sep[0] + "]*"


def _lit(sep):
    """The separator as regex text: only the dot needs a backslash."""
    return sep.replace(".", "\\.")


def _prefix(index, gaps):
    return "".join(_not(gaps[j]) + _lit(gaps[j]) for j in range(index))


def part_regex(index, count, seps, n_parts=None):
    """Regex whose group 1 is parts index..index+count-1 (with the separators between
    them), e.g. ^[^_]*_([^_]*_[^_]*)_.*$. n_parts: how many parts the example has."""
    n = n_parts if n_parts is not None else index + count + 1
    gaps = _gaps(seps, n)
    last = index + count - 1
    group = "".join(_not(gaps[j]) + _lit(gaps[j]) for j in range(index, last))
    if last < len(gaps):
        return f"^{_prefix(index, gaps)}({group}{_not(gaps[last])}){_lit(gaps[last])}.*$"
    return f"^{_prefix(index, gaps)}({group}.*)$"


def version_regex(index, seps, part="", n_parts=None):
    """Version at part `index`: what comes before the digits in the example (v, V, ver...)
    stays as text, group 1 is the number, e.g. ^[^_]*_[^_]*_v(\\d+).*$."""
    n = n_parts if n_parts is not None else index + 2
    lead = re.match(r"\D*", part or "").group(0)
    return f"^{_prefix(index, _gaps(seps, n))}{re.escape(lead)}(\\d+).*$"


def build_config(parts, roles, seps, clear_unused=False):
    """Preferences values for the roles that were set ({key: value}); other keys are not touched.

    roles: {role: [part indexes]} - indexes must be consecutive for one role.
    clear_unused: roles without parts get an empty regex (= not parsed); the version
    keeps its regex (an empty one would take the first number in the name)."""
    out = {}
    if clear_unused:
        for role in ROLES:
            if role != "version" and not (roles or {}).get(role):
                out[f"{role}_regex"] = ""
                out[f"{role}_repl"] = ""
    for role, keys in (roles or {}).items():
        if role not in ROLES:
            continue
        folders = [k for k in keys if isinstance(k, str)]
        idxs = sorted(set(i for i in keys if isinstance(i, int) and 0 <= i < len(parts)))
        if folders and idxs:
            raise ValueError(f"{ROLE_LABELS.get(role, role)}: use parts of the file name or one folder, not both")
        if len(folders) > 1:
            raise ValueError(f"{ROLE_LABELS.get(role, role)}: only one folder")
        if folders:
            if folders[0] not in FOLDER_KEYS:
                continue
            out[f"{role}_parse"] = folders[0]
            out[f"{role}_regex"] = r"[vV]?(\d+)" if role == "version" else r"^(.*)$"
            out[f"{role}_repl"] = ""
            if role == "task":
                out["fixed_task_name_enabled"] = False
            continue
        if not idxs:
            continue
        if idxs != list(range(idxs[0], idxs[-1] + 1)):
            raise ValueError(f"{ROLE_LABELS.get(role, role)}: the parts must be next to each other")
        key = "folder" if role == "folder" else ("variant" if role == "variant" else role)
        if role == "version":
            out["version_regex"] = version_regex(idxs[0], seps, parts[idxs[0]], len(parts))
            out["version_parse"] = "File Name Only"
            out["version_repl"] = ""
            continue
        out[f"{key}_regex"] = part_regex(idxs[0], len(idxs), seps, len(parts))
        out[f"{key}_parse"] = "File Name Only"
        out[f"{key}_repl"] = ""
        if role == "task":
            out["fixed_task_name_enabled"] = False
    return out


def rules(config):
    """[(role, parse, regex, repl, capitalization)] - the Auto-Assign rules in `config`."""
    from logic.settings import value
    out = []
    for role in ROLES:
        k = RULE_PREFIX[role]
        caps = "-" if role == "version" else value(config, f"{k}_capitalization")
        parse = value(config, f"{k}_parse")
        regex = value(config, f"{k}_regex")
        if role == "task" and value(config, "fixed_task_name_enabled"):
            parse, regex = "Fixed Task Name", value(config, "fixed_task_name")
        out.append((role, parse, regex, value(config, f"{k}_repl"), caps))
    return out


def preview(file_names, config, scan_folder=""):
    """[(file name, {folder_name, task_name, variant_parsed, sequence, episode, version})] with the
    given Auto-Assign settings - what the scanner would parse. File names may be full paths
    (needed for the Folder +N / -N parse modes, with scan_folder)."""
    from logic.items import ImageItem
    from logic.tag_parser import parse_item_tags
    rows = []
    for fn in file_names:
        item = ImageItem(fn, label=fn)
        parse_item_tags(item, config, scan_folder)
        md = item.metadata or {}
        rows.append((fn, {"folder_name": md.get("folder_name", ""), "task_name": md.get("task_name", ""),
                          "variant_parsed": md.get("variant_parsed", ""), "sequence": md.get("sequence", ""),
                          "episode": md.get("episode", ""), "version": item.version}))
    return rows
