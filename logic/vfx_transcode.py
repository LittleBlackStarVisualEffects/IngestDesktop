"""vfx-transcode (github.com/jrsndl/vfx-transcode) as seen from IngestDesktop. No Qt.

* where its super-presets are (vfx-transcode.ini next to the executable names the
  studio preferences folder; super_presets.json there, plus a local one next to the exe),
* the review command that uses a super-preset,
* how to start the tuner (vfx-transcode-tuner) on an item, to tune or make super-presets.
"""
import configparser
import json
import os
import re
import subprocess

TUNER_NAMES = ("vfx-transcode-tuner.exe", "vfx-transcode-tuner", "vfx-transcode-tuner.py")


def _expand(path, base):
    """%VAR% / ${VAR} / $VAR and ./ (relative to the exe folder) in an ini path."""
    if not path:
        return ""
    path = re.sub(r"%([^%]+)%", lambda m: os.environ.get(m.group(1), m.group(0)), path.strip().strip('"'))
    path = os.path.expandvars(path)
    if not os.path.isabs(path):
        path = os.path.normpath(os.path.join(base, path))
    return path


def exe_folder(vfxtranscode_path):
    return os.path.dirname(os.path.abspath(vfxtranscode_path)) if vfxtranscode_path else ""


def studio_prefs_folder(vfxtranscode_path):
    """Folder of the studio presets.json / super_presets.json, from vfx-transcode.ini ("" = none)."""
    folder = exe_folder(vfxtranscode_path)
    ini = os.path.join(folder, "vfx-transcode.ini")
    if not folder or not os.path.isfile(ini):
        return ""
    cp = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=(";", "#"))
    try:
        cp.read(ini, encoding="utf-8")
        value = cp.get("vfx-transcode", "studio_prefs", fallback="")
    except (configparser.Error, OSError):
        return ""
    path = _expand(value, folder)
    if path.lower().endswith(".json"):
        path = os.path.dirname(path)
    return path


def super_preset_files(vfxtranscode_path):
    """super_presets.json files the tuner shows: the studio one, then the local one."""
    files = []
    studio = studio_prefs_folder(vfxtranscode_path)
    for folder in (studio, exe_folder(vfxtranscode_path)):
        if folder:
            p = os.path.join(folder, "super_presets.json")
            if os.path.isfile(p) and p not in files:
                files.append(p)
    return files


def super_presets(vfxtranscode_path):
    """[{name, notes, inputs, file}] - the studio ones first; a local one with the same name is skipped."""
    out, seen = [], set()
    for path in super_preset_files(vfxtranscode_path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        for name, sp in (data.get("super_presets") or {}).items():
            if name in seen:
                continue
            seen.add(name)
            sp = sp if isinstance(sp, dict) else {}
            notes = sp.get("notes", "")
            if isinstance(notes, list):
                notes = "\n".join(map(str, notes))
            out.append({"name": name, "notes": notes, "inputs": list(sp.get("inputs") or []), "file": path})
    return out


def fits(sp, category):
    """Does a super-preset fit an IngestDesktop category (stills / sequences / videos / other)?"""
    inputs = [i.lower() for i in (sp.get("inputs") or [])]
    if not inputs:
        return True
    if category == "videos":
        return "movie" in inputs
    if category in ("sequences", "stills"):
        return "exr" in inputs or "image" in inputs
    return True


def review_command(super_preset):
    """Review command template that runs one super-preset (tokens are filled per item)."""
    return f'{{vfxtranscode}} -i "{{file_path}}" -super_preset "{super_preset}" -o "{{prefs_review_path}}"'


THUMB_FORMATS = {"jpg": "jpg", "jpeg": "jpg", "png": "png"}  # what vfx-transcode can write


def thumb_format_arg(thumb_format):
    """vfx-transcode's -thumbnail_format for the thumbnail format from Preferences (".jpg"),
    or "" when it cannot write that format."""
    return THUMB_FORMATS.get(str(thumb_format or ".jpg").lower().lstrip("."), "")


def thumbnail_command(super_preset, thumb_format=".jpg"):
    """Thumbnail-only command with a super-preset's look: -ot without -o makes just the
    thumbnail (no movie, no intermediate frames). The file is {prefs_thumb_path} - the
    thumbnail path from Preferences - written in its format (-thumbnail_format), so
    vfx-transcode keeps the name as it is."""
    fmt = thumb_format_arg(thumb_format) or "jpg"
    return (f'{{vfxtranscode}} -i "{{file_path}}" -super_preset "{super_preset}" '
            f'-ot "{{prefs_thumb_path}}" -thumbnail_format {fmt}')


def preset_thumbnail_command(preset_data, thumb_format=".jpg"):
    """A category preset's thumbnail command from its review super-preset, when the preset's
    "Use Super-preset" (thumbnail) is on and its Review Cmd runs a super-preset; else ""
    (also when the thumbnail format from Preferences is not jpg / png)."""
    p = preset_data or {}
    if not p.get("Thumbnail Use Super Preset", False) or not thumb_format_arg(thumb_format):
        return ""
    name = super_preset_in(p.get("Convert Review Command", ""))
    return thumbnail_command(name, thumb_format) if name else ""


def super_preset_in(command):
    """The super-preset name a review command uses, or ""."""
    m = re.search(r'-super_preset\s+"([^"]+)"|-super_preset\s+(\S+)', command or "")
    return (m.group(1) or m.group(2)) if m else ""


def tuner_path(vfxtranscode_path):
    folder = exe_folder(vfxtranscode_path)
    for name in TUNER_NAMES:
        p = os.path.join(folder, name)
        if folder and os.path.isfile(p):
            return p
    return ""


def tuner_command(vfxtranscode_path, input_path=""):
    """Command line (list) that starts the tuner, on `input_path` when given; [] = no tuner found."""
    tuner = tuner_path(vfxtranscode_path)
    if not tuner:
        return []
    cmd = ["python", tuner] if tuner.endswith(".py") else [tuner]
    if input_path:
        cmd.append(input_path)
    return cmd


def open_tuner(vfxtranscode_path, input_path=""):
    """Start the tuner detached. Returns "" or a sentence saying why it could not start."""
    cmd = tuner_command(vfxtranscode_path, input_path)
    if not cmd:
        return ("vfx-transcode-tuner was not found next to the VFX Transcode executable "
                "(Preferences > Conversions > VFX Transcode Path).")
    try:
        subprocess.Popen(cmd, cwd=exe_folder(vfxtranscode_path), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    except OSError as e:
        return f"Could not start {cmd[0]}: {e}"
    return ""
