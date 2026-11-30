"""Naming-convention wizard logic: from an example file name and the role of each part
to the Auto-Assign regexes (folder, task, variant, sequence, episode, version). No Qt.

    parts = split_example("sq010_sh020_comp_v003.1001.exr")
    # ['sq010', 'sh020', 'comp', 'v003', '1001', 'exr']
    roles = {"sequence": [0], "folder": [0, 1], "task": [2], "version": [3]}
    build_config(parts, roles, separators)  -> {"folder_regex": ..., "folder_parse": "File Name Only", ...}

Every regex is positional ("the 2nd and 3rd part"), anchored at the start of the file
name, and tolerant of which separator (_ . -) is used between the parts.
"""
import re

ROLES = ("episode", "sequence", "folder", "task", "variant", "version")
ROLE_LABELS = {"episode": "Episode", "sequence": "Sequence", "folder": "AYON Folder (shot / asset)",
               "task": "Task", "variant": "Variant", "version": "Version"}
_SEP_CHARS = "_.-"


def split_example(name):
    """File name -> (parts, separators found). The extension is the last part."""
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    parts = [p for p in re.split(r"[_.\-]+", name) if p != ""]
    seps = "".join(ch for ch in _SEP_CHARS if ch in name)
    return parts, seps or "_"


def _cls(seps):
    """The separators as the inside of a [...] character class."""
    return "".join("\\" + c if c in "-.]^\\" else c for c in seps)


def part_regex(index, count, seps):
    """Regex whose group 1 is parts index..index+count-1 (joined by their separators)."""
    c = _cls(seps)
    word = f"[^{c}]+"
    prefix = f"^(?:{word}[{c}]+){{{index}}}" if index else "^"
    group = word + (f"(?:[{c}]+{word}){{{count - 1}}}" if count > 1 else "")
    return f"{prefix}({group})"


def version_regex(index, seps):
    """Version at part `index`, with or without a leading v: group 1 is the number."""
    c = _cls(seps)
    word = f"[^{c}]+"
    prefix = f"^(?:{word}[{c}]+){{{index}}}" if index else "^"
    return f"{prefix}[vV]?(\\d+)"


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
    for role, idxs in (roles or {}).items():
        idxs = sorted(set(i for i in idxs if 0 <= i < len(parts)))
        if not idxs or role not in ROLES:
            continue
        if idxs != list(range(idxs[0], idxs[-1] + 1)):
            raise ValueError(f"{ROLE_LABELS.get(role, role)}: the parts must be next to each other")
        key = "folder" if role == "folder" else ("variant" if role == "variant" else role)
        if role == "version":
            out["version_regex"] = version_regex(idxs[0], seps)
            out["version_parse"] = "File Name Only"
            out["version_repl"] = ""
            continue
        out[f"{key}_regex"] = part_regex(idxs[0], len(idxs), seps)
        out[f"{key}_parse"] = "File Name Only"
        out[f"{key}_repl"] = ""
        if role == "task":
            out["fixed_task_name_enabled"] = False
    return out


def preview(file_names, config):
    """[(file name, {folder_name, task_name, variant_parsed, sequence, episode, version})] with the
    given Auto-Assign settings - what the scanner would parse."""
    from logic.items import ImageItem
    from logic.tag_parser import parse_item_tags
    rows = []
    for fn in file_names:
        item = ImageItem(fn, label=fn)
        parse_item_tags(item, config)
        md = item.metadata or {}
        rows.append((fn, {"folder_name": md.get("folder_name", ""), "task_name": md.get("task_name", ""),
                          "variant_parsed": md.get("variant_parsed", ""), "sequence": md.get("sequence", ""),
                          "episode": md.get("episode", ""), "version": item.version}))
    return rows
