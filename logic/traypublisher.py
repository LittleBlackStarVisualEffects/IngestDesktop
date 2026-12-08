"""Publishing the CSV with AYON Traypublisher (ayon_console addon traypublisher ingestcsv). No Qt."""
import os
from logic.settings import value


def build_command(csv_path, project, config, install):
    """The ayon_console command line (list) for one CSV ingest."""
    from utils import expand_env_vars
    c, i = config or {}, install or {}
    cmd = [
        expand_env_vars(i.get("traypublisher_path", "ayon_console.exe")),
        "addon", "traypublisher", "ingestcsv",
        "--filepath", csv_path,
        "--project", project,
        "--folder-path", value(c, "ayon_csv_ingest_folder"),
        "--task", value(c, "ayon_csv_ingest_task"),
        "--preset", value(c, "ayon_csv_preset"),
    ]
    if value(c, "ayon_ignore_validators"):
        cmd.append("--ignore-validators")
    return cmd


def build_env(install, base=None, credentials=None):
    """Environment for Traypublisher: the current one plus the Ftrack credentials -
    from the environment, the Windows Credential Manager or secrets.json
    (logic/credentials.py). credentials: a resolve() result (tests)."""
    env = dict(os.environ if base is None else base)
    i = install or {}
    if credentials is None:
        try:
            from logic import credentials as cred
            credentials = cred.resolve(i)
        except Exception:
            credentials = None
    if credentials and credentials.get("ftrack_url") and credentials.get("ftrack_key"):
        values = {"FTRACK_SERVER": credentials["ftrack_url"], "FTRACK_API_USER": credentials["ftrack_user"],
                  "FTRACK_API_KEY": credentials["ftrack_key"]}
    else:
        values = {var: i.get(key) for key, var in (("ftrack_server", "FTRACK_SERVER"),
                                                     ("ftrack_api_user", "FTRACK_API_USER"),
                                                     ("ftrack_api_key", "FTRACK_API_KEY"))}
    for var, value in values.items():
        if value:
            env[var] = value
    return env
