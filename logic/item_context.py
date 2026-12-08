"""The settings an item's tokens and paths are worked out with - without Qt.

`ItemContext` is what logic/tokens.py calls "settings": product name template,
camelCase, fps rules, thumbnail location, tool paths. The Qt table model
(logic/image_model.ImageTableModel) inherits it, and core.Session / the CLI use
it directly, so a CSV written without the GUI has the same values as the
spreadsheet.
"""
import os
from logic.settings import value

from logic import tokens
from logic import paths as item_paths


ITEM_INFO_KEYS = ("item_info_stills", "item_info_sequences", "item_info_videos",
                  "item_info_other", "item_info_ayon")


def item_info_key(item):
    """Which Item Info preference an item uses: its category tab (or AYON Items)."""
    cat = (getattr(item, "category", "") or "").lower()
    if getattr(item, "is_ayon_item", False) or cat == "ayon":
        return "item_info_ayon"
    if "sequence" in cat:
        return "item_info_sequences"
    if "still" in cat:
        return "item_info_stills"
    if "video" in cat:
        return "item_info_videos"
    return "item_info_other"



def review_cmd_template(cmd_template, preset_data=None, thumb_format=".jpg"):
    """A review command writes to the preset's review location: its {prefs_review_path}
    becomes {review_target_path} (an existing paired review is never overwritten).

    With the preset's thumbnail "Use Super-preset" on, the review run's thumbnail goes to
    the thumbnail path from Preferences too: a super-preset with a Thumbnail area carries a
    bare -ot, which next to -o would write the thumbnail next to the review movie. The added
    -ot (last on the line, so it wins) sends it to {thumb_target_path} instead."""
    cmd = (cmd_template or "").replace("{prefs_review_path}", "{review_target_path}")
    if preset_data:
        from logic import vfx_transcode as vt
        if vt.preset_thumbnail_command(preset_data, thumb_format):
            cmd += f' -ot "{{thumb_target_path}}" -thumbnail_format {vt.thumb_format_arg(thumb_format)}'
    return cmd

class ItemContext:
    # defaults = logic/schema.py defaults; apply_settings() sets the real values
    product_name_template = "{label}"
    product_name_camel = True
    stills_thumb_same = True
    high_res_size = 512
    thumb_quality = 80
    default_fps = 25.0
    use_fps_from_metadata = True
    source_folder = ""
    thumb_location = "Relative to Source Folder"
    thumb_location_path = "_thumbs"
    thumb_suffix = "_thumbnail"
    thumb_format = ".jpg"
    ffmpeg_path = "ffmpeg.exe"
    ffprobe_path = "ffprobe.exe"
    oiiotool_path = "oiiotool.exe"
    vfxtranscode = ""
    ocio_config = ""
    item_info_templates = {}  # item_info_<category> -> template (Category tabs)
    item_info_tooltip = False  # Preferences > GUI > Item Info Tooltip

    def item_info(self, item):
        """The item's Item Info text (tooltip / canvas Info), '' if its category has none."""
        template = (self.item_info_templates or {}).get(item_info_key(item), "")
        return self.expand_tokens(template, item) if template else ""

    def apply_settings(self, config, install=None):
        """Take the values from the preferences (flat dict) and install.json."""
        from utils import expand_env_vars
        c, i = config or {}, install or {}
        self.product_name_template = value(c, "product_name")
        self.item_info_templates = {k: c.get(k, "") for k in ITEM_INFO_KEYS}
        self.item_info_tooltip = bool(value(c, "item_info_tooltip"))
        self.product_name_camel = value(c, "product_name_camel")
        self.stills_thumb_same = value(c, "stills_thumb_same")
        self.high_res_size = value(c, "thumb_size")
        self.thumb_quality = value(c, "thumb_quality")
        self.default_fps = value(c, "default_fps")
        self.use_fps_from_metadata = value(c, "use_fps_from_metadata")
        self.thumb_location = value(c, "thumb_location")
        self.thumb_location_path = value(c, "thumb_location_path")
        self.thumb_suffix = value(c, "thumb_suffix")
        self.thumb_format = value(c, "thumb_format")
        self.ffmpeg_path = expand_env_vars(i.get("ffmpeg_path", "ffmpeg.exe"))
        self.ffprobe_path = expand_env_vars(i.get("ffprobe_path", "ffprobe.exe"))
        self.oiiotool_path = expand_env_vars(i.get("oiiotool_path", "oiiotool.exe"))
        vfx = expand_env_vars(i.get("vfxtranscode", ""))
        self.vfxtranscode = os.path.abspath(vfx).replace("\\", "/") if vfx else ""
        ocio = expand_env_vars(i.get("ocio_config", ""))
        self.ocio_config = os.path.abspath(ocio).replace("\\", "/") if ocio else ""
        return self

    # -- what tokens.py asks for ---------------------------------------------
    @property
    def app_dir(self):
        from utils import app_dir
        return app_dir

    def prefs_thumb_path(self, item):
        return self._get_prefs_thumb_path(item)

    def prefs_review_path(self, item):
        return self._get_prefs_review_path(item)

    def thumb_target_path(self, item):
        """The thumbnail path from Preferences, never a paired thumbnail file (a review run's
        own thumbnail must not overwrite one)."""
        return item_paths.thumb_path(item.file_path, item.is_sequence, self.source_folder,
                                     self.thumb_location, self.thumb_location_path,
                                     self.thumb_suffix, self.thumb_format)

    def review_target_path(self, item):
        """Where a review conversion writes: always the preset's Review Loc / Rev. Path /
        Rev. Suffix / Rev. Format - never over an existing paired or group review movie."""
        return item_paths.review_path(item.file_path, item.is_sequence, self.source_folder,
                                      item.preset_data)

    def product_name(self, item):
        """Final product name (template + CamelCase from Preferences)."""
        return tokens.expand("{product_name}", item, self)

    def variant_value(self, item):
        """Variant with tokens such as {label} or {variant_parsed} filled in."""
        return tokens.expand("{variant}", item, self)

    def expand_tokens(self, text, item):
        """Public wrapper for token expansion."""
        return self._expand_string(text, item)

    def _expand_string(self, text, item, use_global_camel=False):
        """Expand tokens. use_global_camel=True applies the product-name CamelCase rule;
        otherwise no CamelCase is applied (commands, paths, CSV cells, tooltips)."""
        if not text:
            return ""
        if text == self.product_name_template:
            return self.product_name(item)
        camel = bool(self.product_name_camel) if use_global_camel else False
        return tokens.expand(text, item, self, camel=camel)

    def _get_prefs_thumb_path(self, item):
        """Thumbnail path: an existing thumbnail paired during the scan, else the
        path from preferences (rules shared with the scanner: logic/paths.py)."""
        paired = (item.metadata or {}).get("paired_thumbnail")
        if paired and os.path.isfile(paired):
            return paired
        return item_paths.thumb_path(item.file_path, item.is_sequence, self.source_folder,
                                     self.thumb_location, self.thumb_location_path,
                                     self.thumb_suffix, self.thumb_format)

    def _get_prefs_review_path(self, item):
        """Review path: the paired/found review if it exists, else the preset's target path."""
        rev_fp = getattr(item, "review_file_path", None)
        if rev_fp and os.path.exists(rev_fp):
            return rev_fp
        return item_paths.review_path(item.file_path, item.is_sequence, self.source_folder,
                                      item.preset_data)
