"""Publishing the CSV with AYON Traypublisher (ayon_console addon traypublisher ingestcsv). No Qt."""
import os


def build_command(csv_path, project, config, install):
    """The ayon_console command line (list) for one CSV ingest."""
    from utils import expand_env_vars
    c, i = config or {}, install or {}
    cmd = [
        expand_env_vars(i.get("traypublisher_path", "ayon_console.exe")),
        "addon", "traypublisher", "ingestcsv",
        "--filepath", csv_path,
        "--project", project,
        "--folder-path", c.get("ayon_csv_ingest_folder", "/edit/csvingest"),
        "--task", c.get("ayon_csv_ingest_task", "csvingest"),
        "--preset", c.get("ayon_csv_preset", "Default"),
    ]
    if c.get("ayon_ignore_validators", True):
        cmd.append("--ignore-validators")
    return cmd


def build_env(install, base=None):
    """Environment for Traypublisher: the current one plus the Ftrack credentials."""
    env = dict(os.environ if base is None else base)
    i = install or {}
    for key, var in (("ftrack_server", "FTRACK_SERVER"), ("ftrack_api_user", "FTRACK_API_USER"),
                     ("ftrack_api_key", "FTRACK_API_KEY")):
        if i.get(key):
            env[var] = i[key]
    return env
