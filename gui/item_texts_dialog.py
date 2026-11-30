"""F2 / Rename: edit the user texts of an item - Label, Variant User, Version User, Comment.

Next to Variant User / Version User the resulting Variant and Version are shown
(live while typing), with a warning when the version already exists in AYON - so
it is clear whether anything needs changing.

Previous / Next walk through the enabled items (disabled ones are skipped): the
current item's changes are applied first, then the next item is loaded and
selected in the app. Cancel drops only the changes of the item shown.

Paired reviews are skipped by Previous / Next: a review takes its label, variant,
version and comment from its main file (renaming the main file renames its reviews).
"""
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QPushButton)

FIELDS = ("label", "variant_user", "version_user", "comment")
OK_COLOR, WARN_COLOR = "#8fd18f", "#ff6060"


class ItemTextsDialog(QDialog):
    """item: the item to edit first.
    model: gives variant_value(item) and the item order (model.items); optional.
    apply: callback(item, changes) writing the changes; needed for Previous / Next.
    navigate: callback(item) when another item is shown (select it in the app)."""

    def __init__(self, item, label_pattern="", parent=None, focus="label",
                 model=None, apply=None, navigate=None):
        super().__init__(parent)
        self.model = model
        self._apply_cb = apply
        self._navigate_cb = navigate
        self.label_pattern = (label_pattern or "").strip()
        self.setWindowTitle("Rename / Edit Item Texts")
        self.setMinimumWidth(560)

        lay = QVBoxLayout(self)
        self.lbl_file = QLabel("")
        self.lbl_file.setWordWrap(True)
        self.lbl_file.setToolTip("The file these texts belong to.")
        self.lbl_file.setStyleSheet("color: #999999;")
        lay.addWidget(self.lbl_file)

        form = QFormLayout()
        self.ed_label = QLineEdit()
        self.ed_label.setToolTip("The item's label (used in the product name). Allowed characters: "
                                 "Preferences > GUI > Allowed Label Characters.")
        self.ed_label.setMinimumHeight(28)
        self.ed_label.textChanged.connect(self._refresh)
        form.addRow("Label:", self.ed_label)

        self.ed_variant = QLineEdit()
        self.ed_variant.setToolTip("Variant User: overrides the variant. Empty = the preset's variant.")
        self.ed_variant.textChanged.connect(self._refresh)
        self.lbl_variant = QLabel("")
        self.lbl_variant.setToolTip("The Variant the item will be published with.")
        form.addRow("Variant User:", self._row(self.ed_variant, self.lbl_variant))

        self.ed_version = QLineEdit()
        self.ed_version.setToolTip("Version User: overrides the version. Empty = the parsed version.")
        self.ed_version.textChanged.connect(self._refresh)
        self.lbl_version = QLabel("")
        self.lbl_version.setToolTip("The Version the item will be published with, and the last version "
                                    "already in AYON (red = that version exists).")
        form.addRow("Version User:", self._row(self.ed_version, self.lbl_version))

        self.ed_comment = QPlainTextEdit()
        self.ed_comment.setPlaceholderText("Publish note for this item")
        self.ed_comment.setToolTip("Comment: the publish note of this item. Ctrl+Enter applies.")
        self.ed_comment.setFixedHeight(70)
        self.ed_comment.setTabChangesFocus(True)
        form.addRow("Comment:", self.ed_comment)
        lay.addLayout(form)

        self.lbl_review = QLabel("Paired review: variant, version and comment come from its main file.")
        self.lbl_review.setStyleSheet("color: #ffa02f;")
        self.lbl_review.setToolTip("Unpair the review to give it its own values.")
        lay.addWidget(self.lbl_review)

        self.lbl_error = QLabel("")
        self.lbl_error.setStyleSheet(f"color: {WARN_COLOR};")
        self.lbl_error.setToolTip("Why the label can't be used.")
        lay.addWidget(self.lbl_error)

        btns = QHBoxLayout()
        self.btn_prev = QPushButton("< Previous")
        self.btn_prev.setToolTip("Apply the changes and show the previous enabled item.")
        self.btn_prev.clicked.connect(lambda: self._step(-1))
        self.btn_next = QPushButton("Next >")
        self.btn_next.setToolTip("Apply the changes and show the next enabled item.")
        self.btn_next.clicked.connect(lambda: self._step(1))
        self.lbl_pos = QLabel("")
        self.lbl_pos.setToolTip("Position among the enabled items (disabled items are skipped).")
        self.btn_ok = QPushButton("Apply")
        self.btn_ok.setObjectName("IngestButton")
        self.btn_ok.setToolTip("Apply the changes and close (Enter).")
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setToolTip("Close without the changes of this item (Esc).")
        self.btn_cancel.clicked.connect(self.reject)
        btns.addWidget(self.btn_prev)
        btns.addWidget(self.btn_next)
        btns.addWidget(self.lbl_pos)
        btns.addStretch()
        btns.addWidget(self.btn_ok)
        btns.addWidget(self.btn_cancel)
        lay.addLayout(btns)

        self._focus = focus
        self.load(item)

    @staticmethod
    def _row(edit, label):
        w = QHBoxLayout()
        w.addWidget(edit, 3)
        w.addWidget(label, 2)
        return w

    # ------------------------------------------------------------------ item
    def load(self, item):
        """Show `item` in the dialog."""
        self.item = item
        is_review = getattr(item, "pair_main", None) is not None
        self.lbl_file.setText(getattr(item, "file_path", "") or "")
        for w in (self.ed_label, self.ed_variant, self.ed_version):
            w.blockSignals(True)
        self.ed_label.setText(item.label or "")
        self.ed_variant.setText(item.variant_user or "")
        self.ed_version.setText(str(item.version_user or ""))
        for w in (self.ed_label, self.ed_variant, self.ed_version):
            w.blockSignals(False)
        self.ed_comment.setPlainText(item.comment or "")
        for w in (self.ed_variant, self.ed_version, self.ed_comment):
            w.setReadOnly(is_review)
        self.lbl_review.setVisible(is_review)
        self._refresh()
        self._update_nav()
        target = {"variant_user": self.ed_variant, "version_user": self.ed_version,
                  "comment": self.ed_comment}.get(self._focus, self.ed_label)
        target.setFocus()
        if isinstance(target, QLineEdit):
            target.selectAll()

    # ------------------------------------------------------------------ preview
    def preview_variant(self):
        """The Variant the item gets with the typed Variant User."""
        typed = self.ed_variant.text().strip()
        item = self.item
        if getattr(item, "pair_main", None) is not None:
            typed = None  # inherited - show what it is
        if self.model is None or not hasattr(self.model, "variant_value"):
            return typed or getattr(item, "effective_variant", "") or ""
        if typed is None:
            return self.model.variant_value(item)
        old = item.variant_user
        try:
            item.variant_user = typed  # preview only, restored at once
            return self.model.variant_value(item)
        finally:
            item.variant_user = old

    def preview_version(self):
        """(version, last AYON version or None, collides)"""
        item = self.item
        typed = self.ed_version.text().strip()
        if getattr(item, "pair_main", None) is not None:
            ver = item.effective_version  # inherited from the main file
        else:
            ver = typed or item.version
        last = getattr(item, "last_ayon_version", None)
        collides = False
        if last is not None:
            try:
                collides = int(last) >= int(ver)
            except (TypeError, ValueError):
                collides = True
        return ver, last, collides

    def _refresh(self, *_):
        ok, why = self.label_ok(self.ed_label.text())
        self.lbl_error.setText(why)
        self.ed_label.setStyleSheet("" if ok else f"border: 1px solid {WARN_COLOR};")
        self.btn_ok.setEnabled(ok)
        self.lbl_variant.setText(f"Variant: {self.preview_variant() or '(empty)'}")
        ver, last, collides = self.preview_version()
        text = f"Version: {ver}"
        if last is not None:
            text += f"   (AYON last: {last})"
        self.lbl_version.setText(text + ("  - exists!" if collides else ""))
        self.lbl_version.setStyleSheet(f"color: {WARN_COLOR};" if collides else "")
        self._update_nav()

    # ------------------------------------------------------------------ navigation
    def _enabled_items(self):
        items = list(getattr(self.model, "items", []) or []) if self.model is not None else []
        return [it for it in items if self._navigable(it)]

    @staticmethod
    def _navigable(it):
        """Enabled, and not a paired review (it follows its main file)."""
        return getattr(it, "is_tagged", True) and getattr(it, "pair_main", None) is None

    def _neighbour(self, direction):
        items = list(getattr(self.model, "items", []) or []) if self.model is not None else []
        if self.item not in items:
            return None
        i = items.index(self.item)
        rng = range(i + 1, len(items)) if direction > 0 else range(i - 1, -1, -1)
        for j in rng:
            if self._navigable(items[j]):
                return items[j]
        return None

    def _update_nav(self):
        if not hasattr(self, "btn_prev"):
            return
        can_nav = self._apply_cb is not None and self.model is not None
        ok = self.btn_ok.isEnabled()
        self.btn_prev.setEnabled(can_nav and ok and self._neighbour(-1) is not None)
        self.btn_next.setEnabled(can_nav and ok and self._neighbour(1) is not None)
        enabled = self._enabled_items()
        if enabled:
            pos = enabled.index(self.item) + 1 if self.item in enabled else "-"
            self.lbl_pos.setText(f"{pos} / {len(enabled)}")
        else:
            self.lbl_pos.setText("")
        for w in (self.btn_prev, self.btn_next, self.lbl_pos):
            w.setVisible(can_nav)

    def _step(self, direction):
        target = self._neighbour(direction)
        if target is None or not self.btn_ok.isEnabled():
            return
        changes = self.changes()
        if changes and self._apply_cb is not None:
            self._apply_cb(self.item, changes)
        self.load(target)
        if self._navigate_cb is not None:
            self._navigate_cb(target)

    # ------------------------------------------------------------------ keys / values
    def keyPressEvent(self, event):
        if (event.key() in (Qt.Key_Return, Qt.Key_Enter) and event.modifiers() & Qt.ControlModifier
                and self.btn_ok.isEnabled()):
            self.accept()
            return
        super().keyPressEvent(event)

    def label_ok(self, text):
        text = text.strip()
        if not text:
            return False, "The label can't be empty."
        if not self.label_pattern:
            return True, ""
        try:
            if re.fullmatch(self.label_pattern, text) is None:
                return False, f"Not allowed by Allowed Label Characters: {self.label_pattern}"
        except re.error:
            return True, ""  # a broken pattern never blocks work (as in the model)
        return True, ""

    def values(self):
        """The edited texts, stripped (comment keeps its inner line breaks)."""
        return {
            "label": self.ed_label.text().strip(),
            "variant_user": self.ed_variant.text().strip(),
            "version_user": self.ed_version.text().strip(),
            "comment": self.ed_comment.toPlainText().strip(),
        }

    def changes(self):
        """Only the fields that differ from the item shown (and are editable)."""
        vals = self.values()
        out = {}
        for f in FIELDS:
            if f != "label" and getattr(self.item, "pair_main", None) is not None:
                continue
            if vals[f] != str(getattr(self.item, f, "") or "").strip():
                out[f] = vals[f]
        return out
