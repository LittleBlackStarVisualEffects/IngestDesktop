"""One-folder build: the same as build_exe.py --onedir (kept so makeexe2.bat still works)."""
import runpy
import sys

sys.argv = [sys.argv[0], "--onedir"]
runpy.run_path("build_exe.py", run_name="__main__")
