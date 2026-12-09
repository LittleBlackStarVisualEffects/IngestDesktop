"""Publish AYON Deadline: the publish CSV split by group, one Traypublisher job per group,
all jobs in one Deadline batch. No Qt.

Used by gui/window/publish.py (Publish Ayon Deadline). Each group (group_key, see
logic/grouping_engine.py) is one AYON version with its representations, so it is
published by one `ayon_console addon traypublisher ingestcsv` job. The jobs are
CommandLine jobs (logic/deadline.py) with the same BatchName, so the Deadline
Monitor shows them together.
"""
import os
import re
import subprocess
from collections import OrderedDict

from logic import deadline as dl
from logic.traypublisher import build_command


def group_of(item, index):
    """The publish group of an item: its group_key (a paired review goes with its main
    file); an item without a group is a group of its own."""
    main = getattr(item, "pair_main", None)
    key = getattr(main if main is not None else item, "group_key", "") or ""
    return key or f"item_{index:04d}"


def split_by_group(items):
    """OrderedDict group key -> items, in the order the groups first appear."""
    groups = OrderedDict()
    index = {id(it): i for i, it in enumerate(items)}
    for it in items:
        main = getattr(it, "pair_main", None)
        i = index.get(id(main), index[id(it)]) if main is not None else index[id(it)]
        groups.setdefault(group_of(it, i), []).append(it)
    return groups


def safe_name(text, limit=60):
    """A file-name-safe short form of a group key."""
    out = re.sub(r"[^A-Za-z0-9._-]+", "_", text or "").strip("._")
    return (out or "group")[:limit]


def part_paths(folder, base, keys):
    """One CSV path per group: <folder>/<base>_g001_<key>.csv ..."""
    return [os.path.normpath(os.path.join(folder, f"{base}_g{i:03d}_{safe_name(k)}.csv"))
            for i, k in enumerate(keys, 1)]


def job_env_lines(install, pass_credentials=False, credentials=None):
    """EnvironmentKeyValueN lines for the job.

    Always: AYON_HEADLESS_MODE=1 - without it ayon_console on a farm machine that has
    no stored AYON login opens a login window nobody sees, and the job never ends;
    headless it fails with a message instead. AYON_SERVER_URL too (not secret).
    With pass_credentials also AYON_API_KEY and the Ftrack ones: Deadline shows job
    environment variables to anyone who can open the job's properties."""
    if credentials is None:
        try:
            from logic import credentials as cred
            credentials = cred.resolve(install or {})
        except Exception:
            credentials = {}
    credentials = credentials or {}
    values = [("AYON_HEADLESS_MODE", "1")]
    url = credentials.get("ayon_url") or (install or {}).get("ayon_server_url", "")
    if url:
        values.append(("AYON_SERVER_URL", url.rstrip("/")))
    if pass_credentials:  # as jrsndl/SubmissionHelper does for its working farm publish
        values.append(("AYON_USERNAME", credentials.get("ayon_user", "")))
        values.append(("AYON_API_KEY", credentials.get("ayon_key", "")))
        values += [("FTRACK_SERVER", credentials.get("ftrack_url", "")),
                   ("FTRACK_API_USER", credentials.get("ftrack_user", "")),
                   ("FTRACK_API_KEY", credentials.get("ftrack_key", ""))]
    lines = []
    for var, val in values:
        if val:
            lines.append(f"EnvironmentKeyValue{len(lines)}={var}={val}")
    return lines


def _override(lines, key, value):
    if not value:
        return lines
    out = [ln for ln in lines if not ln.startswith(key + "=")]
    out.append(f"{key}={value}")
    return out


def publish_job(csv_path, project, config, install, job_name, batch_name, env_lines=(), output_dir=None):
    """(job_lines, plugin_lines, command) of one Traypublisher job for one CSV."""
    i = dict(install or {})
    console = (i.get("deadline_publish_console") or "").strip()
    if console:
        i["traypublisher_path"] = console   # ayon_console as the farm machines see it
    cmd = build_command(csv_path, project, config, i)
    # the Windows worker gets a Windows path (spaces kept: Deadline quotes the executable)
    executable = cmd[0].replace("/", "\\") if re.match(r"^(?:[A-Za-z]:|//|\\\\)", cmd[0]) else cmd[0]
    arguments = subprocess.list2cmdline(cmd[1:])
    job_lines = dl.job_info(job_name, install)
    job_lines = [ln if not ln.startswith("Comment=") else "Comment=AYON publish via IngestDesktop"
                 for ln in job_lines]
    job_lines = _override(job_lines, "Pool", (i.get("deadline_publish_pool") or "").strip())
    job_lines = _override(job_lines, "Group", (i.get("deadline_publish_group") or "").strip())
    job_lines.append(f"BatchName={batch_name}")
    if output_dir:  # Deadline Monitor: Explore Job Output (Ctrl+O)
        job_lines.append(f"OutputDirectory0={output_dir}")
    try:
        timeout = int(i.get("deadline_publish_timeout", 60) or 0)
    except (TypeError, ValueError):
        timeout = 60
    if timeout > 0:  # a stuck publish fails instead of rendering forever
        job_lines += [f"TaskTimeoutMinutes={timeout}", "OnTaskTimeout=Error"]
    job_lines += list(env_lines)
    return job_lines, dl.plugin_info(executable, arguments), subprocess.list2cmdline(cmd)


def farm_result(job_ids, failed, completed):
    """("running" | "done", n_completed, n_failed) for the publish jobs; failed /
    completed are the sets Deadline returned (None = could not ask)."""
    ids = [j for j in job_ids if j]
    if failed is None and completed is None:
        return "running", 0, 0
    failed, completed = failed or set(), completed or set()
    n_done = sum(1 for j in ids if j in completed)
    n_fail = sum(1 for j in ids if j in failed)
    return ("done" if ids and n_done + n_fail >= len(ids) else "running"), n_done, n_fail


# -- the Ingest Check as a farm job (farm/ingest_check_job.py) ---------------------------
# logic modules the farm job needs (copied next to the job: farm machines may not see
# the app folder). All plain Python; report_pdf needs PySide6 only to write the PDF.
FARM_CHECK_MODULES = ("settings.py", "schema.py", "studio_defaults.py", "ingest_check.py",
                      "ingest_finish.py", "product_names.py", "report_layout.py", "report_pdf.py")
FARM_CHECK_SCRIPT = "ingest_check_job.py"


def copy_farm_check(app_dir, dest):
    """Copy the farm check script and the logic modules it uses to dest; returns the
    script path there."""
    import shutil
    os.makedirs(os.path.join(dest, "logic"), exist_ok=True)
    for name in FARM_CHECK_MODULES:
        shutil.copy2(os.path.join(app_dir, "logic", name), os.path.join(dest, "logic", name))
    script = os.path.join(dest, FARM_CHECK_SCRIPT)
    shutil.copy2(os.path.join(app_dir, "farm", FARM_CHECK_SCRIPT), script)
    return script


def check_job(script, job_json, install, job_name, batch_name, env_lines=(), output_dir=None):
    """(job_lines, plugin_lines, command) of the Ingest Check job: ayon_console runs the
    script (AYON's Python has ayon_api and Qt). It waits for the publish jobs
    (JobDependencies, added when they are submitted) and runs even when some failed,
    so their rows are reported as failed."""
    i = dict(install or {})
    console = (i.get("deadline_publish_console") or "").strip() or i.get("traypublisher_path") or "ayon_console.exe"
    from utils import expand_env_vars
    console = expand_env_vars(console)
    executable = console.replace("/", "\\") if re.match(r"^(?:[A-Za-z]:|//|\\\\)", console) else console
    arguments = subprocess.list2cmdline([script, job_json])
    job_lines = dl.job_info(job_name, install)
    job_lines = [ln if not ln.startswith("Comment=") else "Comment=AYON Ingest Check via IngestDesktop"
                 for ln in job_lines]
    job_lines = _override(job_lines, "Pool", (i.get("deadline_publish_pool") or "").strip())
    job_lines = _override(job_lines, "Group", (i.get("deadline_publish_group") or "").strip())
    job_lines += [f"BatchName={batch_name}", "ResumeOnCompleteDependencies=true",
                  "ResumeOnFailedDependencies=true", "ResumeOnDeletedDependencies=true",
                  "TaskTimeoutMinutes=30", "OnTaskTimeout=Error"]
    if output_dir:  # where the checked CSV and the PDF report are written
        job_lines.append(f"OutputDirectory0={output_dir}")
    job_lines += list(env_lines)
    return job_lines, dl.plugin_info(executable, arguments), subprocess.list2cmdline([console, script, job_json])
