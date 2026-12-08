"""Parse version and tags (folder_name, task_name, variant_parsed, sequence,
episode) from an item's file name or path, using the Auto-Assign preferences.

Pure Python (no Qt) so it can run inside the scanner thread *before* presets
and grouping are evaluated, and be unit-tested on its own.
"""
import os
from logic.settings import value
import re
import logging

from utils import apply_capitalization
from logic.repl import apply_repl


def get_parse_target(item, parse_mode, scan_folder=""):
    """Helper to compute target string for regex matching according to parse_mode."""
    file_path = getattr(item, "file_path", "") or ""
    file_path_norm = file_path.replace("\\", "/")
    dir_norm = os.path.dirname(file_path_norm)
    filename = os.path.basename(file_path_norm)

    if parse_mode == "Path Only":
        return dir_norm
    elif parse_mode == "Full Path":
        return file_path_norm
    elif parse_mode and parse_mode.startswith("Folder +"):
        try:
            n = int(parse_mode.replace("Folder +", "").strip())
        except ValueError:
            n = 1
        if scan_folder:
            scan_norm = scan_folder.replace("\\", "/").rstrip("/")
            if dir_norm.lower().startswith(scan_norm.lower()):
                rel = dir_norm[len(scan_norm):].strip("/")
                parts = [p for p in rel.split("/") if p and p != "."]
                if 0 <= (n - 1) < len(parts):
                    return parts[n - 1]
        return ""
    elif parse_mode and parse_mode.startswith("Folder -"):
        try:
            n = int(parse_mode.replace("Folder -", "").strip())
        except ValueError:
            n = 1
        parts = [p for p in dir_norm.split("/") if p]
        if 0 <= (n - 1) < len(parts):
            return parts[-n]
        return ""
    else:
        # Default: "File Name Only"
        return filename


def parse_item_tags(item, config, scan_folder=""):
    """Parse filename or path using regexes and repl expressions according to parse settings and store in item.metadata."""

    def _apply_repl(match, repl_str, default_val):
        """Third step: the Repl - groups, filters, or (only when allowed) a lambda. See logic/repl.py."""
        return apply_repl(match, repl_str, default_val, config)

    # Version
    # 1. First: Parse dropdown target
    v_parse = value(config, "version_parse")
    v_target = get_parse_target(item, v_parse, scan_folder)
    v_regex = value(config, "version_regex")
    v_repl = value(config, "version_repl")

    if v_target:
        v_pattern = v_regex if v_regex else r"(\d+)"
        try:
            # 2. Second: Regex
            v_match = re.search(v_pattern, v_target)
            if v_match:
                # 3. Third: Repl
                if v_repl and v_repl.strip():
                    ver_str = _apply_repl(v_match, v_repl, "")
                else:
                    groups = v_match.groups()
                    if len(groups) >= 2:
                        ver_str = groups[1]
                    elif len(groups) == 1:
                        ver_str = groups[0]
                    else:
                        ver_str = v_match.group(0)

                digits_match = re.search(r"\d+", ver_str)
                if digits_match:
                    item.version = int(digits_match.group(0))
                elif ver_str.isdigit():
                    item.version = int(ver_str)
        except (ValueError, IndexError, re.error, Exception) as e:
            logging.error(f"Error parsing version for {item.filename}: {e}")

    # Tags (folder_name, task_name, variant_parsed, sequence, episode)
    tag_config = {
        "folder_name": (value(config, "folder_parse"), value(config, "folder_regex"), value(config, "folder_repl"), value(config, "folder_capitalization")),
        "task_name": (value(config, "task_parse"), value(config, "task_regex"), value(config, "task_repl"), value(config, "task_capitalization")),
        "variant_parsed": (value(config, "variant_parse"), value(config, "variant_regex"), value(config, "variant_repl"), value(config, "variant_capitalization")),
        "sequence": (value(config, "sequence_parse"), value(config, "sequence_regex"), value(config, "sequence_repl"), value(config, "sequence_capitalization")),
        "episode": (value(config, "episode_parse"), value(config, "episode_regex"), value(config, "episode_repl"), value(config, "episode_capitalization"))
    }

    # An item from AYON (a representation) keeps its values; a file gets exactly what the
    # current rules give - a rule that no longer matches clears the old value, so changing
    # Auto-Assign preferences takes effect on items that are already loaded.
    from_ayon = bool(getattr(item, "is_ayon_item", False))
    for tag, (parse_mode, pattern, repl, cap_style) in tag_config.items():
        if not from_ayon:
            item.metadata.pop(tag, None)
        if tag == "task_name" and value(config, "fixed_task_name_enabled"):
            val = value(config, "fixed_task_name")
            val = apply_capitalization(val, cap_style)
            item.metadata["task_name"] = val
            logging.info(f"Using fixed task_name={val} for {item.filename}")
            continue

        # 1. First: Parse dropdown target
        target_str = get_parse_target(item, parse_mode, scan_folder)
        if not target_str:
            continue

        # 2. Second: Regex
        pattern_to_use = pattern if pattern else (r"(.*)" if parse_mode != "File Name Only" or repl else None)
        if not pattern_to_use:
            continue

        try:
            match = re.search(pattern_to_use, target_str)
        except re.error as e:
            logging.error(f"Regex error for {tag}: {e}")
            match = None

        if match:
            default_val = match.group(1) if match.groups() else match.group(0)
            # 3. Third: Repl
            val = _apply_repl(match, repl, default_val)
        elif parse_mode and (parse_mode.startswith("Folder +") or parse_mode.startswith("Folder -")):
            val = target_str
        else:
            val = None

        if val is not None:
            # 4. Fourth: Capitalization
            val = apply_capitalization(val, cap_style)
            item.metadata[tag] = val
            logging.info(f"Parsed tag {tag}={val} from {target_str} (mode: {parse_mode})")
        else:
            logging.debug(f"Regex {tag} did not match {target_str} with pattern {pattern}")

    # Remember what came from the file name so clearing an AYON assignment can restore it
    item.parsed_tags = {k: item.metadata[k] for k in ("folder_name", "task_name", "variant_parsed", "sequence", "episode")
                        if k in item.metadata}
