"""Remembered pairing decisions, per folder, in one file next to config.json.

The decisions are the user's Unpair Review / Unpair Thumbnail, Pair / Pair as main and
Set as Review / Set as Thumbnail (logic/pairing.py REMEMBERED_PAIRING_KEYS). Every entry
is "pathA|pathB" with absolute paths. They used to live in session.json (per user, read
only by the window); now:

  * pairing.json (next to config.json) holds every decision, for every folder;
  * a scan works with the decisions under the scanned folder only (decisions_for);
  * the window writes changes back right away (store_for), core.Session reads the same
    file, so the command line and an API pair files exactly like the app;
  * project files keep their own copy and merge it in when opened.

No Qt here.
"""
import os

from logic.pairing import REMEMBERED_PAIRING_KEYS, _norm_path, _entry_touches

STORE_NAME = "pairing.json"
FORMAT = 1


def store_path(folder):
    return os.path.join(folder, STORE_NAME)


def empty():
    return {k: [] for k in REMEMBERED_PAIRING_KEYS}


def _clean(lists):
    out = empty()
    for k in REMEMBERED_PAIRING_KEYS:
        seen = set()
        for e in (lists or {}).get(k) or []:
            if isinstance(e, str) and "|" in e and e not in seen:
                seen.add(e)
                out[k].append(e)
    return out


def load(folder):
    """Every remembered decision ({key: [entries]}); empty when there is no store."""
    from logic.settings import read_json
    data = read_json(store_path(folder)) if folder else None
    return _clean(data if isinstance(data, dict) else {})


def save(folder, lists):
    from logic.settings import write_json_atomic
    data = {"format": FORMAT}
    data.update(_clean(lists))
    write_json_atomic(store_path(folder), data)


def _root(root):
    return _norm_path(root).rstrip("/") if root else ""


def under(entry, root):
    """Does the decision involve a file under the folder `root`?"""
    r = _root(root)
    return bool(r) and _entry_touches(entry, set(), r)


def decisions_for(lists, root):
    """The decisions that involve files under `root` (what a scan of `root` uses)."""
    lists = _clean(lists)
    if not root:
        return lists
    return {k: [e for e in v if under(e, root)] for k, v in lists.items()}


def merge(stored, current, root):
    """stored with the decisions under `root` replaced by `current` (the decisions of the
    scanned folder as they are now). Decisions of other folders are kept."""
    stored, current = _clean(stored), _clean(current)
    out = empty()
    for k in REMEMBERED_PAIRING_KEYS:
        keep = [e for e in stored[k] if not under(e, root)] if root else []
        out[k] = keep + [e for e in current[k] if e not in keep]
    return out


def add(stored, extra):
    """stored plus the entries of `extra` (project files, old session.json)."""
    stored, extra = _clean(stored), _clean(extra)
    return _clean({k: stored[k] + extra[k] for k in REMEMBERED_PAIRING_KEYS})


def load_for(folder, root):
    return decisions_for(load(folder), root)


def store_for(folder, current, root):
    """Write the decisions of the folder `root` into the store (others are kept)."""
    if not folder:
        return
    save(folder, merge(load(folder), current, root))


def add_to_store(folder, extra):
    if folder and any((extra or {}).get(k) for k in REMEMBERED_PAIRING_KEYS):
        save(folder, add(load(folder), extra))


def from_config(config):
    return {k: list((config or {}).get(k) or []) for k in REMEMBERED_PAIRING_KEYS}


def to_config(config, lists):
    for k in REMEMBERED_PAIRING_KEYS:
        config[k] = list((lists or {}).get(k) or [])
    return config
