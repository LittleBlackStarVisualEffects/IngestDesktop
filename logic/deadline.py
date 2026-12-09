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


# -- submission and job state (pure Python; adapted from jrsndl/tinylib ingest.py) ----------
import getpass
import queue
import re
import subprocess
import threading
import time

_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def parse_job_ids(text):
    """Job IDs Deadline printed ("JobID=5b74...")."""
    out = []
    for m in re.finditer(r"JobID=([^\s]+)", text or ""):
        if m.group(1) not in out:
            out.append(m.group(1))
    return out


def run_deadline(command, timeout=60, expected=1, popen=subprocess.Popen):
    """Run deadlinecommand and read its output as it comes. Returns (ok, job_ids, output) as
    soon as Deadline printed Result=Success and `expected` job IDs - Deadline can take a
    while to exit after it accepted a job, so the process is not waited for then."""
    started = time.monotonic()
    proc = popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                 errors="replace", creationflags=_NO_WINDOW)
    lines = queue.Queue()

    def read():
        try:
            for line in proc.stdout:
                lines.put(line)
        finally:
            try:
                proc.stdout.close()
            except Exception:
                pass
            lines.put(None)
            try:
                proc.wait()
            except Exception:
                pass

    threading.Thread(target=read, daemon=True).start()
    output, ids, success = [], [], False
    while True:
        elapsed = time.monotonic() - started
        try:
            line = lines.get(timeout=0.25)
        except queue.Empty:
            line = ""
        if line is None:
            try:
                code = proc.wait(timeout=max(1, timeout - elapsed))
            except Exception:
                code = 1
            ok = not code and len(ids) >= expected
            return ok, ids, "".join(output)
        if line:
            output.append(line)
            for jid in parse_job_ids(line):
                if jid not in ids:
                    ids.append(jid)
            success = success or bool(re.search(r"Result=Success\b", line, re.IGNORECASE))
            if success and len(ids) >= expected:
                return True, ids, "".join(output)
        if elapsed >= timeout:
            try:
                if proc.poll() is None:
                    proc.kill()
            except Exception:
                pass
            output.append(f"\n[IngestDesktop] Deadline did not confirm within {timeout:g} s - "
                          "the job may exist anyway; check the Deadline Monitor.")
            return False, ids, "".join(output)


def submit_job(deadline_bin, job_lines, plugin_lines, timeout=60, popen=subprocess.Popen):
    """Submit one job (lists of key=value lines). Returns (ok, job_id, output)."""
    import tempfile
    files = []
    try:
        for lines, suffix in ((job_lines, "_job.txt"), (plugin_lines, "_plugin.txt")):
            for v in lines:
                if "\n" in v or "\r" in v:
                    return False, "", "A line break in a Deadline job value - not submitted."
            f = tempfile.NamedTemporaryFile(mode="w", suffix=suffix, delete=False, encoding="utf-8")
            f.write("\n".join(lines))
            f.close()
            files.append(f.name)
        ok, ids, output = run_deadline([deadline_bin] + files, timeout=timeout, popen=popen)
        return ok, (ids[0] if ids else ""), output
    finally:
        for f in files:
            try:
                os.remove(f)
            except OSError:
                pass


def job_ids_with_status(deadline_bin, status, user=None, timeout=60, run=subprocess.run):
    """IDs of this user's jobs with a status (Completed, Failed, Active...) - one call for
    all jobs. Returns None when Deadline can't be asked."""
    user = user or getpass.getuser()
    try:
        res = run([deadline_bin, "-GetJobIdsFilterAnd", f"Status={status}", f"UserName={user}"],
                  capture_output=True, text=True, errors="replace", timeout=timeout,
                  creationflags=_NO_WINDOW)
    except Exception:
        return None
    if getattr(res, "returncode", 1) != 0:
        return None
    return {t.strip() for t in (res.stdout or "").split() if re.fullmatch(r"[0-9a-fA-F]{16,40}", t.strip())}


def farm_state(target, last_size=None):
    """(state, size) of a farm review file: "done" when it exists with the same size as at
    the previous check (finished writing), "growing" while its size changes, "missing"."""
    try:
        size = os.path.getsize(target) if target and os.path.isfile(target) else None
    except OSError:
        size = None
    if not size:
        return "missing", None
    if last_size is not None and size == last_size:
        return "done", size
    return "growing", size
