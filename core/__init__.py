"""IngestDesktop without the window: one API for the GUI, scripts, a CLI and (later) MCP.

    from core import Session
    s = Session(preset="Client plates")          # preferences like the app loads them
    items = s.scan("D:/incoming/2026-11-30")      # same items the app shows
    s.export_csv(items, "D:/tmp/ingest.csv")       # same CSV as Export CSV
    s.publish_command("D:/tmp/ingest.csv", "myproject")   # the Traypublisher call (not run)
    results = s.check_ingest("D:/tmp/ingest.csv", "myproject")  # after a publish

Rules for this package (tests/test_core_no_qt.py checks them):
  * nothing here, and nothing it imports, may import PySide6;
  * it never writes the user's preferences, session or install files.

What is not here yet (still in the GUI): AYON auto-assign, version check / duplicate
check, conversions queue, running Traypublisher, project files. See
_claude/overnight/CHANGES.md for the plan.
"""
from core.session import Session  # noqa: F401
