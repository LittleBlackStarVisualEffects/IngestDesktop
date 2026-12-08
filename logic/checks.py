"""Checks: flag items that break a spec, or steer which preset an item gets.

Every category preset (Preferences > Presets) can have any number of checks,
stored in the preset as "Checks": [check, ...]. A check:

    {"enabled": True,
     "if":    {"left": "{extension}", "op": "equals", "right": "mov"},   # when to run it
     "check": {"left": "{metadata.codec_name}", "op": "equals", "right": "prores"},
     "mode":  "error",            # error | warning | required | remove
     "message": "{label}: codec {metadata.codec_name}, expected ProRes"}

Conditions are "left  operator  right". Left and right are text with {tokens}
(the same tokens as everywhere else); a token without a value counts as empty.
An empty condition (left and right empty) is always true, so an empty If runs
the check on every item of the preset. Text compares ignore case and the
spaces around values. For "in" / "not in" the right side is a list separated by
commas; a left side with commas is a list too (each value must / must not be in
the right list). <, <=, >, >= compare numbers (not a number = not met).
No Python is evaluated.

Modes:
  error    - the item is flagged red when the Check is NOT met; it is not exported
  warning  - the item is flagged orange when the Check is NOT met
  required - the item gets this preset only when the Check IS met
             (otherwise the next preset of the category is tried)
  remove   - the item does not get this preset when the Check IS met

If the If condition is not met the check does nothing. Checks that use metadata
(codec, resolution, frame rate...) are run again when the metadata has been read.

No Qt here.
"""
import re

OPS = ["equals", "not equals", "in", "not in", "contains", "not contains",
       "starts with", "ends with", "matches", "<", "<=", ">", ">=",
       "is empty", "is not empty"]
UNARY = {"is empty", "is not empty"}
MODES = ["error", "warning", "required", "remove"]
MODE_LABELS = {"error": "Error", "warning": "Warning",
               "required": "Required for preset", "remove": "Remove from preset"}
FLAG_MODES = ("error", "warning")
PRESET_MODES = ("required", "remove")

_LEFTOVER = re.compile(r"\{[^{}]*\}")


def clause(left="", op="equals", right=""):
    return {"left": left, "op": op if op in OPS else "equals", "right": right}


def normalize(check):
    """A complete check dict (old / partial data gets the defaults)."""
    c = check if isinstance(check, dict) else {}

    def cl(v):
        v = v if isinstance(v, dict) else {}
        return clause(str(v.get("left", "") or ""), v.get("op", "equals"), str(v.get("right", "") or ""))
    mode = c.get("mode", "error")
    return {"enabled": bool(c.get("enabled", True)),
            "if": cl(c.get("if")), "check": cl(c.get("check")),
            "mode": mode if mode in MODES else "error",
            "message": str(c.get("message", "") or "")}


def checks_of(preset):
    return [normalize(c) for c in ((preset or {}).get("Checks") or []) if isinstance(c, dict)]


def is_empty_clause(cl):
    return not (cl.get("left") or "").strip() and not (cl.get("right") or "").strip() \
        and cl.get("op") not in UNARY


def _text(template, expand):
    if not template:
        return ""
    val = expand(template)
    return _LEFTOVER.sub("", str(val if val is not None else "")).strip()


def _items(text):
    return [p.strip().lower() for p in text.split(",") if p.strip()]


def _num(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def compare(left, op, right):
    """left op right, on expanded text."""
    a, b = (left or "").strip(), (right or "").strip()
    al, bl = a.lower(), b.lower()
    if op == "is empty":
        return not a
    if op == "is not empty":
        return bool(a)
    if op == "equals":
        return al == bl
    if op == "not equals":
        return al != bl
    if op in ("in", "not in"):
        lefts, rights = _items(al) or [al], set(_items(bl))
        hit = [x in rights for x in lefts]
        return all(hit) if op == "in" else not any(hit)
    if op == "contains":
        return bl in al
    if op == "not contains":
        return bl not in al
    if op == "starts with":
        return al.startswith(bl)
    if op == "ends with":
        return al.endswith(bl)
    if op == "matches":
        try:
            return re.search(b, a, re.IGNORECASE) is not None
        except re.error:
            return False
    if op in ("<", "<=", ">", ">="):
        x, y = _num(a), _num(b)
        if x is None or y is None:
            return False
        return {"<": x < y, "<=": x <= y, ">": x > y, ">=": x >= y}[op]
    return False


def evaluate(cl, expand):
    """Is the condition met? expand(template) -> text with the item's tokens."""
    if not cl or is_empty_clause(cl):
        return True
    return compare(_text(cl.get("left", ""), expand), cl.get("op", "equals"),
                   _text(cl.get("right", ""), expand))


def describe(cl):
    if not cl or is_empty_clause(cl):
        return "(always)"
    if cl.get("op") in UNARY:
        return f"{cl.get('left', '')} {cl.get('op')}"
    return f"{cl.get('left', '')} {cl.get('op')} {cl.get('right', '')}"


def message(check, expand):
    text = _text(check.get("message", ""), expand) if check.get("message") else ""
    if text:
        return text
    c = check["check"]
    shown = _text(c.get("left", ""), expand)
    return f"Check failed: {describe(c)} (is '{shown}')"


def run(checks, expand):
    """[(mode, message)] of the error / warning checks that fail for one item."""
    out = []
    for c in checks:
        c = normalize(c)
        if not c["enabled"] or c["mode"] not in FLAG_MODES:
            continue
        if evaluate(c["if"], expand) and not evaluate(c["check"], expand):
            out.append((c["mode"], message(c, expand)))
    return out


def preset_allowed(preset, expand):
    """(allowed, reason): the preset's Required / Remove checks for one item."""
    for c in checks_of(preset):
        if not c["enabled"] or c["mode"] not in PRESET_MODES or not evaluate(c["if"], expand):
            continue
        met = evaluate(c["check"], expand)
        if c["mode"] == "required" and not met:
            return False, f"required: {describe(c['check'])}"
        if c["mode"] == "remove" and met:
            return False, f"removed: {describe(c['check'])}"
    return True, ""


def has_preset_checks(presets):
    """Does any preset use Required / Remove checks (then presets are matched again
    once the metadata is known)?"""
    for plist in (presets or {}).values():
        for p in plist or []:
            if any(c["enabled"] and c["mode"] in PRESET_MODES for c in checks_of(p)):
                return True
    return False


def apply(items, expand_for):
    """Run the error / warning checks of each item's preset. Sets item.check_errors and
    item.check_warnings (lists of messages). expand_for(item) -> expand(template).
    A paired review is checked with its own preset. Returns (n_errors, n_warnings)."""
    n_err = n_warn = 0
    for it in items:
        res = run(checks_of(getattr(it, "preset_data", None)), expand_for(it))
        it.check_errors = [m for mode, m in res if mode == "error"]
        it.check_warnings = [m for mode, m in res if mode == "warning"]
        n_err += bool(it.check_errors)
        n_warn += bool(it.check_warnings)
    return n_err, n_warn
