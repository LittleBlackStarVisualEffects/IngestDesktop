"""Dialogs of AYON panel > Create: Add Folder(s) (one, or a numbered sequence, like the
AYON web app), Add Task(s), entity templates (apply / create from a folder / manage).
The work is done by gui/window/entities.py and logic/entity_create.py."""
import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFormLayout, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QSpinBox,
                               QVBoxLayout, QWidget)

from logic import entity_create as ec

DEFAULT_FOLDER_TYPES = ["Folder", "Episode", "Sequence", "Shot", "Asset"]


def _arrow():
    lbl = QLabel("→")
    lbl.setAlignment(Qt.AlignCenter)
    return lbl


class AddFolderDialog(QDialog):
    """Add New Folder: Parent folder, Type, Label - or with Sequence on: Prefix, First Name,
    Second Name, Count (sq020_sh200, sq020_sh210, 10 -> sq020_sh200 ... sq020_sh290).
    Create more keeps the dialog open after creating."""
    create_requested = Signal(str, list, str, object)   # parent path, names, folder type, template / None

    def __init__(self, project, parent_path, folder_paths, folder_types, parent=None, templates=None):
        super().__init__(parent)
        self.project = project
        self.setMinimumWidth(640)
        lay = QVBoxLayout(self)

        lay.addWidget(QLabel("Parent folder"))
        self.parent_combo = QComboBox()
        self.parent_combo.setEditable(False)
        self.parent_combo.addItem(f"(project {project})", "")
        for p in sorted(folder_paths or []):
            self.parent_combo.addItem(p, p)
        i = self.parent_combo.findData((parent_path or "").strip("/"))
        self.parent_combo.setCurrentIndex(max(0, i))
        lay.addWidget(self.parent_combo)

        self.type_combo = QComboBox()
        self.type_combo.addItems(list(folder_types or DEFAULT_FOLDER_TYPES))
        shot = self.type_combo.findText("Shot")   # the usual case; else the first type
        if shot >= 0:
            self.type_combo.setCurrentIndex(shot)
        self.label_edit = QLineEdit()
        self.prefix_check = QCheckBox()
        self.prefix_check.setToolTip("Put the parent folder's name and _ in front of every name.")
        self.first_edit = QLineEdit()
        self.second_edit = QLineEdit()
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 999)
        self.count_spin.setValue(10)

        grid = QGridLayout()
        grid.addWidget(QLabel("Type"), 0, 0)
        grid.addWidget(self.type_combo, 1, 0)
        # single folder
        self.single_widgets = [QLabel("Label"), self.label_edit]
        grid.addWidget(self.single_widgets[0], 0, 2)
        grid.addWidget(self.label_edit, 1, 2, 1, 5)
        # sequence
        self.seq_widgets = []
        for col, (title, w) in enumerate((("Prefix", self.prefix_check), ("First Name", self.first_edit),
                                          ("Second Name", self.second_edit), ("Count", self.count_spin)), start=1):
            title_lbl = QLabel(title)
            arrow = _arrow()
            grid.addWidget(arrow, 1, col * 2 - 1)
            grid.addWidget(title_lbl, 0, col * 2)
            grid.addWidget(w, 1, col * 2)
            self.seq_widgets += [title_lbl, w, arrow]
        lay.addLayout(grid)
        self.lbl_example = QLabel("")
        self.lbl_example.setWordWrap(True)
        lay.addWidget(self.lbl_example)

        # entity template applied to every new folder (its tasks on it, its folders below it)
        self.templates = list(templates or [])
        tpl_row = QHBoxLayout()
        tpl_row.addWidget(QLabel("Entity template"))
        self.template_combo = QComboBox()
        self.template_combo.addItem("(no template)")
        for t in self.templates:
            nf, nt = ec.count_template(t)
            self.template_combo.addItem(f"{t['name']}  ({nf} folders, {nt} tasks)")
        self.template_combo.setToolTip("Apply an entity template to every new folder: its tasks go on the "
                                       "folder, its folders below it. Manage them in Create > Manage "
                                       "Entity Templates.")
        self.template_combo.setEnabled(bool(self.templates))
        tpl_row.addWidget(self.template_combo, 1)
        lay.addLayout(tpl_row)

        bottom = QHBoxLayout()
        self.sequence_check = QCheckBox("Sequence")
        self.sequence_check.setToolTip("Create a numbered run of folders: first name, second name (gives "
                                       "the step), how many.")
        bottom.addWidget(self.sequence_check)
        bottom.addStretch()
        self.more_check = QCheckBox("Create more")
        self.more_check.setToolTip("Keep this window open after creating.")
        bottom.addWidget(self.more_check)
        self.btn_create = QPushButton("✓ Create folder")
        self.btn_create.setObjectName("IngestButton")
        self.btn_create.clicked.connect(self._on_create)
        bottom.addWidget(self.btn_create)
        lay.addLayout(bottom)

        for w in (self.label_edit, self.first_edit, self.second_edit):
            w.textChanged.connect(self._update)
        self.count_spin.valueChanged.connect(self._update)
        self.prefix_check.toggled.connect(self._update)
        self.parent_combo.currentIndexChanged.connect(self._update)
        self.sequence_check.toggled.connect(self._update)
        self._update()

    def parent_path(self):
        return self.parent_combo.currentData() or ""

    def template(self):
        i = self.template_combo.currentIndex() - 1
        return self.templates[i] if 0 <= i < len(self.templates) else None

    def names(self):
        """The names to create; raises ValueError with what is wrong."""
        if self.sequence_check.isChecked():
            prefix = ""
            if self.prefix_check.isChecked():
                parent = self.parent_path().rsplit("/", 1)[-1]
                prefix = f"{parent}_" if parent else ""
            names = ec.sequence_names(self.first_edit.text().strip(), self.second_edit.text().strip(),
                                      self.count_spin.value(), prefix)
        else:
            names = [self.label_edit.text().strip()]
        for n in names:
            problem = ec.name_problem(n)
            if problem:
                raise ValueError(problem)
        return names

    def _update(self, *_):
        seq = self.sequence_check.isChecked()
        for w in self.seq_widgets:
            w.setVisible(seq)
        for w in self.single_widgets:
            w.setVisible(not seq)
        self.setWindowTitle(f"Add New Folder - {self.parent_path() or self.project}")
        try:
            names = self.names()
        except ValueError as e:
            self.lbl_example.setText(str(e) if (self.label_edit.text() or self.first_edit.text()) else "")
            self.btn_create.setEnabled(False)
            return
        self.btn_create.setEnabled(True)
        self.btn_create.setText("✓ Create folder" if len(names) == 1 else f"✓ Create {len(names)} folders")
        if seq:
            shown = ", ".join(names[:3]) + (f" ... {names[-1]}" if len(names) > 3 else "")
            self.lbl_example.setText(f"Example: {shown}")
        else:
            self.lbl_example.setText(f"Name: {names[0]}")

    def _on_create(self):
        try:
            names = self.names()
        except ValueError as e:
            QMessageBox.warning(self, "Add Folder", str(e))
            return
        self.create_requested.emit(self.parent_path(), names, self.type_combo.currentText(), self.template())
        if not self.more_check.isChecked():
            self.accept()


class AddTaskDialog(QDialog):
    """Add tasks to a folder (optionally to every folder of a type below it)."""

    def __init__(self, folder_path, task_types, folder_types, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Add Task(s) - {folder_path}")
        self.setMinimumWidth(460)
        form = QFormLayout(self)
        self.names_edit = QLineEdit()
        self.names_edit.setPlaceholderText("comp  or  comp, lgt, fx")
        self.names_edit.setToolTip("One task, or several separated by commas or spaces.")
        self.type_combo = QComboBox()
        self.type_combo.addItems(list(task_types or []))
        self.type_combo.setEditable(True)
        self.below_check = QCheckBox("Also to every folder below it of type")
        self.below_type = QComboBox()
        self.below_type.addItems(list(folder_types or DEFAULT_FOLDER_TYPES))
        i = self.below_type.findText("Shot")
        self.below_type.setCurrentIndex(max(0, i))
        below = QHBoxLayout()
        below.addWidget(self.below_check)
        below.addWidget(self.below_type)
        form.addRow("Folder:", QLabel(folder_path or "(project)"))
        form.addRow("Task name(s):", self.names_edit)
        form.addRow("Task type:", self.type_combo)
        form.addRow("", below)
        btns = QHBoxLayout()
        btns.addStretch()
        self.btn_ok = QPushButton("✓ Create task(s)")
        self.btn_ok.setObjectName("IngestButton")
        self.btn_ok.clicked.connect(self._ok)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        btns.addWidget(self.btn_ok)
        btns.addWidget(cancel)
        form.addRow(btns)

    def names(self):
        names = [n for n in self.names_edit.text().replace(",", " ").split() if n]
        if not names:
            raise ValueError("Type a task name.")
        for n in names:
            p = ec.name_problem(n)
            if p:
                raise ValueError(p)
        return names

    def _ok(self):
        try:
            self.names()
        except ValueError as e:
            QMessageBox.warning(self, "Add Task", str(e))
            return
        if not self.type_combo.currentText().strip():
            QMessageBox.warning(self, "Add Task", "Pick a task type.")
            return
        self.accept()


class ApplyTemplateDialog(QDialog):
    """Pick an entity template, what to apply (folders / tasks) and what to do with
    folders that already exist (Skip / Merge). With ask_mode it is the "apply a template
    to the new folders?" question: No Template closes it without one."""

    def __init__(self, templates, targets, parent=None, ask_mode=False):
        super().__init__(parent)
        self.templates = list(templates or [])
        self.setWindowTitle("Apply Entity Template")
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        n = len(targets or [])
        what = f"the {n} new folder(s)" if ask_mode else (", ".join(targets) if targets else "the project")
        lay.addWidget(QLabel(f"Apply an entity template to {what}?" if ask_mode else f"Apply to: {what}"))
        form = QFormLayout()
        self.combo = QComboBox()
        for t in self.templates:
            nf, nt = ec.count_template(t)
            scope = "studio" if t["scope"] == ec.SCOPE_STUDIO else "project"
            self.combo.addItem(f"{t['name']}  ({nf} folders, {nt} tasks, {scope})")
        form.addRow("Template:", self.combo)
        self.chk_folders = QCheckBox("Folders")
        self.chk_folders.setChecked(True)
        self.chk_tasks = QCheckBox("Tasks")
        self.chk_tasks.setChecked(True)
        fields = QHBoxLayout()
        fields.addWidget(self.chk_folders)
        fields.addWidget(self.chk_tasks)
        fields.addStretch()
        form.addRow("Fields to apply:", fields)
        self.rb_skip = QRadioButton("Skip")
        self.rb_skip.setToolTip("A folder that already exists is left alone, with everything in it.")
        self.rb_merge = QRadioButton("Merge")
        self.rb_merge.setToolTip("A folder that already exists is kept; what is missing inside it is added.")
        self.rb_merge.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.rb_skip)
        grp.addButton(self.rb_merge)
        conflict = QHBoxLayout()
        conflict.addWidget(self.rb_skip)
        conflict.addWidget(self.rb_merge)
        conflict.addStretch()
        form.addRow("On conflict:", conflict)
        lay.addLayout(form)
        lay.addWidget(QLabel("Nothing is deleted or renamed."))
        btns = QHBoxLayout()
        btns.addStretch()
        self.btn_apply = QPushButton("Apply Template")
        self.btn_apply.setObjectName("IngestButton")
        self.btn_apply.clicked.connect(self.accept)
        self.btn_apply.setEnabled(bool(self.templates))
        cancel = QPushButton("No Template" if ask_mode else "Cancel")
        cancel.clicked.connect(self.reject)
        btns.addWidget(self.btn_apply)
        btns.addWidget(cancel)
        lay.addLayout(btns)

    def choice(self):
        """(template, on_conflict, folders, tasks)"""
        t = self.templates[self.combo.currentIndex()] if self.templates else None
        return (t, "skip" if self.rb_skip.isChecked() else "merge",
                self.chk_folders.isChecked(), self.chk_tasks.isChecked())


class CreateTemplateDialog(QDialog):
    """AYON's "Create template": name, scope, overwrite existing, children only."""

    def __init__(self, folder_path, project, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create Entity Template")
        self.setMinimumWidth(440)
        form = QFormLayout(self)
        form.addRow("From folder:", QLabel(folder_path))
        self.name_edit = QLineEdit()
        form.addRow("Template name:", self.name_edit)
        self.scope_combo = QComboBox()
        self.scope_combo.addItem("Studio (every project)", ec.SCOPE_STUDIO)
        if project:
            self.scope_combo.addItem(f"Project {project}", project)
        form.addRow("Template scope:", self.scope_combo)
        self.chk_overwrite = QCheckBox("Overwrite existing")
        self.chk_overwrite.setToolTip("A template with the same name (and scope) is replaced.")
        self.chk_children = QCheckBox("Children only")
        self.chk_children.setChecked(True)
        self.chk_children.setToolTip("Only the folder's tasks and child folders - the usual choice for shots "
                                     "and assets. Off: the folder itself too.")
        form.addRow("", self.chk_overwrite)
        form.addRow("", self.chk_children)
        btns = QHBoxLayout()
        btns.addStretch()
        ok = QPushButton("Create Template")
        ok.setObjectName("IngestButton")
        ok.clicked.connect(self._ok)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        form.addRow(btns)

    def _ok(self):
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Create Template", "Type a template name.")
            return
        self.accept()

    def values(self):
        return (self.name_edit.text().strip(), self.scope_combo.currentData(),
                self.chk_overwrite.isChecked(), self.chk_children.isChecked())


class ManageTemplatesDialog(QDialog):
    """List of the entity templates; edit one as JSON, delete one. OK returns the list."""

    def __init__(self, templates, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Entity Templates")
        self.resize(820, 520)
        self.templates = [ec.normalize_template(t) for t in templates or []]
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.list = QListWidget()
        left.addWidget(self.list, 1)
        self.btn_delete = QPushButton("Delete")
        self.btn_delete.clicked.connect(self._delete)
        left.addWidget(self.btn_delete)
        lay.addLayout(left, 1)
        right = QVBoxLayout()
        right.addWidget(QLabel('The template as JSON: "tasks" go on the target folder, "folders" below it '
                               '(each with its own "tasks" and "folders").'))
        self.editor = QPlainTextEdit()
        right.addWidget(self.editor, 1)
        row = QHBoxLayout()
        self.lbl_error = QLabel("")
        row.addWidget(self.lbl_error, 1)
        self.btn_apply_edit = QPushButton("Keep Changes")
        self.btn_apply_edit.clicked.connect(self._keep_edit)
        row.addWidget(self.btn_apply_edit)
        right.addLayout(row)
        btns = QHBoxLayout()
        btns.addStretch()
        ok = QPushButton("Save")
        ok.setObjectName("IngestButton")
        ok.clicked.connect(self.accept)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        right.addLayout(btns)
        lay.addLayout(right, 2)
        self.list.currentRowChanged.connect(self._show)
        self._fill()

    def _fill(self, row=0):
        self.list.clear()
        for t in self.templates:
            nf, nt = ec.count_template(t)
            scope = "studio" if t["scope"] == ec.SCOPE_STUDIO else t["scope"]
            self.list.addItem(QListWidgetItem(f"{t['name']}  [{scope}]  {nf} folders, {nt} tasks"))
        if self.templates:
            self.list.setCurrentRow(min(row, len(self.templates) - 1))
        else:
            self.editor.setPlainText("")

    def _show(self, row):
        self.lbl_error.setText("")
        if 0 <= row < len(self.templates):
            self.editor.setPlainText(json.dumps(self.templates[row], indent=2))

    def _keep_edit(self):
        row = self.list.currentRow()
        if not (0 <= row < len(self.templates)):
            return
        try:
            t = ec.normalize_template(json.loads(self.editor.toPlainText()))
        except ValueError as e:
            self.lbl_error.setText(f"Not valid JSON: {e}")
            return
        if not t["name"]:
            self.lbl_error.setText("The template needs a name.")
            return
        self.templates[row] = t
        self._fill(row)

    def _delete(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.templates):
            del self.templates[row]
            self._fill(row)
