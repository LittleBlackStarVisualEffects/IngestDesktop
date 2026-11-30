"""The 'Repl' step of Auto-Assign: build the result from a regex match.

Safe by default - a Repl is text, never code:

  \\1  \\2 ...       a group of the match (\\0 = the whole match)
  \\g<name>         a named group (or \\g<2>)
  {1}  {name}  {0}  the same, in braces
  {1|filter|filter:arg}   a group passed through filters, left to right

Filters:
  upper  lower  title  capitalize  strip
  int              drop leading zeros ("007" -> "7")
  pad:N            zero-pad to N digits ("7" -> "007" with pad:3)
  add:N            add a number ("001" -> "1001" with add:1000; keeps the padding width)
  replace:a:b      replace text a with b (b may be empty)
  slice:a:b        characters a..b, Python-style (slice:0:3, slice:-2:)
  default:x        x when the group is empty or missing

Examples:  {1|upper}_FX      {2|add:1000}      {1}/{2}      sq{1|pad:3}

A Repl that starts with "lambda" is Python. It only runs when this installation
allows it (install.json: "allow_python_repl": true), because presets can come
from a shared folder and Python in them would run on every artist's machine.
Otherwise it is ignored and a warning is logged.
"""
import logging
import os
import re

log = logging.getLogger(__name__)

# Set from install.json at start-up (gui/main_window.py, gui/window/settings.py).
# Deliberately NOT read from preferences or presets: a preset from a shared folder
# must not be able to switch Python on.
ALLOW_PYTHON = False

_BRACE_RE = re.compile(r"\{(\w+)((?:\|[^{}|]*)*)\}")
_G_RE = re.compile(r"\\g<([^>]+)>")
_NUM_RE = re.compile(r"\\(\d)")


def python_allowed():
    return bool(ALLOW_PYTHON)


def set_allow_python(install_settings):
    """Read the switch from install.json's dict (per machine, never from presets)."""
    global ALLOW_PYTHON
    ALLOW_PYTHON = bool((install_settings or {}).get("allow_python_repl", False))


def _group(match, key):
    """Value of group `key` (number or name), None when there is no such group."""
    try:
        return match.group(int(key)) if key.isdigit() else match.group(key)
    except IndexError:
        return None


def _apply_filter(value, spec):
    name, _, rest = spec.partition(":")
    name = name.strip().lower()
    args = rest.split(":") if rest else []
    if name == "default":
        return value if value else (rest or "")
    value = value or ""
    if name == "upper":
        return value.upper()
    if name == "lower":
        return value.lower()
    if name == "title":
        return value.title()
    if name == "capitalize":
        return value[:1].upper() + value[1:]
    if name == "strip":
        return value.strip(rest) if rest else value.strip()
    if name == "int":
        return str(int(value)) if value.strip().lstrip("-").isdigit() else value
    if name == "pad":
        width = int(args[0]) if args and args[0].isdigit() else 0
        return value.zfill(width) if value.lstrip("-").isdigit() else value
    if name == "add":
        if not value.strip().lstrip("-").isdigit():
            return value
        try:
            num = int(value) + int(args[0] if args else 0)
        except ValueError:
            return value
        width = len(value) if value.startswith("0") and len(value) > 1 else 0
        return str(num).zfill(width)
    if name == "replace":
        if not args:
            return value
        old = args[0]
        new = args[1] if len(args) > 1 else ""
        return value.replace(old, new) if old else value
    if name == "slice":
        try:
            a = int(args[0]) if args and args[0] != "" else None
            b = int(args[1]) if len(args) > 1 and args[1] != "" else None
        except ValueError:
            return value
        return value[a:b]
    log.warning("Unknown Repl filter '%s' (ignored)", name)
    return value


def _brace(match, m):
    key, filters = m.group(1), m.group(2)
    val = _group(match, key)
    if val is None and not filters:
        return m.group(0)   # not a group: leave the text as typed
    val = "" if val is None else str(val)
    for spec in filters.split("|")[1:]:
        val = _apply_filter(val, spec)
    return val


def expand(match, repl):
    """Expand a safe Repl (no Python) against a regex match."""
    def g(m):
        val = _group(match, m.group(1))
        return m.group(0) if val is None else str(val)

    def num(m):
        idx = int(m.group(1))
        if idx > len(match.groups()):
            return m.group(0)
        val = match.group(idx)
        return "" if val is None else str(val)

    out = _G_RE.sub(g, repl)
    out = _NUM_RE.sub(num, out)
    out = _BRACE_RE.sub(lambda m: _brace(match, m), out)
    return out


def apply_repl(match, repl_str, default_val="", config=None):
    """The Repl step: '' -> default_val, 'lambda ...' -> Python (only when allowed), else expand().

    `config` is accepted for symmetry with the callers and not used for the Python switch."""
    if not repl_str or not repl_str.strip():
        return default_val
    repl = repl_str.strip()
    if repl.startswith("lambda"):
        if not python_allowed():
            log.warning("Repl '%s' is Python, which this installation does not allow "
                        "(install.json: allow_python_repl). Use filters instead, e.g. {1|upper}.", repl)
            return default_val
        try:
            env = {"__builtins__": {}, "re": re, "os": os, "str": str, "int": int, "float": float,
                   "len": len, "abs": abs, "min": min, "max": max}
            fn = eval(repl, env)  # noqa: S307 - opt-in only, see the module docstring
            return str(fn(match))
        except Exception as e:
            log.error("Error evaluating lambda repl '%s': %s", repl, e)
            return default_val
    try:
        return expand(match, repl)
    except Exception as e:
        log.error("Error expanding repl '%s': %s", repl, e)
        return default_val
