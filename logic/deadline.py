"""Review conversions on the Deadline farm: deadlinecommand, job files, paths. No Qt.

Used by gui/window/conversions.py (Process Reviews on Deadline).
"""
import os
import re
import shlex
import shutil

# A path: drive letter (C:/...), UNC (//server/...), or one that starts with / and has another /
_PATH_RE = re.compile(r'(?:[A-Za-z]:/|//)[^"\s]*|(?<![\w=:])/[^"\s/]+/[^"\s]*')


def find_deadlinecommand(env=None):
    """deadlinecommand from DEADLINE_PATH or the PATH; None when it isn't there."""
    env = os.environ if env is None else env
    folder = env.get("DEADLINE_PATH", "")
    if folder:
        exe = os.path.join(folder, "deadlinecommand.exe" if os.name == "nt" else "deadlinecommand")
        if os.path.exists(exe):
            return exe
    return shutil.which("deadlinecommand")


def windows_paths(cmd):
    """Forward slashes -> backslashes in the paths of a command line only.

    The old submission turned every / into \\, which also broke values such as
    -r 24000/1001 or ffmpeg filter expressions."""
    return _PATH_RE.sub(lambda m: m.group(0).replace("/", "\\"), cmd or "")


def split_command(cmd):
    """(executable, arguments) of a command line; the executable without quotes."""
    cmd = (cmd or "").strip()
    if not cmd:
        return "", ""
    try:
        tokens = shlex.split(cmd, posix=False)
    except ValueError:
        tokens = cmd.split()
    first = tokens[0] if tokens else ""
    executable = first[1:-1] if len(first) > 1 and first[0] == first[-1] and first[0] in "\"'" else first
    return executable, cmd[len(first):].strip()


def job_info(job_name, install):
    i = install or {}
    return [
        "Plugin=CommandLine",
        f"Name={job_name}",
        "Comment=Submitted via IngestDesktop",
        f"Department={i.get('deadline_department', 'io')}",
        f"Pool={i.get('deadline_pool', 'all')}",
        f"SecondaryPool={i.get('deadline_secondary_pool', 'all')}",
        f"Group={i.get('deadline_group', '2d_studio')}",
        f"Priority={int(i.get('deadline_priority', 50) or 0)}",
        f"MachineLimit={int(i.get('deadline_machine_limit', 1) or 0)}",
        f"ConcurrentTasks={int(i.get('deadline_concurrent_tasks', 1) or 1)}",
        "Frames=0",
        "ChunkSize=1",
    ]


def plugin_info(executable, arguments):
    return [
        "Shell=default",
        "ShellExecute=False",
        f"Executable={executable}",
        f"Arguments={arguments}",
        "StartupDirectory=",
    ]
