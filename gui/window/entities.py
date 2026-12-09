"""AYON panel > Create: add folders / tasks and apply entity templates.

Mixin of MainWindow. Everything is created in ftrack when ftrack is set up and reachable -
the ftrack sync then brings it to AYON, and the panel waits for that before refreshing -
otherwise in AYON directly (logic/entity_create.py). Network work runs on threads.
"""
import time

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QDialog, QMessageBox

from logic import entity_create as ec
from gui.notify import show_info

SYNC_TIMEOUT = 120   # seconds to wait for the ftrack -> AYON sync
SYNC_STEP = 3


class EntityCreateWorker(QThread):
    """Creates the planned entities: ftrack first, AYON when ftrack can't be used."""
    done = Signal(object, object, str, str)   # created, errors, backend name, why not ftrack

    def __init__(self, project, ops, creds, existing, parent=None):
        super().__init__(parent)
        self.project, self.ops, self.creds, self.existing = project, list(ops), creds, existing

    def run(self):
        backend, reason = None, ""
        session, reason = ec.ftrack_session(self.creds)
        if session is not None:
            try:
                backend = ec.FtrackBackend(session, self.project)
            except Exception as e:  # noqa: BLE001
                reason = str(e)
        if backend is None:
            try:
                backend = ec.AyonBackend(self.project, existing=self.existing)
            except Exception as e:  # noqa: BLE001
                self.done.emit([], [f"AYON: {e}"], "AYON", reason)
                return
        created, errors = ec.run_ops(backend, self.ops)
        self.done.emit(created, errors, backend.name, reason)


class SyncWaitThread(QThread):
    """Waits until AYON has everything created in ftrack - the folders and the tasks (the
    sync can bring a folder before its tasks) - or the timeout."""
    done = Signal(int, int)   # found, wanted

    def __init__(self, project, paths, parent=None, get_folder=None, timeout=SYNC_TIMEOUT, step=SYNC_STEP,
                 tasks=(), get_task=None):
        super().__init__(parent)
        self.project = project
        self.paths = list(dict.fromkeys(p.strip("/") for p in paths))
        self.tasks = list(dict.fromkeys(tasks))   # (folder path, task name)
        self.timeout, self.step = timeout, step
        self._get, self._get_task = get_folder, get_task

    def run(self):
        get, get_task = self._get, self._get_task
        if get is None or get_task is None:
            import ayon_api
            get = get or ayon_api.get_folder_by_path
            get_task = get_task or ayon_api.get_task_by_name
        wanted = [("folder", p, None) for p in self.paths] + [("task", f.strip("/"), t) for f, t in self.tasks]
        missing, ids = set(wanted), {}
        end = time.monotonic() + self.timeout
        while missing and time.monotonic() < end:
            for kind, path, task in sorted(missing, key=lambda w: (w[0] != "folder", w[1])):
                try:
                    if path not in ids:
                        f = get(self.project, "/" + path, fields=["id"])
                        if f:
                            ids[path] = f["id"]
                    if kind == "folder" and path in ids:
                        missing.discard((kind, path, task))
                    elif kind == "task" and path in ids and get_task(self.project, ids[path], task, fields=["id"]):
                        missing.discard((kind, path, task))
                except Exception:  # noqa: BLE001
                    pass
            if missing:
                time.sleep(self.step)
        self.done.emit(len(wanted) - len(missing), len(wanted))


class EntityMixin:
    # -- what the project has ----------------------------------------------------------
    def _entity_project(self):
        return self.ayon_panel.combo_project.currentText().strip()

    def _entity_types(self):
        """(folder types, task types) of the AYON project, with fallbacks."""
        folder_types, task_types = [], []
        try:
            import ayon_api
            prj = ayon_api.get_project(self._entity_project(), fields=["folderTypes", "taskTypes"]) or {}
            folder_types = [t.get("name") for t in prj.get("folderTypes") or [] if t.get("name")]
            task_types = [t.get("name") for t in prj.get("taskTypes") or [] if t.get("name")]
        except Exception:  # noqa: BLE001
            pass
        if not task_types:
            seen = []

            def walk(fs):
                for f in fs or []:
                    for t in f.get("tasks") or []:
                        if t.get("type") and t["type"] not in seen:
                            seen.append(t["type"])
                    walk(f.get("children"))
            walk(getattr(self.ayon_panel, "root_folders", None))
            task_types = seen
        from gui.entity_dialogs import DEFAULT_FOLDER_TYPES
        return folder_types or list(DEFAULT_FOLDER_TYPES), task_types

    def _existing_entities(self):
        return ec.existing_from_hierarchy(getattr(self.ayon_panel, "root_folders", None))

    def _entity_templates(self):
        return ec.templates_for(self.config.get("entity_templates"), self._entity_project())

    def _entity_ready(self):
        if not self._entity_project():
            show_info(self, "Create", "Pick an AYON project first (and connect to AYON).", self.config)
            return False
        if getattr(self, "_entity_worker", None) is not None and self._entity_worker.isRunning():
            show_info(self, "Create", "Still creating the previous folders - a moment please.", self.config)
            return False
        return True

    # -- Add Folder(s) ----------------------------------------------------------------
    def _on_add_folders(self, parent_path):
        if not self._entity_ready():
            return
        from gui.entity_dialogs import AddFolderDialog
        folder_types, _ = self._entity_types()
        dlg = AddFolderDialog(self._entity_project(), parent_path, list(self._existing_entities()),
                              folder_types, self, templates=self._entity_templates())
        dlg.create_requested.connect(self._create_folders)
        dlg.exec()

    def _create_folders(self, parent_path, names, folder_type, template=None):
        """Create the folders; with a template (picked in the Add Folder dialog) it is
        applied to every new folder in the same run."""
        existing = self._existing_entities()
        parent_path = (parent_path or "").strip("/")
        new_paths, ops, already = [], [], []
        for n in names:
            path = f"{parent_path}/{n}".strip("/")
            if path in existing:
                already.append(path)
                continue
            new_paths.append(path)
            ops.append(("folder", parent_path, n, folder_type))
        if already:
            self.log_message(f"Create: already in AYON, skipped: {', '.join(already)}", "warning")
        if not ops:
            show_info(self, "Add Folder", "All these folders exist already.", self.config)
            return
        if template:
            for p in new_paths:
                t_ops, _ = ec.plan_template(template, p, existing, "merge")
                ops += t_ops
            self.log_message(f"Create: entity template '{template['name']}' on {len(new_paths)} new folder(s).", "info")
        self._run_entity_ops(ops, f"{len(new_paths)} folder(s)")

    # -- Add Task(s) ------------------------------------------------------------------
    def _on_add_tasks(self, folder_path):
        if not self._entity_ready():
            return
        folder_path = (folder_path or "").strip("/")
        if not folder_path:
            show_info(self, "Add Task", "Select the folder the task(s) go to.", self.config)
            return
        from gui.entity_dialogs import AddTaskDialog
        folder_types, task_types = self._entity_types()
        dlg = AddTaskDialog(folder_path, task_types, folder_types, self)
        if dlg.exec() != QDialog.Accepted:
            return
        names, ttype = dlg.names(), dlg.type_combo.currentText().strip()
        existing = self._existing_entities()
        targets = [folder_path]
        if dlg.below_check.isChecked():
            kind = dlg.below_type.currentText()
            node = self.ayon_panel.folder_by_path(folder_path)

            def walk(f):
                for c in f.get("children") or []:
                    if (c.get("type") or "") == kind:
                        targets.append((c.get("path") or "").strip("/"))
                    walk(c)
            if node:
                walk(node)
        ops = []
        for t in targets:
            have = (existing.get(t) or {}).get("tasks") or set()
            ops += [("task", t, n, ttype) for n in names if n not in have]
        if not ops:
            show_info(self, "Add Task", "These tasks exist already.", self.config)
            return
        self._run_entity_ops(ops, f"{len(ops)} task(s)")

    # -- templates ---------------------------------------------------------------------
    def _on_apply_template(self, folder_path):
        if not self._entity_ready():
            return
        templates = self._entity_templates()
        if not templates:
            show_info(self, "Entity Templates", "There are no entity templates yet. Right-click a folder > "
                      "Create Entity Template from Folder... to make one.", self.config)
            return
        from gui.entity_dialogs import ApplyTemplateDialog
        folder_path = (folder_path or "").strip("/")
        dlg = ApplyTemplateDialog(templates, [folder_path] if folder_path else [], self)
        if dlg.exec() != QDialog.Accepted:
            return
        tpl, on_conflict, do_folders, do_tasks = dlg.choice()
        ops, skipped = ec.plan_template(tpl, folder_path, self._existing_entities(), on_conflict, do_folders, do_tasks)
        if skipped:
            self.log_message(f"Template: existing folders skipped: {', '.join(skipped)}", "info")
        if not ops:
            show_info(self, "Apply Template", "Nothing to add - everything in the template is there already.",
                      self.config)
            return
        self._run_entity_ops(ops, f"template '{tpl['name']}'")

    def _on_create_template(self, folder):
        folder = folder or {}
        path = (folder.get("path") or "").strip("/")
        from gui.entity_dialogs import CreateTemplateDialog
        dlg = CreateTemplateDialog(path, self._entity_project(), self)
        if dlg.exec() != QDialog.Accepted:
            return
        name, scope, overwrite, children_only = dlg.values()
        tpl = ec.template_from_folder(folder, name, scope, children_only)
        try:
            self.config["entity_templates"] = ec.store_template(self.config.get("entity_templates"), tpl, overwrite)
        except ValueError as e:
            QMessageBox.warning(self, "Create Template", str(e))
            return
        self.save_config()
        nf, nt = ec.count_template(tpl)
        self.log_message(f"Entity template '{name}' saved ({nf} folders, {nt} tasks).", "success")

    def _on_manage_templates(self):
        from gui.entity_dialogs import ManageTemplatesDialog
        dlg = ManageTemplatesDialog(self.config.get("entity_templates"), self)
        if dlg.exec() == QDialog.Accepted:
            self.config["entity_templates"] = dlg.templates
            self.save_config()

    # -- running ---------------------------------------------------------------------------
    def _run_entity_ops(self, ops, what):
        from logic import credentials
        creds = credentials.resolve(self.secrets)
        worker = EntityCreateWorker(self._entity_project(), ops, creds, self._existing_entities(), self)
        worker.done.connect(lambda created, errors, backend, reason, w=what: self._on_entities_created(
            created, errors, backend, reason, w))
        self._entity_worker = worker
        self.log_message(f"Create: adding {what}...", "info")
        self.statusBar().showMessage(f"Creating {what}...")
        worker.start()

    def _on_entities_created(self, created, errors, backend, reason, what):
        if backend == "AYON" and reason:
            self.log_message(f"Create: not through ftrack - {reason}. Created in AYON directly.", "warning")
        for e in errors:
            self.log_message(f"Create: {e}", "error")
        n_folders = sum(1 for c in created if not c.endswith("(task)"))
        n_tasks = len(created) - n_folders
        msg = f"Created in {backend}: {n_folders} folder(s), {n_tasks} task(s)."
        if errors:
            msg += f" {len(errors)} problem(s) - see the log."
        self.log_message(msg, "success" if not errors else "warning")
        if backend == "ftrack" and created:
            # wait for every new folder AND task: a template may add only tasks, and the
            # sync can bring a folder before its tasks
            paths = [c for c in created if not c.endswith("(task)")]
            tasks = [tuple(c[:-len(" (task)")].rsplit("/", 1)) for c in created if c.endswith("(task)")]
            msg += " Waiting for the ftrack sync to bring them to AYON..."
            self.statusBar().showMessage(msg)
            wait = SyncWaitThread(self._entity_project(), paths, self, tasks=tasks)
            wait.done.connect(self._on_sync_done)
            self._sync_wait = wait
            wait.start()
        else:
            self.statusBar().showMessage(msg, 10000)
            if created:
                self.refresh_ayon_async()
        if errors:
            show_info(self, "Create", msg + "\n\n" + "\n".join(errors[:12]), self.config)

    def _on_sync_done(self, found, wanted):
        if found == wanted:
            self.log_message(f"Create: the ftrack sync brought all {wanted} new folder(s) / task(s) to AYON.", "success")
        else:
            self.log_message(f"Create: after {SYNC_TIMEOUT} s AYON has {found} of {wanted} new folder(s) / task(s) - "
                             "the ftrack sync may be slow or stopped; press Refresh later.", "warning")
        self.statusBar().clearMessage()
        self.refresh_ayon_async()
