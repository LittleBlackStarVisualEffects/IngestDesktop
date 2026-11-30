"""What happened in the last conversion of an item - shown by the Conversion Queue.

The conversion workers (logic/scanner.py) and the Deadline submission
(gui/window/conversions.py) call record(); the queue shows summary() in its
Details column and as_text() in the log popup. No Qt here.

Stored on the item as item.review_log / item.thumbnail_log (a dict).
"""
import datetime

KINDS = ("review", "thumbnail", "deadline")

# (text found in the tool's output, plain-language hint) - first match wins
HINTS = (
    ("is not recognized as an internal or external command",
     "The tool was not found. Check its path in Preferences (Conversions / Install)."),
    ("No such file or directory", "A file or folder in the command does not exist (input, output folder or tool)."),
    ("The system cannot find the path specified", "A folder in the command does not exist."),
    ("The system cannot find the file specified", "The tool or the input file was not found."),
    ("Permission denied", "No permission to read the input or write the output (file open elsewhere, read-only folder)."),
    ("Access is denied", "No permission to read the input or write the output (file open elsewhere, read-only folder)."),
    ("Invalid data found when processing input", "ffmpeg cannot read the input file (damaged, or a format it does not know)."),
    ("Unknown encoder", "The encoder in the command is not available in this ffmpeg build."),
    ("Unrecognized option", "The command has an option this tool does not know (check the preset's command)."),
    ("Option not found", "The command has an option this tool does not know (check the preset's command)."),
    ("height not divisible by 2", "The encoder needs an even width/height - add a scale filter that rounds the size."),
    ("width not divisible by 2", "The encoder needs an even width/height - add a scale filter that rounds the size."),
    ("Timeout:", "The conversion took longer than the timeout (Preferences > Conversions > Timeout)."),
    ("OCIO", "A colour-management (OCIO) problem - check the OCIO config and the colorspace names."),
    ("No space left on device", "The disk is full."),
)


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def record(item, kind, ok, reason="", command="", returncode=None, output="", target=""):
    """Store the result of one conversion on the item and return the entry."""
    entry = {
        "kind": kind, "ok": bool(ok), "reason": reason or "", "command": command or "",
        "returncode": returncode, "output": (output or "").strip(), "target": target or "",
        "time": _now(),
    }
    try:
        setattr(item, f"{kind}_log", entry)
    except Exception:
        pass
    return entry


def entry_for(item, kind=None):
    """The item's log entry: the given kind, else the most relevant (review, deadline, thumbnail)."""
    kinds = [kind] if kind else ["review", "deadline", "thumbnail"]
    for k in kinds:
        e = getattr(item, f"{k}_log", None)
        if isinstance(e, dict):
            return e
    return None


def hint(entry):
    """A plain-language guess at the cause, from the tool's output ('' when unknown)."""
    text = f"{(entry or {}).get('reason', '')}\n{(entry or {}).get('output', '')}"
    low = text.lower()
    for needle, explanation in HINTS:
        if needle.lower() in low:
            return explanation
    return ""


def _last_line(text):
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def summary(entry):
    """One line for the queue's Details column."""
    if not entry:
        return ""
    if entry.get("ok"):
        if entry.get("reason"):
            return entry["reason"]
        return f"OK - {entry['target']}" if entry.get("target") else "OK"
    if entry.get("reason"):
        return entry["reason"]
    h = hint(entry)
    if h:
        return h
    rc = entry.get("returncode")
    last = _last_line(entry.get("output"))
    head = f"Exit code {rc}" if rc not in (None, 0) else "Failed"
    return f"{head}: {last}" if last else head


def as_text(item, entry=None):
    """The full log of the item's last conversion, for the popup and the clipboard."""
    entry = entry or entry_for(item)
    label = getattr(item, "label", "") or ""
    if not entry:
        return f"{label}\n\nNo conversion log yet for this item (it has not been converted in this session)."
    lines = [
        f"Item:      {label}",
        f"File:      {getattr(item, 'file_path', '') or ''}",
        f"Kind:      {entry.get('kind', '')}",
        f"Result:    {'OK' if entry.get('ok') else 'FAILED'}",
        f"When:      {entry.get('time', '')}",
    ]
    if entry.get("target"):
        lines.append(f"Output to: {entry['target']}")
    if entry.get("returncode") is not None:
        lines.append(f"Exit code: {entry['returncode']}")
    if not entry.get("ok"):
        lines.append("")
        lines.append(f"What went wrong: {summary(entry)}")
        h = hint(entry)
        if h and h != summary(entry):
            lines.append(f"Likely cause:    {h}")
    if entry.get("command"):
        lines += ["", "Command:", entry["command"]]
    if entry.get("output"):
        lines += ["", "Tool output (last lines):", entry["output"]]
    return "\n".join(lines)
