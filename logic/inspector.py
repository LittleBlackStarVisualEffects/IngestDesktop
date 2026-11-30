"""Inspector data: every key and value of one item (tokens + metadata). No Qt here.

The same values the 'Key Value Pairs' column shows, but one row each, empty ones
included, so an artist can see what a token in a template will turn into.
"""
from logic import tokens

GROUP_TOKEN, GROUP_METADATA, GROUP_ITEM = "Token", "Metadata", "Item"

# plain item attributes worth seeing that are not tokens
ITEM_FIELDS = ("file_path", "label", "category", "preset_name", "variant_user", "version_user",
               "comment", "ayon_path", "ayon_assigned_by", "is_tagged", "review_status", "ingest_status", "group_key")


def _text(v):
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    return "" if v is None else str(v)


def item_rows(item, settings=None):
    """[(group, key, value_text), ...] - tokens first (as {name}), then {metadata.x}, then item fields."""
    rows = []
    try:
        vals = tokens.all_values(item, settings)
    except Exception as e:  # one broken token must not hide the rest
        vals = {"{error}": f"tokens failed: {e}"}
    for k in sorted(vals):
        rows.append((GROUP_TOKEN, k, _text(vals[k])))
    for k in sorted((getattr(item, "metadata", None) or {}).keys(), key=str):
        rows.append((GROUP_METADATA, "{metadata." + str(k) + "}", _text(item.metadata[k])))
    for f in ITEM_FIELDS:
        if hasattr(item, f):
            rows.append((GROUP_ITEM, f, _text(getattr(item, f))))
    return rows


def matches(row, text, hide_empty=False):
    """Search filter: `text` in key or value (case-insensitive); all words must match."""
    _group, key, value = row
    if hide_empty and not value:
        return False
    words = (text or "").lower().split()
    hay = f"{key}\n{value}".lower()
    return all(w in hay for w in words)
