"""Ingest Check: after a publish, verify in AYON that every CSV row really arrived.

Pure Python, no Qt: runs on a worker thread (gui/window/publish.py) and can be
tested with a fake `api` object.

The old check made 4-6 AYON requests per CSV row on the GUI thread (200 rows ->
about 1,000 requests while the window froze). This one asks AYON in bulk:
one request each for the folders, their products, the versions, the
representations and the tasks, whatever the number of rows. Status updates are
sent once per version / product / task, not once per row.

Per row the result is "OK" or "Failed: <reason>", with the same wording as before.
"""
import csv
import re

OK = "OK"


# ----------------------------------------------------------------------------- CSV
def read_csv(path, delimiter=",", quotechar='"'):
    """(headers, rows) of the exported CSV; rows are padded to the header length."""
    rows, headers = [], []
    with open(path, "r", newline="", encoding="utf-8") as f:
        reader = csv.reader(f, delimiter=delimiter, quotechar=quotechar)
        headers = next(reader, [])
        for r in reader:
            if r:
                rows.append(r + [""] * (len(headers) - len(r)))
    return headers, rows


def find_columns(headers):
    """Indexes of the columns the check needs (-1 = not in the CSV), by header name."""
    cols = {"file_path": -1, "ayon_path": -1, "product_name": -1, "version": -1,
            "representation": -1, "task": -1}
    for idx, h in enumerate(headers):
        h = h.lower().strip()
        if h in ("file path", "filepath"):
            cols["file_path"] = idx
        elif h in ("ayon path", "folder path", "folder_path"):
            cols["ayon_path"] = idx
        elif h in ("product name", "product", "subset"):
            cols["product_name"] = idx
        elif h in ("version", "v"):
            cols["version"] = idx
        elif h in ("representation", "repre"):
            cols["representation"] = idx
        elif h in ("task", "task name", "task_name"):
            cols["task"] = idx
    return cols


def normalize_version(v):
    """'v003' / '3' / 3 -> 3; None when there is no number."""
    if v is None or v == "":
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        m = re.search(r"\d+", str(v))
        return int(m.group()) if m else None


def repre_matches(ayon_name, wanted):
    a, w = (ayon_name or "").lower(), (wanted or "").lower()
    return a == w or (w and (w in a or a in w))


# ----------------------------------------------------------------------------- the check
class Row:
    """What is checked for one CSV row (filled in by the caller, see gui/window/publish.py)."""
    __slots__ = ("folder_path", "product_name", "version", "representation", "task")

    def __init__(self, folder_path, product_name, version, representation, task=""):
        self.folder_path = folder_path or ""
        self.product_name = product_name or ""
        self.version = version
        self.representation = representation or ""
        self.task = task or ""


def _safe_list(it):
    return list(it or [])


def _bulk_folders(api, project, paths, log):
    """{path: folder} with one request; falls back to one request per path."""
    paths = sorted({p for p in paths if p})
    if not paths:
        return {}
    out = {}
    try:
        for f in _safe_list(api.get_folders(project, folder_paths=paths)):
            if f.get("path"):
                out[f["path"]] = f
    except TypeError:
        pass  # very old ayon_api: no folder_paths filter
    except Exception as e:
        log("warning", f"Bulk folder query failed, asking one by one: {e}")
    # anything the bulk query did not give back (also real misses) is asked one by one
    for p in [p for p in paths if p not in out]:
        try:
            f = api.get_folder_by_path(project, p)
        except Exception as e:
            log("warning", f"Folder {p}: {e}")
            f = None
        if f:
            out[p] = f
    return out


def _group(items, key):
    out = {}
    for it in items:
        out.setdefault(it.get(key), []).append(it)
    return out


class IngestChecker:
    """check(rows) -> list of status strings, one per row, in order.

    `api` is the ayon_api module (or a fake with the same functions).
    `settings` are the preference values (flat dict) for the status updates.
    `log(level, text)` receives progress messages (called from the worker thread)."""

    def __init__(self, api, project, settings=None, log=None):
        self.api = api
        self.project = project
        self.s = settings or {}
        self.log = log or (lambda level, text: None)

    # -- AYON lookups, all in bulk ---------------------------------------
    def _load(self, rows):
        api, project = self.api, self.project
        folders = _bulk_folders(api, project, [r.folder_path for r in rows], self.log)
        folder_ids = sorted({f["id"] for f in folders.values()})
        products = _safe_list(api.get_products(project, folder_ids=folder_ids)) if folder_ids else []
        product_ids = sorted({p["id"] for p in products})
        versions = _safe_list(api.get_versions(project, product_ids=product_ids)) if product_ids else []
        self.folders = folders
        self.products_by_folder = _group(products, "folderId")
        self.versions_by_product = _group(versions, "productId")
        self._repres_by_version = None
        self._tasks_by_folder = None

    def _repres(self, version_ids):
        if self._repres_by_version is None:
            ids = sorted(set(version_ids))
            repres = _safe_list(self.api.get_representations(self.project, version_ids=ids)) if ids else []
            self._repres_by_version = _group(repres, "versionId")
        return self._repres_by_version

    def _tasks(self):
        if self._tasks_by_folder is None:
            ids = sorted({f["id"] for f in self.folders.values()})
            tasks = _safe_list(self.api.get_tasks(self.project, folder_ids=ids)) if ids else []
            self._tasks_by_folder = _group(tasks, "folderId")
        return self._tasks_by_folder

    # -- per row ---------------------------------------------------------
    def _find(self, row):
        """(status, folder, product, version) without the representation."""
        folder = self.folders.get(row.folder_path)
        if not folder:
            return f"Failed: AYON Folder {row.folder_path} not found", None, None, None
        name = row.product_name.lower()
        product = next((p for p in self.products_by_folder.get(folder["id"], [])
                        if (p.get("name") or "").lower() == name), None)
        if not product:
            return f'Failed: Product name "{row.product_name}" not found', folder, None, None
        target = normalize_version(row.version)
        version = next((v for v in self.versions_by_product.get(product["id"], [])
                        if normalize_version(v.get("version")) == target), None)
        if not version:
            return (f'Failed: version {row.version} of product "{product["name"]}" not found',
                    folder, product, None)
        return OK, folder, product, version

    def check(self, rows):
        """Status per row ("OK" or "Failed: ..."), then the status updates for the OK rows."""
        try:
            self._load(rows)
        except Exception as e:
            self.log("warning", f"Error reading AYON for the Ingest Check: {e}")
            return [f"Failed: Error checking AYON database: {e}" for _ in rows]

        found = [self._find(r) for r in rows]
        try:
            repres = self._repres([v["id"] for (_s, _f, _p, v) in found if v])
        except Exception as e:
            self.log("warning", f"Error reading representations: {e}")
            return [s if s != OK else f"Failed: Error checking AYON database: {e}" for (s, *_x) in found]

        results, ok_rows = [], []
        for row, (status, folder, product, version) in zip(rows, found):
            if status == OK:
                if not any(repre_matches(r.get("name"), row.representation)
                           for r in repres.get(version["id"], [])):
                    status = (f'Failed: version {row.version} of repre "{row.representation}" '
                              f'of product "{product["name"]}" not found')
                else:
                    ok_rows.append((row, folder, product, version))
            results.append(status)

        self._set_statuses(ok_rows)
        return results

    # -- statuses ----------------------------------------------------------
    def _set_statuses(self, ok_rows):
        s, api, project = self.s, self.api, self.project
        status = s.get("ayon_version_status", "Pending Review")
        done_versions, done_products, done_tasks = set(), set(), set()

        def update(kind, key, fn, label, new_status):
            try:
                fn()
                self.log("success", f"Updated AYON {kind} {label} status to: {new_status}")
            except Exception as e:
                self.log("warning", f"Failed to update AYON {kind} status for {label}: {e}")

        want_task = s.get("set_task_status_after_check", True)
        want_neighbour = s.get("set_neighbour_status_after_check", False)
        tasks = None
        if ok_rows and (want_task or want_neighbour):
            try:
                tasks = self._tasks()
            except Exception as e:
                self.log("warning", f"Failed to read tasks for the status update: {e}")
                tasks = {}

        for row, folder, product, version in ok_rows:
            if s.get("set_version_status_after_check", True) and version["id"] not in done_versions:
                done_versions.add(version["id"])
                update("version", version["id"],
                       lambda: api.update_version(project, version_id=version["id"], status=status),
                       f"{row.version} (ID: {version['id']})", status)
            if s.get("set_product_status_after_check", True) and product["id"] not in done_products:
                done_products.add(product["id"])
                update("product", product["id"],
                       lambda: api.update_product(project, product_id=product["id"], status=status),
                       product["name"], status)
            if tasks is None:
                continue
            folder_tasks = tasks.get(folder["id"], [])
            if want_task:
                name = row.task or s.get("ayon_csv_ingest_task", "csvingest")
                task = next((t for t in folder_tasks if (t.get("name") or "").lower() == name.lower()), None)
                if task is None:
                    self.log("warning", f"Task '{name}' not found under folder {row.folder_path}")
                elif task["id"] not in done_tasks:
                    done_tasks.add(task["id"])
                    update("task", task["id"],
                           lambda: api.update_task(project, task_id=task["id"], status=status),
                           task["name"], status)
            if want_neighbour:
                name = s.get("neighbour_task_name", "comp")
                n_status = s.get("neighbour_task_status", "Ready to start")
                task = next((t for t in folder_tasks if (t.get("name") or "").lower() == (name or "").lower()), None)
                if not name:
                    continue
                if task is None:
                    self.log("warning", f"Neighbour task '{name}' not found under folder {row.folder_path}")
                elif ("n", task["id"]) not in done_tasks:
                    done_tasks.add(("n", task["id"]))
                    update("neighbour task", task["id"],
                           lambda: api.update_task(project, task_id=task["id"], status=n_status),
                           task["name"], n_status)
