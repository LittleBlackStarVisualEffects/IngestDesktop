"""The PDF Ingest Report, shared by the app (gui/window/publish.py) and the farm check job
(farm/ingest_check_job.py).

The report is built from plain row dicts, so it can be made where there are no items:
    {"filename", "variant", "folder", "version", "length", "frame_start", "frame_end",
     "check", "thumb" (QImage, a PNG path or None), "messages" [(color, text)]}
Qt (PySide6) is imported only when the PDF is written. Rows are drawn one by one and
never split over two pages (logic/report_layout.py).
"""
import datetime
import html as html_lib
import os
import re

from logic import report_layout as rl

# columns: (width %, alignment) and titles
REPORT_COLUMNS = [(9, "center"), (22, "left"), (10, "left"), (20, "left"), (6, "center"),
                  (7, "center"), (7, "center"), (7, "center"), (12, "left")]
REPORT_HEADERS = ["Thumbnail", "File Name", "Variant", "Ayon Folder", "Version",
                  "Length (frames)", "Frame Start", "Frame End", "Check"]
ERROR_COLOR, WARNING_COLOR = "#c62828", "#ef6c00"


def _esc(v):
    return html_lib.escape(str(v)) if v is not None else ""


def offset_hours(text):
    """'+01:00' / '-8' / '5.5' -> hours (0 when it can't be read)."""
    text = str(text or "").strip()
    m = re.match(r"^([+-]?)(\d+)(?::(\d+))?$", text)
    if m:
        sign = -1 if m.group(1) == "-" else 1
        return sign * (int(m.group(2)) + (int(m.group(3)) if m.group(3) else 0) / 60.0)
    try:
        return float(text)
    except ValueError:
        return 0.0


def times(tz_a, tz_b, now=None, utc_now=None):
    """(local time with offset A, client time with offset B) as shown in the report."""
    now = now or datetime.datetime.now()
    utc_now = utc_now or datetime.datetime.now(datetime.timezone.utc)
    client = utc_now + datetime.timedelta(hours=offset_hours(tz_b))
    return (now.strftime("%Y-%m-%d %H:%M") + f" {tz_a}",
            client.strftime("%Y-%m-%d %H:%M") + f" {tz_b}")


def row_html(cells, messages, header=False):
    """One table row (and its check messages) as a stand-alone HTML table; every row has
    the same column percentages, so separately drawn rows line up."""
    bg = ' bgcolor="#f2f2f2"' if header else ""
    size = "10pt" if header else "9pt"
    tds = [f'<td width="{w}%" align="{a}" valign="middle"{bg} style="font-size: {size}; color: #333333;">{c}</td>'
           for (w, a), c in zip(REPORT_COLUMNS, cells)]
    out = '<table width="100%" cellspacing="0" cellpadding="5" border="0"><tr>' + "".join(tds) + "</tr>"
    if messages:
        lines = "<br/>".join(f'<span style="color: {c};">{_esc(t)}</span>' for c, t in messages)
        out += f'<tr><td colspan="{len(REPORT_COLUMNS)}" style="font-size: 9pt;">{lines}</td></tr>'
    return out + "</table>"


def head_html(n_rows, n_ok, show_times=True, tz_a="+00:00", tz_b="+00:00"):
    lines = []
    if show_times:
        a, b = times(tz_a, tz_b)
        lines += [f"<b>Local:</b> {a}", f"<b>Client:</b> {b}"]
    lines.append(f"<b>Items:</b> {n_rows} published, {n_ok} confirmed in AYON")
    return ('<h1 style="font-size: 22pt; color: #111111;">Ingest Report</h1>'
            '<p style="font-size: 10pt; color: #666666;">' + "<br/>".join(lines) + "</p>")


def _cells(row, thumb_name):
    status = row.get("check") or ""
    color = "#2e7d32" if status == "OK" else "#c62828"
    thumb = (f'<img src="{thumb_name}" />' if thumb_name
             else '<span style="color: #888888; font-size: 8pt;">No Image</span>')
    return [thumb, _esc(row.get("filename")), _esc(row.get("variant")), _esc(row.get("folder")),
            "v" + _esc(row.get("version")), _esc(row.get("length", "1")),
            _esc(row.get("frame_start", "-")), _esc(row.get("frame_end", "-")),
            f'<span style="color: {color};">{_esc(status)}</span>']


def write_report(pdf_path, rows, page_size="A4", orientation="Landscape", show_times=True,
                 show_messages=True, tz_a="+00:00", tz_b="+00:00", font_family=""):
    """Write the PDF. Returns the number of pages (0 = nothing to write).
    font_family: a font to use (the farm job loads one: without a screen Qt finds none)."""
    rows = [r for r in rows if r]
    if not rows:
        return 0
    from PySide6.QtCore import QMarginsF, QSizeF, QUrl, QPointF
    from PySide6.QtGui import (QPdfWriter, QTextDocument, QPageLayout, QPageSize, QPainter, QPen,
                               QColor, QImage, QFont)

    width_px, page_h = rl.content_size_px(page_size, orientation)
    dpi_device = QImage(1, 1, QImage.Format_RGB32)  # lay text out at 96 dpi, whatever the screen
    dpi_device.setDotsPerMeterX(round(rl.PX_PER_INCH / 0.0254))
    dpi_device.setDotsPerMeterY(round(rl.PX_PER_INCH / 0.0254))

    def make_doc(html, resources=()):
        doc = QTextDocument()
        doc.documentLayout().setPaintDevice(dpi_device)
        doc.setDocumentMargin(0)
        families = (f"'{font_family}', " if font_family else "") + "'Segoe UI', Arial, sans-serif"
        doc.setDefaultStyleSheet("body, td, p, h1, span { font-family: " + families + "; }")
        if font_family:
            doc.setDefaultFont(QFont(font_family))
        for name, img in resources:
            doc.addResource(QTextDocument.ImageResource, QUrl(name), img)
        doc.setHtml(html)
        doc.setTextWidth(width_px)
        return doc

    row_docs = []
    for i, row in enumerate(rows):
        img = row.get("thumb")
        if isinstance(img, str):
            img = QImage(img) if img and os.path.isfile(img) else None
        if img is not None and img.isNull():
            img = None
        name = f"thumb_{i}.png" if img is not None else ""
        messages = (row.get("messages") or []) if show_messages else []
        row_docs.append(make_doc(row_html(_cells(row, name), messages), [(name, img)] if name else []))
    n_ok = sum(1 for r in rows if r.get("check") == "OK")
    head_doc = make_doc(head_html(len(rows), n_ok, show_times, tz_a, tz_b))
    header_doc = make_doc(row_html(["<b>" + h + "</b>" for h in REPORT_HEADERS], [], header=True))
    placements, pages, total_h = rl.paginate(
        head_doc.size().height(), header_doc.size().height(),
        [d.size().height() for d in row_docs], page_h, gap=6.0)

    paper_w, paper_h = rl.page_size_mm(page_size, orientation)
    if page_size == rl.CONTINUOUS:
        paper_h = rl.px_to_mm(total_h + 4) + 2 * rl.MARGIN_MM
        qsize = QPageSize(QSizeF(paper_w, paper_h), QPageSize.Millimeter, "Continuous", QPageSize.ExactMatch)
        qorient = QPageLayout.Portrait  # the size is already as wide / tall as wanted
    else:
        qsize = QPageSize(QPageSize.A4 if page_size == "A4" else QPageSize.Letter)
        qorient = QPageLayout.Landscape if orientation == "Landscape" else QPageLayout.Portrait
    m = rl.MARGIN_MM
    writer = QPdfWriter(pdf_path)
    writer.setPageLayout(QPageLayout(qsize, qorient, QMarginsF(m, m, m, m), QPageLayout.Millimeter))
    painter = QPainter(writer)
    try:
        scale = writer.resolution() / rl.PX_PER_INCH
        painter.scale(scale, scale)
        line = QPen(QColor("#d0d0d0"))
        line.setWidthF(0.8)
        current = 0
        for kind, index, page, y in placements:
            if page != current:
                writer.newPage()
                current = page
            doc = head_doc if kind == "head" else header_doc if kind == "header" else row_docs[index]
            painter.save()
            painter.translate(0, y)
            doc.drawContents(painter)
            painter.restore()
            if kind != "head":  # the row divider (under the header a darker one)
                painter.setPen(QPen(QColor("#bbbbbb"), 1.5) if kind == "header" else line)
                bottom = y + doc.size().height()
                painter.drawLine(QPointF(0, bottom), QPointF(width_px, bottom))
    finally:
        painter.end()
    del writer  # finalise the PDF file now
    return pages
