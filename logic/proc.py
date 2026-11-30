"""Running external tools (ffmpeg, ffprobe, oiiotool) safely on Windows.

* tool paths may be a bare name on PATH ("ffprobe.exe") or a full path
* no console window flashes up
* output is decoded as UTF-8 (never the Windows ANSI code page)
* stdin is closed, so a tool can never wait for an answer (e.g. "overwrite? [y/N]")
* a timeout per call kills the process instead of hanging a worker forever
"""
import os
import shutil
import subprocess

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def resolve_tool(path):
    """Full path of a tool, or None if it cannot be found."""
    if not path:
        return None
    path = os.path.expandvars(path.strip().strip('"'))
    if os.path.isfile(path):
        return path
    found = shutil.which(path)
    return found


def run_tool(args, timeout=None, text=True):
    """subprocess.run with the safe defaults above. Raises like subprocess.run(check=True)."""
    if timeout is not None and timeout <= 0:
        timeout = None
    kwargs = dict(capture_output=True, check=True, timeout=timeout,
                  stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
    if text:
        kwargs.update(text=True, encoding="utf-8", errors="replace")
    return subprocess.run(args, **kwargs)


# Characters that only mean something to a shell (pipes, redirection, chaining,
# %VAR% / !VAR! expansion). A command template using them still runs through the
# shell, as before; every other command runs the tool directly.
_SHELL_CHARS = set("|&<>^%!")


def needs_shell(cmd):
    """True when `cmd` uses shell syntax outside double quotes (see _SHELL_CHARS)."""
    in_quotes = False
    for ch in cmd:
        if ch == '"':
            in_quotes = not in_quotes
        elif not in_quotes and ch in _SHELL_CHARS:
            return True
    return False


def command_args(cmd):
    """How to start a conversion command line: (args, shell).

    Windows: the command line goes straight to CreateProcess (no cmd.exe), so a file
    name with %, &, ^ or ! inside quotes is passed through untouched.
    Elsewhere: split like a POSIX shell would."""
    if needs_shell(cmd):
        return cmd, True
    if os.name == "nt":
        return cmd, False
    import shlex
    return shlex.split(cmd), False


def popen_command(cmd, **kwargs):
    """subprocess.Popen for a conversion command template that was already expanded."""
    args, shell = command_args(cmd)
    kwargs.setdefault("stdin", subprocess.DEVNULL)
    kwargs.setdefault("creationflags", CREATE_NO_WINDOW)
    return subprocess.Popen(args, shell=shell, **kwargs)
