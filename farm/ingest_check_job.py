"""IngestDesktop: the Ingest Check of a Deadline publish batch, as a farm job.

Run by ayon_console (AYON's Python has ayon_api and Qt):
    ayon_console <this script> <job.json>
after every publish job of the batch has finished (Deadline job dependencies), so the
check does not depend on IngestDesktop staying open. It does what the app does after a
local publish:
  * checks in AYON that every CSV row arrived (logic/ingest_check.py) and sets the
    version / product / task statuses from the preferences,
  * writes the Check column into the ingest log CSV and renames it
    (_checkedOK / _checkedFailed / _checkedMixed),
  * writes the PDF Ingest Report next to it (logic/report_pdf.py), when Qt is there,
  * writes <job folder>/farm_check_result.json for the app.
IngestDesktop copies this script and the logic modules it needs next to the job.
Python 3.9 compatible.
"""
import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def log(level, text):
    print(f"[IngestCheck] {level.upper()}: {text}", flush=True)


def job_file(argv):
    for a in reversed(argv[1:]):
        if a.lower().endswith(".json") and os.path.isfile(a):
            return a
    candidate = os.path.join(HERE, "farm_check.json")
    return candidate if os.path.isfile(candidate) else None


def write_pdf(job, results, csv_new):
    from logic import report_pdf
    font_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts") if os.name == "nt" else ""
    if font_dir and os.path.isdir(font_dir):
        # without a screen ("offscreen") Qt does not find the Windows fonts by itself:
        # every letter came out as a box
        os.environ.setdefault("QT_QPA_FONTDIR", font_dir)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841 (fonts need it)
    family = load_font(font_dir)
    rows = []
    for info, status in zip(job.get("report_rows") or [], results):
        info = dict(info)
        thumb = info.get("thumb")
        if thumb and not os.path.isabs(thumb):
            info["thumb"] = os.path.join(HERE, thumb)
        info["check"] = status
        info["messages"] = [tuple(m) for m in info.get("messages") or []]
        rows.append(info)
    rep = job.get("report") or {}
    pdf = os.path.splitext(csv_new)[0] + ".pdf"
    pages = report_pdf.write_report(pdf, rows, rep.get("page_size", "A4"), rep.get("orientation", "Landscape"),
                                    rep.get("show_times", True), rep.get("show_messages", True),
                                    rep.get("tz_a", "+00:00"), rep.get("tz_b", "+00:00"), font_family=family)
    return pdf if pages else None


def load_font(font_dir):
    """Register a font file with Qt and return its family ("" = Qt's default)."""
    from PySide6.QtGui import QFontDatabase
    candidates = [os.path.join(font_dir, n) for n in ("segoeui.ttf", "arial.ttf", "tahoma.ttf", "verdana.ttf")
                  if font_dir]
    candidates += ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/Library/Fonts/Arial.ttf"]
    family = ""
    for path in candidates:
        if not os.path.isfile(path):
            continue
        fid = QFontDatabase.addApplicationFont(path)
        families = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        if families:
            family = family or families[0]
            # bold too, for the headings
            for suffix in ("b.ttf", "bd.ttf"):  # segoeuib.ttf, arialbd.ttf
                bold = path[:-4] + suffix
                if os.path.isfile(bold):
                    QFontDatabase.addApplicationFont(bold)
            break
    log("info", f"Report font: {family or 'Qt default'}")
    return family


def main(argv):
    path = job_file(argv)
    if not path:
        log("error", f"No job file given (arguments: {argv[1:]}).")
        return 2
    with open(path, encoding="utf-8") as f:
        job = json.load(f)
    result_path = job.get("result_path") or os.path.join(os.path.dirname(path), "farm_check_result.json")
    result = {"ok": 0, "failed": 0, "csv": job.get("csv_path"), "pdf": None, "results": [], "error": ""}
    try:
        import ayon_api
        from logic.ingest_check import IngestChecker, Row, read_csv
        from logic.ingest_finish import write_checked_csv

        csv_path = job["csv_path"]
        delimiter, quotechar = job.get("delimiter", ","), job.get("quotechar", '"')
        headers, rows = read_csv(csv_path, delimiter, quotechar)
        check_rows = [Row.from_dict(d) for d in job.get("check_rows") or []]
        if len(check_rows) != len(rows):
            log("warning", f"{len(rows)} CSV rows but {len(check_rows)} rows to check.")
        log("info", f"Checking {len(check_rows)} row(s) of {os.path.basename(csv_path)} "
                    f"in AYON project {job['project']}...")
        checker = IngestChecker(ayon_api, job["project"], job.get("settings") or {}, log=log)
        results = checker.check(check_rows)
        results = list(results) + ["Failed: not checked"] * (len(rows) - len(results))
        new_csv, suffix, _rows, _headers = write_checked_csv(csv_path, headers, rows, results,
                                                             delimiter, quotechar)
        result.update(ok=results.count("OK"), failed=len(results) - results.count("OK"),
                      csv=new_csv, results=results, suffix=suffix)
        log("info", f"{result['ok']} OK, {result['failed']} failed. Ingest log: {new_csv}")
        if job.get("create_report", True):
            try:
                result["pdf"] = write_pdf(job, results, new_csv)
                log("info", f"PDF report: {result['pdf']}")
            except Exception as e:  # no Qt here: the check itself is done
                log("warning", f"No PDF report: {e}")
        code = 0
    except Exception as e:
        result["error"] = f"{e}"
        log("error", traceback.format_exc())
        code = 1
    try:
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
    except OSError as e:
        log("warning", f"Cannot write {result_path}: {e}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
