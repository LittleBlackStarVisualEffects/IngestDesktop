"""Page layout of the PDF Ingest Report (no Qt here).

The report is drawn row by row so a row is never split over two pages:
paginate() decides where every block goes, the GUI only paints it.
Units are "report pixels" (96 per inch), the unit QTextDocument lays out in.
"""

PX_PER_INCH = 96.0
MM_PER_INCH = 25.4
MARGIN_MM = 7.5

PAGE_SIZES_MM = {            # portrait width, height
    "A4": (210.0, 297.0),
    "Letter": (215.9, 279.4),
}
CONTINUOUS = "Continuous"


def mm_to_px(mm):
    return mm / MM_PER_INCH * PX_PER_INCH


def px_to_mm(px):
    return px / PX_PER_INCH * MM_PER_INCH


def page_size_mm(page_size, orientation):
    """(width, height) of the paper in mm. Continuous uses the A4 width; its height is set later."""
    w, h = PAGE_SIZES_MM.get(page_size, PAGE_SIZES_MM["A4"])
    if str(orientation).lower() == "landscape":
        w, h = h, w
    return w, h


def content_size_px(page_size, orientation, margin_mm=MARGIN_MM):
    """Width and height of the printable area in report pixels (height None for Continuous)."""
    w, h = page_size_mm(page_size, orientation)
    width = mm_to_px(w - 2 * margin_mm)
    if page_size == CONTINUOUS:
        return width, None
    return width, mm_to_px(h - 2 * margin_mm)


def paginate(head_h, header_h, row_heights, page_h, gap=0.0):
    """Place the report blocks on pages.

    head_h: title block (first page only), header_h: table header (repeated on
    every page), row_heights: one per row. page_h None = one continuous page.
    Returns (placements, page_count, total_height) where placements is a list of
    (kind, index, page, y): kind is "head", "header" or "row".
    A row that does not fit on the rest of the page starts a new page; a row
    taller than a whole page is placed alone at the top of its own page.
    """
    out = [("head", 0, 0, 0.0), ("header", 0, 0, head_h + gap)]
    page, y = 0, head_h + gap + header_h
    rows_on_page = 0
    for i, h in enumerate(row_heights):
        if page_h is not None and rows_on_page and y + h > page_h:
            page += 1
            out.append(("header", page, page, 0.0))
            y, rows_on_page = header_h, 0
        out.append(("row", i, page, y))
        y += h
        rows_on_page += 1
    return out, page + 1, y
