"""The Traypublisher CSV: columns from Preferences > CSV, one row per item. No Qt.

Used by the CSV preview (logic/csv_model.py), Export CSV / Publish (gui/window/publish.py)
and core.Session / the CLI, so all three write the same file.
"""
import csv


def parse_columns(conf_str):
    """'Header=template' lines -> [(header, template)]; a line without '=' is a header with no value."""
    cols = []
    for line in (conf_str or "").splitlines():
        if "=" in line:
            header, val = line.split("=", 1)
            cols.append((header.strip(), val.strip()))
        elif line.strip():
            cols.append((line.strip(), ""))
    return cols


def rows(items, column_defs, expand):
    """[[cell, ...]] for the items; expand(template, item) fills in the tokens."""
    return [[expand(template, item) for _h, template in column_defs] for item in items]


def write_csv(path, items, column_defs, expand, delimiter=",", quotechar='"'):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=delimiter, quotechar=quotechar, quoting=csv.QUOTE_MINIMAL)
        writer.writerow([h for h, _t in column_defs])
        writer.writerows(rows(items, column_defs, expand))
