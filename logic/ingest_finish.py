"""After the Ingest Check: the checked CSV (a Check column), renamed with the result
(_checkedOK / _checkedFailed / _checkedMixed). Shared by the app and the farm check job.
No Qt."""
import csv
import os
import shutil


def result_suffix(results):
    if results and all(r == "OK" for r in results):
        return "_checkedOK"
    if results and all(str(r).startswith("Failed") for r in results):
        return "_checkedFailed"
    return "_checkedMixed"


def write_checked_csv(csv_path, headers, rows, results, delimiter=",", quotechar='"'):
    """Overwrite the CSV with a Check column, then rename it with the result suffix.
    Returns (new csv path, suffix, checked rows, checked headers); the new path is the
    old one when the rename failed."""
    results = list(results) + ["Failed: not checked"] * (len(rows) - len(results))
    checked_headers = list(headers) + ["Check"]
    checked_rows = [list(r) + [s] for r, s in zip(rows, results)]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=delimiter, quotechar=quotechar, quoting=csv.QUOTE_MINIMAL)
        writer.writerow(checked_headers)
        writer.writerows(checked_rows)
    suffix = result_suffix(results)
    base, ext = os.path.splitext(csv_path)
    new_path = f"{base}{suffix}{ext}"
    try:
        shutil.move(csv_path, new_path)
    except OSError:
        new_path = csv_path
    return new_path, suffix, checked_rows, checked_headers
