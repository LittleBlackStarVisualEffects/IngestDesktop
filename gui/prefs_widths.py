"""Preferences: give short fields a readable width instead of the full window width.

Driven by logic/schema.py: numbers and choices get a width that fits their content,
short text fields (names, statuses, offsets...) a fixed number of characters;
paths, templates, regexes and commands keep the full width. Rows of radio buttons /
check boxes are packed to the left. Widths are in characters of the dialog font, so
they follow the font size.
"""
from PySide6.QtWidgets import (QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QFormLayout,
                               QHBoxLayout, QRadioButton, QCheckBox, QSpacerItem)

from logic.schema import SCHEMA

# characters of width per text preference (anything not listed keeps the full width)
TEXT_CHARS = {
    "timezone_offset_a": 10, "timezone_offset_b": 10,
    "csv_delimiter": 5, "csv_quotechar": 5,
    "ayon_project": 30, "ayon_csv_ingest_task": 24, "ayon_csv_preset": 30,
    "ayon_version_status": 24, "neighbour_task_name": 24, "neighbour_task_status": 24,
    "ayon_item_product_version_status": 24, "fixed_task_name": 24,
    "ayon_item_task_type_priority": 48, "ayon_item_task_name_priority": 48,
    "ayon_item_product_type_priority": 48, "ayon_item_product_name_priority": 48,
    "ayon_item_repre_priority_extension": 48,
    "version_repl": 40, "folder_repl": 40, "task_repl": 40, "variant_repl": 40,
    "sequence_repl": 40, "episode_repl": 40,
    "thumb_suffix": 24, "pair_review_folder": 30, "pair_thumb_folder": 30,
    "clip_file_prefix": 30, "drawing_cache_path": 30,
    "deadline_department": 30, "deadline_group": 30, "deadline_job_name": 40,
    "deadline_pool": 30, "deadline_secondary_pool": 30,
    "ftrack_api_user": 40, "review_extensions": 30, "ayon_api_key": 60, "ftrack_api_key": 60,
}
NUMBER_CHARS = 14
MIN_CHOICE_CHARS = 16


def _chars(widget, n):
    return int(widget.fontMetrics().averageCharWidth() * n + 24)


def compact(dialog):
    """Apply the widths to a PreferencesDialog; returns {key: max width} (for tests)."""
    done = {}
    for p in SCHEMA:
        w = getattr(dialog, p.widget, None) if p.widget else None
        if w is None:
            continue
        width = None
        if isinstance(w, (QSpinBox, QDoubleSpinBox)):
            width = _chars(w, NUMBER_CHARS)
        elif isinstance(w, QComboBox):
            width = max(w.sizeHint().width() + 16, _chars(w, MIN_CHOICE_CHARS))
        elif isinstance(w, QLineEdit) and p.key in TEXT_CHARS:
            width = _chars(w, TEXT_CHARS[p.key])
        if width:
            w.setMaximumWidth(width)
            done[p.key] = width
    for form in dialog.findChildren(QFormLayout):
        _pack_button_rows(form)
    return done


def _pack_button_rows(form):
    """A row made only of radio buttons / check boxes: keep them together on the left."""
    for row in range(form.rowCount()):
        item = form.itemAt(row, QFormLayout.FieldRole)
        lay = item.layout() if item is not None else None
        if not isinstance(lay, QHBoxLayout):
            continue
        widgets, has_spacer = [], False
        for i in range(lay.count()):
            it = lay.itemAt(i)
            if isinstance(it, QSpacerItem) or it.spacerItem() is not None:
                has_spacer = True
            elif it.widget() is not None:
                widgets.append(it.widget())
        if widgets and not has_spacer and all(isinstance(w, (QRadioButton, QCheckBox)) for w in widgets):
            lay.setSpacing(max(lay.spacing(), 18))
            lay.addStretch(1)
