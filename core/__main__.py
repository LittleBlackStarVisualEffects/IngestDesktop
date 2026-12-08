"""python -m core - IngestDesktop from the command line (no window).

  python -m core scan FOLDER [--preset NAME] [--csv OUT.csv] [--no-metadata]
  python -m core check-prefs [--preset NAME]
  python -m core publish-command CSV PROJECT [--preset NAME]

Reads the preferences like the app (config.json + your user preferences, or a preset);
never writes them.
"""
import argparse
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m core", description=__doc__.split("\n\n")[0])
    ap.add_argument("--preset", help="use this preset instead of your current preferences")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("scan", help="scan a folder and list the items (optionally write the CSV)")
    sc.add_argument("folder")
    sc.add_argument("--csv", help="write the Traypublisher CSV of the enabled items here")
    sc.add_argument("--no-metadata", action="store_true", help="skip ffprobe/oiiotool (faster)")
    sc.add_argument("--flat", action="store_true", help="do not scan subfolders")
    sub.add_parser("check-prefs", help="report preferences that can't work as they are")
    pc = sub.add_parser("publish-command", help="print the Traypublisher command for a CSV")
    pc.add_argument("csv")
    pc.add_argument("project")
    args = ap.parse_args(argv)

    from core import Session
    s = Session(preset=args.preset, log=lambda t: print(t, file=sys.stderr))
    if args.cmd == "check-prefs":
        problems = s.problems()
        for key, msg in problems:
            print(f"{key}: {msg}")
        print("OK" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0
    if args.cmd == "publish-command":
        print(" ".join(f'"{a}"' if " " in a else a for a in s.publish_command(args.csv, args.project)))
        return 0
    items = s.scan(args.folder, recursive=not args.flat, metadata=not args.no_metadata)
    for it in items:
        md = it.metadata or {}
        print(f"{it.category:22} {it.label:40} v{it.effective_version:<4} "
              f"folder={md.get('folder_name', '')} task={md.get('task_name', '')} "
              f"product={s.product_name(it)}")
        for msg in getattr(it, "check_errors", None) or []:
            print(f"    ERROR: {msg}")
        for msg in getattr(it, "check_warnings", None) or []:
            print(f"    WARNING: {msg}")
    n_err = sum(1 for it in items if getattr(it, "check_errors", None))
    n_warn = sum(1 for it in items if getattr(it, "check_warnings", None))
    print(f"{len(items)} item(s), {n_err} with check errors, {n_warn} with warnings", file=sys.stderr)
    if args.csv:
        s.export_csv(items, args.csv)
        print(f"CSV written: {args.csv}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
