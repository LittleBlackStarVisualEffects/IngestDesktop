"""Add folders and tasks to the AYON project - through ftrack when it is set up and
reachable (the ftrack sync brings them to AYON), else in AYON directly - and entity
templates: reusable sets of folders and tasks, like AYON's "Entity templates".
No Qt here.

Names
    sequence_names("sq020_sh200", "sq020_sh210", 10) -> sq020_sh200, sq020_sh210 ... sq020_sh290
    (the step and zero padding come from the trailing numbers of the two names).

Templates (config "entity_templates": a list)
    {"name": "Shot tasks", "scope": "studio" | "<AYON project name>",
     "tasks":   [{"name": "comp", "type": "Compositing"}, ...],      # on the target folder
     "folders": [{"name": "assets", "type": "Folder",                 # below the target folder
                  "tasks": [...], "folders": [...]}, ...]}
    Applying one to a folder creates the template's tasks on it and its folders below it.
    On conflict: "skip" leaves an existing folder (and everything in it) alone, "merge"
    keeps it and adds what is missing inside. Nothing is ever deleted or renamed.
"""
import re

AYON_NAME_RE = re.compile(r"^[a-zA-Z0-9_]([a-zA-Z0-9_.\-]*[a-zA-Z0-9_])?$")
ON_CONFLICT = ("skip", "merge")
SCOPE_STUDIO = "studio"


# -- names ----------------------------------------------------------------------------
def name_problem(name):
    """Why AYON would refuse the name ("" = fine)."""
    if not name:
        return "The name is empty."
    if not AYON_NAME_RE.match(name):
        return (f"'{name}': only letters, digits, _ . - (not at the start or end) "
                "are allowed in AYON names.")
    return ""


def _split_number(name):
    m = re.match(r"^(.*?)(\d+)(\D*)$", name or "")
    return (m.group(1), m.group(2), m.group(3)) if m else None


def sequence_names(first, second, count, prefix=""):
    """`count` names going on from `first` with the step first -> second, e.g.
    sh200, sh210, 10 -> sh200 ... sh290. Both names must differ only in their last number.
    prefix is put in front of every name (e.g. "sq020_")."""
    a, b = _split_number(first), _split_number(second)
    if not a or not b:
        raise ValueError("Both names need a number, e.g. sh010 and sh020.")
    if (a[0], a[2]) != (b[0], b[2]):
        raise ValueError(f"'{first}' and '{second}' must differ only in their last number.")
    step = int(b[1]) - int(a[1])
    if step <= 0:
        raise ValueError("The second name's number must be higher than the first one's.")
    count = int(count)
    if count < 1:
        raise ValueError("Count must be 1 or more.")
    width = len(a[1])
    return [f"{prefix}{a[0]}{int(a[1]) + i * step:0{width}d}{a[2]}" for i in range(count)]


# -- templates ------------------------------------------------------------------------
def _clean_tasks(tasks):
    out = []
    for t in tasks or []:
        if isinstance(t, dict) and t.get("name"):
            out.append({"name": str(t["name"]), "type": str(t.get("type") or "")})
    return out


def _clean_folders(folders):
    out = []
    for f in folders or []:
        if isinstance(f, dict) and f.get("name"):
            out.append({"name": str(f["name"]), "type": str(f.get("type") or "Folder"),
                        "tasks": _clean_tasks(f.get("tasks")), "folders": _clean_folders(f.get("folders"))})
    return out


def normalize_template(t):
    t = t if isinstance(t, dict) else {}
    return {"name": str(t.get("name") or "").strip(), "scope": str(t.get("scope") or SCOPE_STUDIO),
            "tasks": _clean_tasks(t.get("tasks")), "folders": _clean_folders(t.get("folders"))}


def templates_for(config_templates, project):
    """Templates usable in `project`: the studio ones and the project's own."""
    out = []
    for t in config_templates or []:
        t = normalize_template(t)
        if t["name"] and t["scope"] in (SCOPE_STUDIO, project):
            out.append(t)
    return out


def template_from_folder(folder, name, scope=SCOPE_STUDIO, children_only=True):
    """A template from an AYON hierarchy folder (dict with name, type, tasks, children),
    as AYON's "Create template": children_only = the folder's tasks and child folders;
    otherwise the folder itself with everything in it."""
    def node(f):
        return {"name": f.get("name", ""), "type": f.get("type") or "Folder",
                "tasks": [{"name": t.get("name", ""), "type": t.get("type", "")} for t in f.get("tasks") or []],
                "folders": [node(c) for c in f.get("children") or []]}
    n = node(folder or {})
    if children_only:
        return normalize_template({"name": name, "scope": scope, "tasks": n["tasks"], "folders": n["folders"]})
    return normalize_template({"name": name, "scope": scope, "tasks": [], "folders": [n]})


def store_template(config_templates, template, overwrite=False):
    """config list with `template` added (same name + scope replaced when overwrite).
    Raises ValueError when it exists and overwrite is off."""
    template = normalize_template(template)
    out, found = [], False
    for t in config_templates or []:
        nt = normalize_template(t)
        if nt["name"] == template["name"] and nt["scope"] == template["scope"]:
            if not overwrite:
                raise ValueError(f"A template '{template['name']}' already exists - tick Overwrite existing.")
            out.append(template)
            found = True
        else:
            out.append(t)
    if not found:
        out.append(template)
    return out


def count_template(t):
    """(folders, tasks) in a template."""
    def walk(folders):
        nf = nt = 0
        for f in folders:
            nf += 1
            nt += len(f["tasks"])
            a, b = walk(f["folders"])
            nf, nt = nf + a, nt + b
        return nf, nt
    t = normalize_template(t)
    nf, nt = walk(t["folders"])
    return nf, nt + len(t["tasks"])


# -- plan -------------------------------------------------------------------------------
def plan_template(template, target_path, existing, on_conflict="merge", folders=True, tasks=True):
    """Operations to apply `template` to the folder at target_path ("" = project root).
    existing: {folder_path: {"tasks": set(task names)}} of the project.
    Returns [("folder", parent_path, name, type) | ("task", folder_path, name, type)] in
    creation order, plus the list of skipped paths."""
    t = normalize_template(template)
    ops, skipped = [], []
    base = (target_path or "").strip("/")

    def add_tasks(folder_path, task_list, is_new):
        if not tasks:
            return
        have = set() if is_new else set((existing.get(folder_path) or {}).get("tasks") or ())
        for tk in task_list:
            if tk["name"] in have:
                continue
            ops.append(("task", folder_path, tk["name"], tk["type"]))

    def add_folders(parent_path, folder_list, parent_new):
        for f in folder_list:
            path = f"{parent_path}/{f['name']}".strip("/")
            exists = (not parent_new) and path in existing
            if exists and on_conflict == "skip":
                skipped.append(path)
                continue
            if not exists:
                if not folders:
                    continue
                ops.append(("folder", parent_path, f["name"], f["type"]))
            add_tasks(path, f["tasks"], not exists)
            add_folders(path, f["folders"], not exists)

    add_tasks(base, t["tasks"], False)
    add_folders(base, t["folders"], False)
    return ops, skipped


def existing_from_hierarchy(root_folders):
    """{path: {"tasks": set(names)}} from AyonClient.get_project_hierarchy()."""
    out = {}

    def walk(f):
        path = (f.get("path") or "").strip("/")
        out[path] = {"tasks": {t.get("name") for t in f.get("tasks") or []}, "id": f.get("id")}
        for c in f.get("children") or []:
            walk(c)
    for f in root_folders or []:
        walk(f)
    return out


# -- back ends ----------------------------------------------------------------------------
class AyonBackend:
    """Creates in AYON directly (ayon_api)."""
    name = "AYON"

    def __init__(self, project, api=None, existing=None):
        if api is None:
            import ayon_api as api
        self.api, self.project = api, project
        self._ids = {p: v.get("id") for p, v in (existing or {}).items() if v.get("id")}

    def _folder_id(self, path):
        path = (path or "").strip("/")
        if not path:
            return None
        if path not in self._ids:
            f = self.api.get_folder_by_path(self.project, "/" + path, fields=["id"])
            if not f:
                raise RuntimeError(f"AYON has no folder '{path}'.")
            self._ids[path] = f["id"]
        return self._ids[path]

    def create_folder(self, parent_path, name, folder_type):
        fid = self.api.create_folder(self.project, name, folder_type=folder_type or None,
                                     parent_id=self._folder_id(parent_path))
        path = f"{(parent_path or '').strip('/')}/{name}".strip("/")
        self._ids[path] = fid
        return path

    def create_task(self, folder_path, name, task_type):
        if not (folder_path or "").strip("/"):
            raise RuntimeError("A task needs a folder.")
        self.api.create_task(self.project, name, task_type, self._folder_id(folder_path))

    def commit(self):
        pass


class FtrackBackend:
    """Creates in ftrack; the AYON ftrack sync then brings the entities to AYON."""
    name = "ftrack"

    def __init__(self, session, project):
        self.session = session
        self.project = self._find_project(project)
        if self.project is None:
            raise RuntimeError(f"ftrack has no project '{project}'.")
        self._entities = {"": self.project}

    def _find_project(self, name):
        q = self.session.query
        return (q(f'Project where name is "{name}"').first()
                or q(f'Project where full_name is "{name}"').first())

    def _entity(self, path):
        path = (path or "").strip("/")
        if path in self._entities:
            return self._entities[path]
        parent_path, _, name = path.rpartition("/")
        parent = self._entity(parent_path)
        ent = self.session.query(
            f'TypedContext where name is "{name}" and parent.id is "{parent["id"]}"').first()
        if ent is None:
            raise RuntimeError(f"ftrack has no folder '{path}'.")
        self._entities[path] = ent
        return ent

    def _entity_type(self, folder_type):
        types = self.session.types
        wanted = (folder_type or "Folder")
        for cand in (wanted, wanted.replace(" ", ""), "AssetBuild" if wanted.lower() == "asset" else None):
            if cand and cand in types:
                return cand
        raise RuntimeError(f"ftrack has no object type for the folder type '{wanted}'.")

    def create_folder(self, parent_path, name, folder_type):
        parent = self._entity(parent_path)
        ent = self.session.create(self._entity_type(folder_type), {"name": name, "parent": parent})
        path = f"{(parent_path or '').strip('/')}/{name}".strip("/")
        self._entities[path] = ent
        return path

    def create_task(self, folder_path, name, task_type):
        parent = self._entity(folder_path)
        ttype = self.session.query(f'Type where name is "{task_type}"').first()
        if ttype is None:
            raise RuntimeError(f"ftrack has no task type '{task_type}'.")
        self.session.create("Task", {"name": name, "parent": parent, "type": ttype})

    def commit(self):
        self.session.commit()


def ftrack_session(creds):
    """(session, reason): an ftrack_api session from resolved credentials, or None with
    why ftrack can't be used (not set up, ftrack_api missing, not reachable)."""
    url, user, key = creds.get("ftrack_url"), creds.get("ftrack_user"), creds.get("ftrack_key")
    if not (url and user and key):
        return None, "ftrack is not set up (Preferences > Secrets)"
    try:
        import ftrack_api
    except ImportError:
        return None, "the ftrack_api module is not installed (run uv sync)"
    try:
        return ftrack_api.Session(server_url=url, api_key=key, api_user=user, auto_connect_event_hub=False), ""
    except Exception as e:  # noqa: BLE001
        return None, f"ftrack is not reachable: {e}"


def run_ops(backend, ops, progress=None):
    """Create what `ops` lists, in order. Returns (created paths, errors). A failed folder
    skips everything inside it."""
    created, errors, failed = [], [], set()
    for i, (kind, where, name, typ) in enumerate(ops):
        path = f"{(where or '').strip('/')}/{name}".strip("/")
        if any(where == f or (where or "").startswith(f + "/") for f in failed):
            errors.append(f"{path}: skipped - its parent could not be created")
            if kind == "folder":
                failed.add(path)
            continue
        if progress:
            progress(i, len(ops), path)
        try:
            if kind == "folder":
                created.append(backend.create_folder(where, name, typ))
            else:
                backend.create_task(where, name, typ)
                created.append(f"{path} (task)")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{path}: {e}")
            if kind == "folder":
                failed.add(path)
    try:
        backend.commit()
    except Exception as e:  # noqa: BLE001
        errors.append(f"Saving to {backend.name} failed: {e}")
        created = []
    return created, errors
