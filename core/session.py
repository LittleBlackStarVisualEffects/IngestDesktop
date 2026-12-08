"""core.Session - see core/__init__.py."""
from logic.settings import timeout_seconds as prefs_timeout
from logic.settings import value
import os

from logic import settings as prefs_io
from logic import schema
from logic import repl
from logic.item_context import ItemContext
from logic.scan_core import ScanCore
from logic import csv_export
from logic import traypublisher
from logic.ingest_check import IngestChecker, Row, read_csv, find_columns


def _app_folder():
    from utils import app_dir
    return os.environ.get("INGESTDESKTOP_CONFIG_DIR") or app_dir


def load_preferences(folder=None, preset=None, user=True):
    """(config, install) the way the app loads them, read-only:
    defaults <- config.json <- presets/users/<USER>.json, or defaults <- presets/<preset>.json."""
    folder = folder or _app_folder()
    install, _ = prefs_io.load_install(folder)  # install.json + secrets.json, read-only
    from utils import expand_env_vars
    presets_dir = expand_env_vars(install.get("presets_folder") or "presets") or "presets"
    if not os.path.isabs(presets_dir):
        presets_dir = os.path.join(folder, presets_dir)
    config = prefs_io.defaults()
    if preset:
        data = prefs_io.read_json(os.path.join(presets_dir, f"{preset}.json"))
        if data is None:
            raise FileNotFoundError(f"Preset '{preset}' not found in {presets_dir}")
        config.update(prefs_io.preferences_only(prefs_io.flatten(data)))
    else:
        base = prefs_io.read_json(os.path.join(folder, "config.json"))
        if base:
            config.update(prefs_io.flatten(base))
        if user:
            name = os.environ.get("USERNAME") or os.environ.get("USER") or "default_user"
            data = prefs_io.read_json(os.path.join(presets_dir, "users", f"{name}.json"))
            if data:
                config.update(prefs_io.flatten(data))
    for k in list(config):
        if k in prefs_io.INSTALL_KEYS:   # per-machine values never come from preferences
            config.pop(k)
    return prefs_io.with_aliases(config), install


class Session:
    def __init__(self, config=None, install=None, preset=None, folder=None, log=None,
                 pairing_folder=None):
        """pairing_folder: where pairing.json (the remembered Unpair / Pair decisions,
        logic/pairing_store.py) is read from. Default: the app folder when the
        preferences are loaded from disk; none when `config` is given."""
        if config is None:
            config, loaded_install = load_preferences(folder, preset)
            install = loaded_install if install is None else install
            if pairing_folder is None:
                pairing_folder = folder or _app_folder()
        self.pairing_folder = pairing_folder
        self.config = config
        self.install = install or {}
        self.log = log or (lambda text: None)
        repl.set_allow_python(self.install)
        self.context = ItemContext().apply_settings(self.config, self.install)

    # -- checks --------------------------------------------------------------
    def problems(self):
        """[(key, problem)] for preferences that can't work as they are."""
        return schema.validate(self.config)

    # -- scan ------------------------------------------------------------------
    def scan(self, folder, recursive=True, metadata=True, ignore_text=""):
        """Scan a folder like the app does (sequences, pairing, tags, presets[, metadata])."""
        from utils import expand_env_vars
        c, i = self.config, self.install
        if self.pairing_folder:
            from logic import pairing_store
            pairing_store.to_config(c, pairing_store.load_for(self.pairing_folder, folder))
        result = {}
        events = {"finished": lambda items: result.setdefault("items", items),
                  "log": self.log, "status_text": self.log}
        core = ScanCore(
            folder, recursive=recursive,
            version_regex=value(c, "version_regex"), thumbnail_size=value(c, "default_thumb_size"),
            age_source=value(c, "age_source"), detect_sequences=value(c, "detect_sequences"),
            seq_thumb_frame=value(c, "seq_thumb_frame"), extensions=value(c, "extensions"),
            presets=value(c, "presets"), stills_start_frame=value(c, "stills_start_frame"),
            stills_end_frame=value(c, "stills_end_frame"), video_start_from_tc=value(c, "video_start_from_tc"),
            video_start_frame=value(c, "video_start_frame"),
            ffmpeg_path=expand_env_vars(i.get("ffmpeg_path", "ffmpeg.exe")),
            ffprobe_path=expand_env_vars(i.get("ffprobe_path", "ffprobe.exe")),
            oiiotool_path=expand_env_vars(i.get("oiiotool_path", "oiiotool.exe")),
            ocio_config=expand_env_vars(i.get("ocio_config", "")),
            stills_thumb_same=value(c, "stills_thumb_same"), thumb_suffix=value(c, "thumb_suffix"),
            thumb_format=value(c, "thumb_format"), thumb_location=value(c, "thumb_location"),
            thumb_location_path=value(c, "thumb_location_path"), timeout=prefs_timeout(c),
            default_fps=value(c, "default_fps"), use_fps_from_metadata=value(c, "use_fps_from_metadata"),
            drawing_cache_location=value(c, "drawing_cache_location"),
            drawing_cache_path=value(c, "drawing_cache_path"),
            ignore_enabled=bool(ignore_text), ignore_text=ignore_text,
            config=dict(c), pair_existing_media=value(c, "pair_existing_media"),
            events=events)
        if not metadata:
            core._fetch_metadata = lambda items: None
        core.scan()
        self.context.source_folder = folder
        items = result.get("items", [])
        self.apply_grouping(items)
        return items

    def apply_grouping(self, items):
        """Group keys, group definitions, review flags, group-review pairing and column
        inheritance - the pass the app runs before export / publish. Run it again after
        changing items (assignments, variants...), as the app does."""
        from logic.grouping_engine import apply_grouping
        return apply_grouping(items, self.config, self.context)

    # -- tokens / CSV ------------------------------------------------------------
    def expand(self, template, item):
        return self.context.expand_tokens(template, item)

    def product_name(self, item):
        return self.context.product_name(item)

    def csv_columns(self):
        return csv_export.parse_columns(value(self.config, "csv_columns"))

    def csv_rows(self, items, only_enabled=True):
        items = [it for it in items if it.is_tagged] if only_enabled else list(items)
        return csv_export.rows(items, self.csv_columns(), self.expand)

    def export_csv(self, items, path, only_enabled=True):
        items = [it for it in items if it.is_tagged] if only_enabled else list(items)
        csv_export.write_csv(path, items, self.csv_columns(), self.expand,
                             value(self.config, "csv_delimiter"), value(self.config, "csv_quotechar"))
        return path

    # -- publish ------------------------------------------------------------------
    def publish_command(self, csv_path, project):
        """The Traypublisher command line for a CSV (a list). Running it is up to the caller."""
        return traypublisher.build_command(csv_path, project, self.config, self.install)

    def check_ingest(self, csv_path, project, api=None, set_statuses=False):
        """Ingest Check of a published CSV: one status per row ("OK" / "Failed: ...").
        Statuses in AYON are only changed with set_statuses=True."""
        if api is None:
            import ayon_api as api
        headers, rows = read_csv(csv_path, value(self.config, "csv_delimiter"),
                                 value(self.config, "csv_quotechar"))
        cols = find_columns(headers)

        def cell(row, key):
            i = cols[key]
            return row[i] if 0 <= i < len(row) else ""

        check_rows = []
        for r in rows:
            repre = cell(r, "representation") or os.path.splitext(cell(r, "file_path"))[1].lstrip(".").lower()
            check_rows.append(Row(cell(r, "ayon_path"), cell(r, "product_name"), cell(r, "version"),
                                  repre, cell(r, "task")))
        settings = dict(self.config)
        if not set_statuses:
            for k in ("set_version_status_after_check", "set_product_status_after_check",
                      "set_task_status_after_check", "set_neighbour_status_after_check"):
                settings[k] = False
        return IngestChecker(api, project, settings, log=lambda lvl, t: self.log(t)).check(check_rows)
