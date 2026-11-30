"""Preferences, presets and session state - one table, three files.

Files (all next to the application, never relative to the current directory):

  config.json                 Preferences, grouped by the Preferences-dialog tab
                              ({"format": 2, "General": {...}, "AYON": {...}, ...}).
  <presets>/users/<USER>.json The same, per user (when a Presets Folder is set).
  <presets>/<name>.json       A preset = a named, saved set of Preferences.
                              Presets never contain window/session state.
  session.json                Window and panel state (geometry, splitters,
                              filters, last folder, recent folders, AYON
                              selection, active preset). Saved often.
  install.json                Per-machine paths and settings - never credentials.
  secrets.json                Credentials only (SECRET_KEYS: AYON / Ftrack API keys).
                              Both files are git-ignored; see load_install / save_install.

In memory everything stays one flat dict (`self.config`) with the same key names
as before, so existing code keeps working; this module only decides which file a
key belongs to, which tab it is shown under, and what its default is.

Old flat files are read transparently (see `flatten`) and are rewritten in the
new layout on the next save.
"""
import json
import os
import tempfile

FORMAT_VERSION = 2

from logic import schema
from logic.schema import DEFAULT_CMD_STILLS, DEFAULT_CMD_VIDEOS, DEFAULT_CMD_SEQUENCES  # noqa: F401

# Preference sections = Preferences dialog tabs. key -> default.
# Built from logic/schema.py, the one table that describes every preference.
PREFERENCES = schema.preferences_by_section()

# Window / panel state: saved to session.json, never into presets.
SESSION = {
    "active_preset": "",
    "prefs_view_level": "All",   # Preferences: Basic / Advanced / All (gui/prefs_filter.py)
    "geometry": None,
    "h_splitter": None,
    "v_splitter": None,
    "center_top_splitter": None,
    "last_source_folder": "",
    "recent_folders": [],
    "ayon_search_text": "",
    "ayon_search_column": 0,
    "ayon_selected_folder": "",
    "ayon_selected_task": "",
    "ayon_show_thumbs": True,
    "filter_age_enabled": False,
    "filter_age_value": 1,
    "filter_age_units": "days",
    "filter_files_only": False,
    "filter_flat": False,
    "filter_ignore_enabled": True,
    "filter_ignore_text": "",
    "filter_search_enabled": False,
    "filter_search_text": "",
    "filter_sequences": True,
    "filter_v_stack": False,
    "filter_toggles": {},
    "filter_hidden_categories": [],  # File panel category toggles that are off
    "check_duplicates": True,
    "check_versions": True,
    "player_mode": "stop",
    "thumbnails_show_text": True,
    "thumbnails_show_info": False,
    "thumbnails_show_frames": True,
    "show_reviews": True,
    "log_height": 200,          # log panel height (drag its top edge)
    "log_verbosity": "verbose",  # minimal | normal | verbose (log context menu)
    # "footage|review" pairs the user unpaired (a rescan does not pair them again)
    "unpaired_reviews": [],
    # "footage|thumbnail" pairs the user unpaired (a rescan does not pair them again)
    "unpaired_thumbnails": [],
    # "main|review" pairs made by hand ("Pair" / "Pair as main"); a rescan keeps them
    "manual_pairs": [],
    # "footage|thumbnail" set by hand (File panel > Set as Thumbnail); a rescan keeps them
    "manual_thumbnails": [],
}

# Keys that belong to install.json (per machine). Listed so they are never
# written into config.json / presets.
INSTALL_KEYS = {
    "presets_folder", "ayon_server_url", "traypublisher_path", "ffmpeg_path", "ffprobe_path",
    "oiiotool_path", "vfxtranscode", "ocio_config", "ayon_api_key", "ingest_log_folder",
    "per_project_logging", "ayon_thumbnails_cache", "ftrack_server", "ftrack_api_user",
    "ftrack_api_key", "deadline_job_name", "deadline_department", "deadline_pool",
    "deadline_secondary_pool", "deadline_group", "deadline_priority", "deadline_machine_limit",
    "deadline_concurrent_tasks", "sessions_folder", "load_last_session", "allow_python_repl",
}

# Credentials: kept in secrets.json only, never in install.json, config.json, presets
# or project files.
SECRET_KEYS = ("ayon_api_key", "ftrack_api_key")


def load_install(folder):
    """Read install.json + secrets.json from `folder` -> (one flat dict, needs_save).

    secrets.json wins for SECRET_KEYS. needs_save is True when the files should be
    rewritten in the split layout: credentials found in install.json (they are moved
    to secrets.json), or other keys found in secrets.json (an old whole-file
    secrets.json - those keys move to install.json unless install.json has them)."""
    install = read_json(os.path.join(folder, "install.json"))
    secrets = read_json(os.path.join(folder, "secrets.json"))
    install = install if isinstance(install, dict) else {}
    secrets = secrets if isinstance(secrets, dict) else {}
    merged = {k: v for k, v in install.items() if k not in SECRET_KEYS}
    for k, v in secrets.items():  # old whole-file secrets.json: fill what install.json lacks
        if k not in SECRET_KEYS and k not in merged:
            merged[k] = v
    for k in SECRET_KEYS:
        val = secrets.get(k) or install.get(k)
        if val:
            merged[k] = val
    needs_save = (any(k in install for k in SECRET_KEYS)
                  or any(k not in SECRET_KEYS for k in secrets))
    return merged, needs_save


def split_install(data):
    """(install part, secrets part) of the flat dict."""
    data = data or {}
    return ({k: v for k, v in data.items() if k not in SECRET_KEYS},
            {k: data[k] for k in SECRET_KEYS if data.get(k)})


def save_install(folder, data):
    """Write the flat dict back: credentials to secrets.json, the rest to install.json."""
    install, secrets = split_install(data)
    write_json_atomic(os.path.join(folder, "install.json"), install)
    secrets_path = os.path.join(folder, "secrets.json")
    if secrets or os.path.exists(secrets_path):
        write_json_atomic(secrets_path, secrets)


# Old key -> new key (values are moved on load)
RENAMED = {
    "high_res_size": "thumb_size",
    "thumbnail_size": "default_thumb_size",
    "ayon_project_name": "ayon_project",
    "last_ayon_project": "ayon_project",
}
# Keys that are no longer used anywhere
REMOVED = {"low_res_size", "thumbnails_per_row", "ayon_play_sound_on_finish", "format",
           "review_representations"}  # replaced by review_extensions (default .mp4 only)

KEY_SECTION = {k: sec for sec, keys in PREFERENCES.items() for k in keys}


def pref_keys():
    return set(KEY_SECTION)


def defaults():
    out = {}
    for keys in PREFERENCES.values():
        out.update(json.loads(json.dumps(keys)))   # deep copy
    out.update(json.loads(json.dumps(SESSION)))
    return out


def flatten(data):
    """Accept a sectioned (format 2) or an old flat dict; return a flat dict."""
    if not isinstance(data, dict):
        return {}
    if data.get("format") == FORMAT_VERSION:
        flat = {}
        for sec, val in data.items():
            if sec == "format":
                continue
            if isinstance(val, dict) and (sec in PREFERENCES or sec in ("Session", "Other")):
                flat.update(val)
            else:
                flat[sec] = val
        return migrate(flat)
    return migrate(dict(data))


def migrate(flat):
    """Rename/remove legacy keys. The first non-empty value of a renamed key wins."""
    for old, new in RENAMED.items():
        if old in flat:
            val = flat.pop(old)
            if val not in (None, "") and flat.get(new) in (None, ""):
                flat[new] = val
    for k in REMOVED:
        flat.pop(k, None)
    return flat


def sectioned_preferences(flat):
    """Preferences only (no session, no install keys), grouped by dialog tab."""
    out = {"format": FORMAT_VERSION}
    for sec, keys in PREFERENCES.items():
        out[sec] = {k: flat[k] for k in keys if k in flat}
    # keep unknown keys (e.g. added by a newer version) instead of dropping them
    other = {k: v for k, v in flat.items()
             if k not in KEY_SECTION and k not in SESSION and k not in INSTALL_KEYS
             and k not in RENAMED and k not in REMOVED and not k.startswith("_")}
    if other:
        out["Other"] = other
    return out


def session_state(flat):
    return {"format": FORMAT_VERSION, "Session": {k: flat[k] for k in SESSION if k in flat}}


def preferences_only(flat):
    """Flat dict of preference values (what a preset contains)."""
    return {k: v for k, v in flat.items()
            if k not in SESSION and k not in INSTALL_KEYS and k not in RENAMED
            and k not in REMOVED and not k.startswith("_")}


def with_aliases(flat):
    """Older code still reads these names; keep them in sync in memory only."""
    proj = flat.get("ayon_project", "")
    flat["ayon_project_name"] = proj
    flat["last_ayon_project"] = proj
    flat["high_res_size"] = flat.get("thumb_size", 512)
    flat["thumbnail_size"] = flat.get("default_thumb_size", 150)
    return flat


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        print(f"[Prefs] Cannot read {path}: {e}")
        return None


def write_json_atomic(path, data):
    """Write JSON via a temp file + rename, so a crash never leaves a half-written file."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
