"""Every preference in one table: section, type, default, label, help and level.

This is the single description of the settings (review item R1). From it come
  * the defaults (logic/settings.py PREFERENCES is built from SCHEMA),
  * the Preferences tooltips (gui/tooltips.py takes the help texts from here),
  * validation (validate(): bad regex, value out of range, unknown choice),
  * docs/preferences.md (python -m logic.schema > docs/preferences.md).

Levels say who the setting is for, so a simpler Preferences view can hide the rest:
  basic     - artists set it (project, statuses, folders, what runs after a scan)
  advanced  - power users (parsing, pairing, thumbnails, AYON items, GUI details)
  studio    - pipeline TD (commands, CSV columns, grouping, tool paths, farm)

Section "Install" = per-machine values stored in install.json, never in presets.
No Qt here.
"""
import re

# Default thumbnail commands (also importable from logic.settings)
_THUMB_SCALE = r"scale=if(gte(iw\,ih)\,min({prefs_highres_thumb_size}\,iw)\,-4):if(lt(iw\,ih)\,min({prefs_highres_thumb_size}\,ih)\,-4)"
DEFAULT_CMD_STILLS = '{ffmpeg} -i "{filename}" -vf "' + _THUMB_SCALE + '" -q:v {thumb_qscale} -y "{prefs_thumb_path}"'
DEFAULT_CMD_VIDEOS = ('{ffmpeg} -ss {metadata.thumbnail_time} -i "{filename}" -vframes 1 -vf "'
                      + _THUMB_SCALE + '" -q:v {thumb_qscale} -y "{prefs_thumb_path}"')
DEFAULT_CMD_SEQUENCES = '{ffmpeg} -i "{metadata.seq_thumbnail_path}" -vf "' + _THUMB_SCALE + '" -q:v {thumb_qscale} -y "{prefs_thumb_path}"'

TOKENS_HINT = "Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value."
ENV_HINT = '${VARIABLE} is replaced by the environment variable, e.g. ${USERNAME}.'
REGEX_HINT = ('Repl: optional result built from the regex groups, e.g. \\1_\\2 or {1}/{2}, with filters: '
              '{1|upper}, {2|add:1000}, {1|pad:3}, {1|replace:a:b}, {1|slice:0:3}, {1|default:x} '
              '(also lower, title, capitalize, strip, int). Empty = the first group (or the whole match). '
              'Python (lambda m: ...) runs only where install.json allows it.')
PARSE_HINT = "Which text the regex runs on:\nFile Name Only - just the file name\nPath Only - the folder path without the file name\nFull Path - folder path + file name\nFolder +N - the Nth folder below the Source Folder (+1 = first subfolder)\nFolder -N - the Nth folder counted up from the file (-1 = the file's own folder)"
CAPS_HINT = 'How the parsed text is written: Keep Original, all lowercase, ALL UPPERCASE, PascalCase or snake_case.'
BROWSE = 'Pick the location in a file dialog instead of typing it.'


class Pref:
    __slots__ = ("key", "section", "kind", "default", "label", "help", "choices", "range", "level", "widget")

    def __init__(self, key, section, kind, default, label="", help="", choices=None, range=None,
                 level="advanced", widget=None):
        self.key, self.section, self.kind, self.default = key, section, kind, default
        self.label, self.help, self.choices, self.range = label, help, choices, range
        self.level, self.widget = level, widget

    def __repr__(self):
        return f"Pref({self.key!r}, {self.section!r}, {self.kind!r})"


# kind: bool int float text multiline template template_multiline regex choice list dict
# widget: attribute name of the control in gui/prefs_dialog.py (tooltips are matched by it)
SCHEMA = [
    # ------------------------------------------------------------------ General
    Pref('default_scan_folder', 'General', 'text', '',
         label='Default Scan Folder', help='Folder scanned when the app starts (if no last session is loaded). ' + ENV_HINT, level='basic', widget='default_scan_folder'),
    Pref('age_source', 'General', 'choice', 'Modification Date',
         label='Age Calculation Source', help='Which file date the Age filter uses.', choices=['Modification Date', 'Creation Date'], level='basic', widget='age_source'),
    Pref('detect_sequences', 'General', 'bool', True,
         label='Sequence Detection', help='Group numbered images (shot.1001.exr, shot.1002.exr...) into one sequence item.', level='basic', widget='detect_sequences'),
    Pref('version_collision', 'General', 'choice', 'fail',
         label='Version Collision', help='When a version already exists in AYON: fail = refuse to publish it and mark it orange in the spreadsheet; lowest = change it to the lowest version that is still free.', choices=['fail', 'lowest'], level='basic', widget='ver_collision_fail'),
    Pref('create_ingest_report', 'General', 'bool', True,
         label='Create Ingest Report', help='After publishing, create a PDF report of what was ingested, in the Ingest Log Folder. A row is never split over two pages.', level='basic', widget='create_ingest_report'),
    Pref('report_show_times', 'General', 'bool', True,
         label='Report: Local and Client Times', help='Show the local time (offset A) and the client time (offset B) at the top of the Ingest Report.', level='advanced', widget='report_show_times'),
    Pref('report_check_messages', 'General', 'bool', True,
         label='Report: Check Messages', help='For rows with a failed Error or Warning check, write the check messages in red / orange under the row, just above the row divider.', level='advanced', widget='report_check_messages'),
    Pref('report_page_size', 'General', 'choice', 'A4',
         label='Report: Page Size', help='A4, Letter, or Continuous (one long page as tall as the report; its width follows the A4 orientation below).', choices=['A4', 'Letter', 'Continuous'], level='advanced', widget='report_page_size'),
    Pref('report_orientation', 'General', 'choice', 'Landscape',
         label='Report: Orientation', help='Landscape or Portrait pages. For Continuous, this sets the page width (A4 landscape or portrait width).', choices=['Landscape', 'Portrait'], level='advanced', widget='report_orientation'),
    Pref('timezone_offset_a', 'General', 'text', '+00:00',
         label='Timezone Offset A', help='Your UTC offset (e.g. +01:00), shown in the Ingest Report.', level='advanced', widget='timezone_offset_a'),
    Pref('timezone_offset_b', 'General', 'text', '+00:00',
         label='Timezone Offset B', help="The client's UTC offset (e.g. -08:00), shown in the Ingest Report.", level='advanced', widget='timezone_offset_b'),
    Pref('play_sounds', 'General', 'bool', False,
         label='Sounds', help='Play a system sound when confirmation dialogs appear (settings saved, preset saved, export, ingest finished). Off also silences the Windows beep when you click outside an open dialog.', level='basic', widget='play_sounds'),
    # ------------------------------------------------------------------ AYON
    Pref('ayon_project', 'AYON', 'text', '',
         label='AYON Project', help='Default AYON project.', level='basic', widget='ayon_project_name'),
    Pref('product_name', 'AYON', 'template', '{label}',
         label='Product Name Template', help='Template of the AYON product name, e.g. {label} or {product_type}{variant}. ' + TOKENS_HINT, level='advanced', widget='product_name'),
    Pref('product_name_camel', 'AYON', 'bool', True,
         label='Product Name camelCase', help='camelCase the product name: every token after the first starts with a capital letter (plate + Main -> plateMain).', level='advanced', widget='product_name_camel'),
    Pref('duplicate_identity', 'AYON', 'template', '{ayon_path_val}{prod_name}{variant}{item.version}',
         label='Duplicate Identity', help='Template that identifies where an item is published. Two enabled items with the same result are duplicates. ' + TOKENS_HINT, level='studio', widget='duplicate_identity'),
    Pref('ayon_csv_ingest_folder', 'AYON', 'text', '/edit/csvingest',
         label='CSV Ingest Folder', help='AYON folder used by the Traypublisher CSV ingest. It must exist in the project.', level='studio', widget='csv_ingest_folder'),
    Pref('ayon_csv_ingest_task', 'AYON', 'text', 'csvingest',
         label='CSV Ingest Task', help='Task in that folder used by the CSV ingest. It must exist.', level='studio', widget='csv_ingest_task'),
    Pref('ayon_csv_preset', 'AYON', 'text', 'Default',
         label='CSV Preset', help='Name of the CSV ingest preset in the AYON project settings.', level='studio', widget='csv_preset'),
    Pref('ayon_ignore_validators', 'AYON', 'bool', True,
         label='Ignore Validators', help='Publish even when Traypublisher validators (e.g. frame range) complain.', level='studio', widget='ignore_validators'),
    Pref('publish_skip_check_errors', 'AYON', 'bool', True,
         label='Do not publish rows with error', help="Items whose preset checks failed with Error (red rows) are left out of the publish and the exported CSV. Off: they are published anyway (the log still lists the errors).", level='basic', widget='publish_skip_check_errors'),
    Pref('publish_skip_check_warnings', 'AYON', 'bool', False,
         label='Do not publish rows with warning', help="Items whose preset checks failed with Warning (orange rows) are left out of the publish and the exported CSV too.", level='basic', widget='publish_skip_check_warnings'),
    Pref('ayon_ingest_check', 'AYON', 'bool', True,
         label='Ingest Check', help='After publishing, check in AYON that the versions really exist; items get a green (ok) or red (failed) mark.', level='basic', widget='ingest_check'),
    Pref('get_ayon_thumbnails', 'AYON', 'bool', True,
         label='get AYON Thumbnails', help='Download AYON thumbnails for the tree and AYON items.', level='advanced', widget='get_ayon_thumbnails'),
    Pref('ayon_version_status', 'AYON', 'text', 'Pending Review',
         label='Ingested Version Status', help='Status given to the published versions (e.g. Pending Review).', level='basic', widget='ayon_version_status'),
    Pref('set_version_status_after_check', 'AYON', 'bool', True,
         label='Set version status after Ingest Check', help='After the Ingest Check, set the versions to the status above.', level='basic', widget='set_version_status_after_check'),
    Pref('set_product_status_after_check', 'AYON', 'bool', True,
         label='Set Product Status after Ingest Check', help='After the Ingest Check, set the products to the same status.', level='basic', widget='set_product_status_after_check'),
    Pref('set_task_status_after_check', 'AYON', 'bool', True,
         label='Set Task Status after Ingest Check', help='After the Ingest Check, set the tasks to the same status.', level='basic', widget='set_task_status_after_check'),
    Pref('set_neighbour_status_after_check', 'AYON', 'bool', False,
         label='Set Neighbour Task Status after Ingest Check', help='After the Ingest Check, set the status of another task in the same folder (e.g. let comp know new plates arrived).', level='basic', widget='set_neighbour_status_after_check'),
    Pref('neighbour_task_name', 'AYON', 'text', 'comp',
         label='Neighbour Task Name', help='Name of the neighbour task, e.g. comp.', level='basic', widget='neighbour_task_name'),
    Pref('neighbour_task_status', 'AYON', 'text', 'Ready to start',
         label='Neighbour Task Status', help='Status for the neighbour task, e.g. Ready to start.', level='basic', widget='neighbour_task_status'),
    # ------------------------------------------------------------------ AYON Items
    Pref('ayon_item_task_type_priority', 'AYON Items', 'text', 'Compositing Editing',
         label='Task Type Priority', help='When pulling AYON items into the view: task types to prefer, in order (space separated).', level='advanced', widget='ayon_item_task_type_priority'),
    Pref('ayon_item_task_name_priority', 'AYON Items', 'text', 'comp',
         label='Task Name Priority', help='Task names to prefer, in order (space separated).', level='advanced', widget='ayon_item_task_name_priority'),
    Pref('ayon_item_product_type_priority', 'AYON Items', 'text', 'review render plate',
         label='Product Type Priority', help='Product types to prefer, in order (space separated).', level='advanced', widget='ayon_item_product_type_priority'),
    Pref('ayon_item_product_name_priority', 'AYON Items', 'text', 'main',
         label='Product Name Priority', help='Product names to prefer, in order (space separated).', level='advanced', widget='ayon_item_product_name_priority'),
    Pref('ayon_item_product_version', 'AYON Items', 'choice', 'Max Version',
         label='Product Version', help='Which version to take: the highest, the lowest, the highest with the status below (else the highest), or only one with that status.', choices=['Max Version', 'Min Version', 'by Status or Max', 'by Status Only'], level='advanced', widget='ayon_item_product_version'),
    Pref('ayon_item_product_version_status', 'AYON Items', 'text', '',
         label='Product Version Status', help="Status used by the 'by Status' version modes.", level='advanced', widget='ayon_item_product_version_status'),
    Pref('ayon_item_repre_priority_extension', 'AYON Items', 'text', 'mp4 mov png',
         label='Repre Priority by Extension', help='Representations to prefer, by extension, in order (e.g. mp4 mov png).', level='advanced', widget='ayon_item_repre_priority_extension'),
    Pref('ayon_item_label', 'AYON Items', 'template', '{folder_name}/{task_name}/{product_name} v{version}',
         label='AYON item label', help='Label of an AYON item in the view. ' + TOKENS_HINT, level='advanced', widget='ayon_item_label'),
    Pref('item_info_ayon', 'AYON Items', 'multiline', '',
         label='Item Info (Tooltip)', help='Text of the hover info of AYON items. ' + TOKENS_HINT, level='advanced', widget='item_info_ayon'),
    # ------------------------------------------------------------------ Auto-Assign
    Pref('version_parse', 'Auto-Assign', 'choice', 'File Name Only',
         label='Version Parse', help=PARSE_HINT, level='advanced', widget='version_parse'),
    Pref('version_regex', 'Auto-Assign', 'regex', '([._]v|v)(\\d+)',
         label='Version Regex', help='Regex that finds the version; the last group is the number. Example: ([._]v|v)(\\d+)', level='advanced', widget='version_regex'),
    Pref('version_repl', 'Auto-Assign', 'text', '',
         label='Version Repl', help=REGEX_HINT, level='advanced', widget='version_repl'),
    Pref('folder_parse', 'Auto-Assign', 'choice', 'File Name Only',
         label='Folder Parse', help=PARSE_HINT, level='advanced', widget='folder_parse'),
    Pref('folder_regex', 'Auto-Assign', 'regex', '^([^_]*_[^_]*)_.*$',
         label='Folder Regex {folder_name}', help="Regex that finds the AYON folder (shot/asset) name -> {folder_name}. Example: ^([^_]*_[^_]*)_.*$ takes 'sq010_sh020' from sq010_sh020_comp_v001.exr", level='advanced', widget='folder_regex'),
    Pref('folder_repl', 'Auto-Assign', 'text', '',
         label='Folder Repl', help=REGEX_HINT, level='advanced', widget='folder_repl'),
    Pref('folder_capitalization', 'Auto-Assign', 'choice', 'Keep Original',
         label='Folder Capitalization', help=CAPS_HINT, choices=['Keep Original', 'All Lowercase', 'All Uppercase', 'Pascal Case', 'Snake Case'], level='advanced', widget='folder_capitalization'),
    Pref('task_parse', 'Auto-Assign', 'choice', 'File Name Only',
         label='Task Parse', help=PARSE_HINT, level='advanced', widget='task_parse'),
    Pref('task_regex', 'Auto-Assign', 'regex', '^[^_]*_[^_]*_([^_]*).*$',
         label='Task Regex {task_name}', help='Regex that finds the task name -> {task_name}.', level='advanced', widget='task_regex'),
    Pref('task_repl', 'Auto-Assign', 'text', '',
         label='Task Repl', help=REGEX_HINT, level='advanced', widget='task_repl'),
    Pref('task_capitalization', 'Auto-Assign', 'choice', 'Keep Original',
         label='Task Capitalization', help=CAPS_HINT, choices=['Keep Original', 'All Lowercase', 'All Uppercase', 'Pascal Case', 'Snake Case'], level='advanced', widget='task_capitalization'),
    Pref('fixed_task_name_enabled', 'Auto-Assign', 'bool', False,
         label='Fixed Task Name', help='Always use the task name on the right instead of parsing it.', level='basic', widget='fixed_task_name_enabled'),
    Pref('fixed_task_name', 'Auto-Assign', 'text', '',
         label='Fixed Task Name', help="Task name used for every item when 'Fixed Task Name' is on.", level='basic', widget='fixed_task_name'),
    Pref('variant_parse', 'Auto-Assign', 'choice', 'File Name Only',
         label='Variant Parse', help=PARSE_HINT, level='advanced', widget='variant_parse'),
    Pref('variant_regex', 'Auto-Assign', 'regex', '^[^_]*_[^_]*_[^_]*_([^_]*).*$',
         label='Variant Regex {variant_parsed}', help='Regex that finds the variant -> {variant_parsed}.', level='advanced', widget='variant_regex'),
    Pref('variant_repl', 'Auto-Assign', 'text', '',
         label='Variant Repl', help=REGEX_HINT, level='advanced', widget='variant_repl'),
    Pref('variant_capitalization', 'Auto-Assign', 'choice', 'Keep Original',
         label='Variant Capitalization', help=CAPS_HINT, choices=['Keep Original', 'All Lowercase', 'All Uppercase', 'Pascal Case', 'Snake Case'], level='advanced', widget='variant_capitalization'),
    Pref('sequence_parse', 'Auto-Assign', 'choice', 'File Name Only',
         label='Sequence Parse', help=PARSE_HINT, level='advanced', widget='sequence_parse'),
    Pref('sequence_regex', 'Auto-Assign', 'regex', '^[^_]*_([^_]*)_[^_]*.*$',
         label='Sequence Regex {sequence}', help='Regex that finds the sequence -> {sequence}.', level='advanced', widget='sequence_regex'),
    Pref('sequence_repl', 'Auto-Assign', 'text', '',
         label='Sequence Repl', help=REGEX_HINT, level='advanced', widget='sequence_repl'),
    Pref('sequence_capitalization', 'Auto-Assign', 'choice', 'Keep Original',
         label='Sequence Capitalization', help=CAPS_HINT, choices=['Keep Original', 'All Lowercase', 'All Uppercase', 'Pascal Case', 'Snake Case'], level='advanced', widget='sequence_capitalization'),
    Pref('episode_parse', 'Auto-Assign', 'choice', 'File Name Only',
         label='Episode Parse', help=PARSE_HINT, level='advanced', widget='episode_parse'),
    Pref('episode_regex', 'Auto-Assign', 'regex', '^[^_]*_([^_]*)_[^_]*.*$',
         label='Episode Regex {episode}', help='Regex that finds the episode -> {episode}.', level='advanced', widget='episode_regex'),
    Pref('episode_repl', 'Auto-Assign', 'text', '',
         label='Episode Repl', help=REGEX_HINT, level='advanced', widget='episode_repl'),
    Pref('episode_capitalization', 'Auto-Assign', 'choice', 'Keep Original',
         label='Episode Capitalization', help=CAPS_HINT, choices=['Keep Original', 'All Lowercase', 'All Uppercase', 'Pascal Case', 'Snake Case'], level='advanced', widget='episode_capitalization'),
    Pref('auto_assign_multi_match', 'Auto-Assign', 'bool', False,
         label='Assign first match if more than one leaf folder name matches', help='If the parsed name matches more than one AYON folder, take the first one instead of leaving the item unassigned.', level='advanced', widget='auto_assign_multi_match'),
    Pref('auto_assign_fallback_task', 'Auto-Assign', 'bool', False,
         label='Assign first task if folder match is found, but task match is not', help="If the folder is found but the task is not, assign the folder's first task instead of leaving the item unassigned.", level='advanced', widget='auto_assign_fallback_task'),
    Pref('auto_assign_fuzzy', 'Auto-Assign', 'choice', 'Ask',
         label='Guess Matching', help="What the AYON panel's Guess Assign button does with names that have no exact AYON match (vendor spellings like SH010 for sh0010, 010_0020 for sq010/sh0020). The Assign button never matches fuzzily.\nAsk - show the closest AYON folders and tasks in a popup to confirm\nAuto + Ask - assign clear winners (score above the threshold, well ahead of the runner-up) and ask about the rest.", choices=['Ask', 'Auto + Ask'], level='basic', widget='auto_assign_fuzzy'),
    Pref('auto_assign_fuzzy_threshold', 'Auto-Assign', 'float', 0.9,
         label='Guess Auto Threshold', help='Score (0.5 - 1.0) a guessed match needs to be assigned without asking in Auto + Ask mode. Case, leading zeros and separators alone give 0.97; the same numbers with different letters give 0.9.', range=(0.5, 1.0), level='advanced', widget='auto_assign_fuzzy_threshold'),
    # Guess AYON Folder, Task, Variant window (gui/fuzzy_assign_dialog.py): the rules last used
    Pref('guess_folder_on', 'Auto-Assign', 'bool', True, label='Guess: Folder', help='Guess the AYON folder (set in the Guess window).', level='advanced'),
    Pref('guess_folder_source', 'Auto-Assign', 'choice', 'label', label='Guess: Folder From', help="Where the folder name is looked for: file name, label, path or the Auto-Assign rules. Empty: the Auto-Assign rules when the active preset's name starts with the AYON project name, else the label.", choices=['', 'file', 'label', 'path', 'rules'], level='advanced'),
    Pref('guess_folder_groups', 'Auto-Assign', 'text', '1 2', label='Guess: Parts', help='Which parts of the text to use (1 = first, -1 = last, space separated). Empty: try every part.', level='advanced'),
    Pref('guess_variant_groups', 'Auto-Assign', 'text', '', label='Guess: Variant Parts', help="With Variant From = parsed: which parts of the folder's text make the variant (1 = first, -1 = last, space separated). Empty: the item's parsed variant.", level='advanced'),
    Pref('guess_variant_value', 'Auto-Assign', 'text', '', label='Guess: Variant User Value', help="With Variant From = user: the variant every guessed item gets. Empty: each item's own Variant User.", level='advanced'),
    Pref('guess_include_path', 'Auto-Assign', 'text', '/shots', label='Guess: Only Under', help="Guess only folders under this AYON path, e.g. /assets/props (the leading slash is added if missing). Empty: the whole project.", level='advanced'),
    Pref('guess_exclude_paths', 'Auto-Assign', 'text', '', label='Guess: Skip', help='Never guess folders under these AYON paths, space separated, e.g. /edit /assets.', level='advanced'),
    Pref('guess_task_on', 'Auto-Assign', 'bool', True, label='Guess: Task', help='Prefer the listed tasks.', level='advanced'),
    Pref('guess_task_mode', 'Auto-Assign', 'choice', 'name', label='Guess: Task By', help='Match the wanted tasks against the task type or the task name.', choices=['type', 'name'], level='advanced'),
    Pref('guess_task_values', 'Auto-Assign', 'text', '', label='Guess: Wanted Tasks', help='Space separated, case-insensitive.', level='advanced'),
    Pref('guess_variant_on', 'Auto-Assign', 'bool', True, label='Guess: Variant', help='Set the variant too.', level='advanced'),
    Pref('guess_variant_mode', 'Auto-Assign', 'choice', 'parsed', label='Guess: Variant From', help='parsed, user (Variant User) or pick (closest variant already published under the AYON task).', choices=['parsed', 'user', 'pick'], level='advanced'),
    # ------------------------------------------------------------------ CSV
    Pref('csv_delimiter', 'CSV', 'text', ',',
         label='CSV Delimiter', help='Character between the CSV columns, usually a comma.', level='studio', widget='csv_delimiter'),
    Pref('csv_quotechar', 'CSV', 'text', '"',
         label='CSV Quote Character', help='Character around values that contain the delimiter, usually ".', level='studio', widget='csv_quotechar'),
    Pref('csv_columns', 'CSV', 'template_multiline', 'File Path={file_path}\nAYON Path={ayon_path}\nProduct Name={product_name}\nVariant={variant}\nVersion={version}',
         label='CSV Columns', help='One column per line: Header=Value. The value is a template, e.g. Version={version}. ' + TOKENS_HINT, level='studio', widget='csv_columns'),
    # ------------------------------------------------------------------ Conversions
    Pref('run_thumb_after_scan', 'Conversions', 'bool', False,
         label='Run thumbnail conversion after scan', help='Start creating thumbnails as soon as a scan finishes.', level='basic', widget='run_thumb_after_scan'),
    Pref('run_review_after_scan', 'Conversions', 'bool', False,
         label='Run review conversion after scan', help='Start creating review movies as soon as a scan finishes.', level='basic', widget='run_review_after_scan'),
    Pref('skip_existing_thumbs', 'Conversions', 'bool', True,
         label='Skip Existing Thumbnails', help="Don't create a thumbnail when its file already exists.", level='basic', widget='skip_existing_thumbs'),
    Pref('skip_existing_reviews', 'Conversions', 'bool', True,
         label='Skip Existing Reviews', help="Don't create a review when its file already exists.", level='basic', widget='skip_existing_reviews'),
    Pref('default_fps', 'Conversions', 'float', 25.0,
         label='Default FPS', help='Frame rate used when a file has none (or metadata is not used).', range=(0.001, 1000.0), level='advanced', widget='default_fps'),
    Pref('use_fps_from_metadata', 'Conversions', 'bool', True,
         label='Use FPS from metadata', help="Read the frame rate from the file's metadata when available.", level='advanced', widget='use_fps_from_metadata'),
    Pref('seq_thumb_frame', 'Conversions', 'choice', 'Middle',
         label='Sequence Thumbnail Frame', help='Which frame of a sequence becomes its thumbnail.', choices=['First', 'Second', 'Middle'], level='advanced', widget='seq_thumb_frame'),
    Pref('thumb_size', 'Conversions', 'int', 512,
         label='High-Res Thumbnail Size', help='Size of the created thumbnails. Token: {prefs_highres_thumb_size}', range=(128, 2048), level='advanced', widget='high_res_size'),
    Pref('thumb_location', 'Conversions', 'choice', 'Relative to Source Folder',
         label='Thumbnail Location', help='Where thumbnails are written: next to the file, in a folder relative to the Source Folder, or in a custom folder.', choices=['Same as File', 'Relative to Source Folder', 'Custom'], level='advanced', widget='thumb_location'),
    Pref('thumb_location_path', 'Conversions', 'text', '_thumbs',
         label='Thumbnail Path', help='Folder name (relative) or full path (custom) for thumbnails. Together with suffix and format it forms {prefs_thumb_path}.', level='advanced', widget='thumb_location_path'),
    Pref('thumb_suffix', 'Conversions', 'text', '_thumbnail',
         label='Thumbnail Suffix', help='Added to the file name of the thumbnail (shot_v001_thumbnail.jpg).', level='advanced', widget='thumb_suffix'),
    Pref('thumb_format', 'Conversions', 'choice', '.jpg',
         label='Thumbnail File Format', help='File format of the thumbnails.', choices=['.jpg', '.png'], level='advanced', widget='thumb_format'),
    Pref('thumb_quality', 'Conversions', 'int', 80,
         label='Thumbnail Quality', help='JPG quality of the thumbnails (higher = better, bigger). Used by the thumbnail commands through {thumb_qscale} (ffmpeg -q:v, 2-31) or {thumb_quality} (0-100).', range=(0, 100), level='advanced', widget='thumb_quality'),
    Pref('cmd_stills', 'Conversions', 'template_multiline', DEFAULT_CMD_STILLS,
         label='Stills: Thumbnail Command', help='Command that creates the thumbnail of a still. Category presets can override it. ' + TOKENS_HINT, level='studio', widget='cmd_stills'),
    Pref('cmd_videos', 'Conversions', 'template_multiline', DEFAULT_CMD_VIDEOS,
         label='Videos: Thumbnail Command', help='Command that creates the thumbnail of a video. ' + TOKENS_HINT, level='studio', widget='cmd_videos'),
    Pref('cmd_sequences', 'Conversions', 'template_multiline', DEFAULT_CMD_SEQUENCES,
         label='Sequences: Thumbnail Command', help='Command that creates the thumbnail of a sequence. ' + TOKENS_HINT, level='studio', widget='cmd_sequences'),
    Pref('deadline_poll_enabled', 'Conversions', 'bool', True,
         label='Check the farm', help='While reviews are on Deadline, check every few seconds whether they are done: a review file that exists and stopped growing is Done, a job Deadline reports as Failed is Failed. The views refresh by themselves.', level='advanced', widget='deadline_poll_enabled'),
    Pref('deadline_publish_farm_check', 'Conversions', 'bool', True,
         label='Ingest Check on the farm', help="Publish Ayon Deadline: add a last job to the batch that runs the Ingest Check, sets the AYON statuses and writes the PDF report when the publish jobs have finished - so IngestDesktop can be closed after submitting. Off: IngestDesktop checks when the batch has finished (it must stay open).", level='advanced', widget='deadline_publish_farm_check'),
    Pref('deadline_poll_seconds', 'Conversions', 'int', 30,
         label='Check every (seconds)', help='How often the farm is checked while reviews are on Deadline.', range=(5, 3600), level='advanced', widget='deadline_poll_seconds'),
    Pref('rescan_after_conversions', 'Conversions', 'bool', True,
         label='Rescan after conversions', help='When the Conversion Queue has made new reviews, rescan the source folder (as Rescan does), so the new review movies are paired with their footage and shown.', level='advanced', widget='rescan_after_conversions'),
    Pref('timeout_enabled', 'Conversions', 'bool', True,
         label='Timeout', help='Cancel a conversion (and a metadata read) that runs longer than Timeout seconds. Off: no limit.', level='studio', widget='timeout_enabled'),
    Pref('timeout_seconds', 'Conversions', 'int', 300,
         label='Timeout seconds', help='With Timeout on: a conversion that runs longer than this is cancelled. 0 = no limit.', range=(0, 3600), level='studio', widget='timeout_seconds'),
    # ------------------------------------------------------------------ Pairing
    Pref('pair_existing_media', 'Pairing', 'bool', True,
         label='Pair existing thumbnails and reviews by name', help="Same name in the same folder -> pair.\nSame name in another folder -> pair only if its path contains the folder text below.\nPaired thumbnails are not listed as separate items. Paired reviews take the AYON path,\nvariant(s), version(s), last version and comment from their main file. Needs a rescan after changing.", level='basic', widget='pair_existing_media'),
    Pref('pair_name_mode', 'Pairing', 'choice', 'same',
         label='Pair Name Mode', help='Pair only files with exactly the same name (extension aside): shot_v001.exr + shot_v001.mp4.', choices=['same', 'suffix'], level='advanced', widget='pair_mode_same'),
    Pref('pair_review_folder', 'Pairing', 'text', '_review',
         label='Reviews folder', help="A review in another folder pairs only if its path contains this text (case ignored).", level='advanced', widget='pair_review_folder'),
    Pref('pair_thumb_folder', 'Pairing', 'text', '_thumb',
         label='Thumbnails folder', help="A thumbnail in another folder pairs only if its path contains this text (case ignored).", level='advanced', widget='pair_thumb_folder'),
    Pref('pair_max_reviews', 'Pairing', 'int', 1,
         label='Maximum allowed paired reviews', help="How many reviews one item can have. When more match, the closest win: equal name, same folder, shortest path.", range=(1, 99), level='advanced', widget='pair_max_reviews'),
    # ------------------------------------------------------------------ Clipboard
    Pref('clip_temp_root', 'Clipboard', 'text', '',
         label='Default Temp Root', help='Folder where pasted images are saved. ' + ENV_HINT, level='basic', widget='clip_temp_root'),
    Pref('clip_folder_template', 'Clipboard', 'template', 'IngestDesktop_{yy}{mm}{dd}',
         label='Folder Template', help="Subfolder for pasted images. {yy} {mm} {dd} = today's date.", level='advanced', widget='clip_folder_template'),
    Pref('clip_file_prefix', 'Clipboard', 'text', 'clipboard',
         label='File Prefix', help='File name of pasted images, followed by a counter.', level='advanced', widget='clip_file_prefix'),
    Pref('clip_file_counter', 'Clipboard', 'int', 3,
         label='Counter Padding', help='Digits of the counter in pasted file names (3 -> clipboard_001.png).', range=(1, 10), level='advanced', widget='clip_file_counter'),
    # ------------------------------------------------------------------ GUI
    Pref('default_columns', 'GUI', 'int', 12,
         label='Default Columns', help='Number of columns of the main view after a scan.', range=(1, 100), level='basic', widget='default_cols'),
    Pref('default_text_size', 'GUI', 'int', 10,
         label='Default Text Size', help='Label font size in the main view after a scan.', range=(4, 64), level='basic', widget='default_text_size'),
    Pref('default_thumb_size', 'GUI', 'int', 150,
         label='Default Thumbnail Size', help='Thumbnail size in the main view after a scan.', range=(20, 20000), level='basic', widget='default_thumb_size'),
    Pref('label_allowed_chars', 'GUI', 'regex', '^[a-zA-Z_0-9_-]+$',
         label='Allowed Label Characters', help="Regex a label must match, e.g. ^[a-zA-Z_0-9_-]+$. Checked when you finish typing a label or run a label command; a label that doesn't match is not used and the log says why. Empty = no check. Turns red when it is not a valid regex.", level='studio', widget='label_regex'),
    Pref('disable_inline_video', 'GUI', 'bool', False,
         label='Inline Video Player', help='Never play videos inside the app; always open them in the system player.', level='basic', widget='disable_inline_video'),
    Pref('edge_swipe_panels', 'GUI', 'bool', False,
         label='Edge Swipe', help="Move the mouse quickly out over the left, right or bottom edge of the window to hide or show the AYON, file or spreadsheet panel. A movement that carries on to another screen doesn't count. Off by default.", level='basic', widget='edge_swipe_panels'),
    Pref('drawing_cache_location', 'GUI', 'choice', 'relative to source folder',
         label='Drawing Cache Location', help='Where drawings made on thumbnails are stored.', choices=['relative to source folder', 'custom'], level='advanced', widget='drawing_cache_location'),
    Pref('drawing_cache_path', 'GUI', 'text', '_drawcache',
         label='Drawing Cache Path', help='Folder name (relative) or full path (custom) for drawings.', level='advanced', widget='drawing_cache_path'),
    Pref('item_info_tooltip', 'GUI', 'bool', False,
         label='Item Info Tooltip', help="Show the Item Info text as a tooltip when the mouse rests on an item (canvas and spreadsheet). Off by default - the canvas 'Info' button shows the same text next to the items.", level='basic', widget='item_info_tooltip'),
    Pref('item_info_align', 'GUI', 'choice', 'Top',
         label='Item Info Placement', help="Where the Item Info text (set per category: Stills, File Sequences, Video Containers, Other, AYON Items) sits next to the image when the canvas 'Info' button is on: aligned to the image's top, center or bottom.", choices=['Top', 'Center', 'Bottom'], level='basic', widget='item_info_align'),
    # ------------------------------------------------------------------ Presets
    Pref('presets', 'Presets', 'dict', {},
         label='Category Presets', help='Category presets per category (stills, sequences, videos, other).', level='advanced'),
    Pref('extensions', 'Presets', 'dict', {},
         label='Category Extensions', help='File extensions of each category.', level='advanced'),
    Pref('item_info_stills', 'Presets', 'text', '',
         label='Stills: Item Info', help='Text of the hover info of stills. Tokens in {curly braces} are replaced per item.', level='advanced'),
    Pref('item_info_sequences', 'Presets', 'text', '',
         label='Sequences: Item Info', help='Text of the hover info of sequences.', level='advanced'),
    Pref('item_info_videos', 'Presets', 'text', '',
         label='Videos: Item Info', help='Text of the hover info of videos.', level='advanced'),
    Pref('item_info_other', 'Presets', 'text', '',
         label='Other: Item Info', help='Text of the hover info of other files.', level='advanced'),
    Pref('stills_start_frame', 'Presets', 'int', 1001,
         label='Stills: Start Frame', help='First frame given to stills.', level='advanced'),
    Pref('stills_end_frame', 'Presets', 'int', 1001,
         label='Stills: End Frame', help='Last frame given to stills.', level='advanced'),
    Pref('stills_thumb_same', 'Presets', 'bool', True,
         label='Stills: Use Image as Thumbnail', help='Use the image itself as its thumbnail (no conversion).', level='advanced'),
    Pref('video_start_from_tc', 'Presets', 'bool', False,
         label='Videos: Start Frame from Timecode', help="Take a video's start frame from its timecode.", level='advanced'),
    Pref('video_start_frame', 'Presets', 'int', 1001,
         label='Videos: Start Frame', help='First frame given to videos.', level='advanced'),
    # ------------------------------------------------------------------ Grouping
    Pref('group_by', 'Grouping', 'template', '{folder_name}{task_name}{variant}{version}',
         label='Group by', help='Items with the same result of this template are one group: published together as one AYON version with several representations. ' + TOKENS_HINT, level='studio', widget='group_by'),
    Pref('group_do_not_export_missing_repres', 'Grouping', 'bool', True,
         label='Do not export items in group with missing Representations', help='Skip a whole group on export when a representation its group definition requires is missing.', level='studio', widget='group_do_not_export_missing_repres'),
    Pref('entity_templates', 'AYON', 'list', [],
         label='Entity Templates', help='Reusable sets of folders and tasks for AYON panel > Create (studio-wide, or for one AYON project). Made with "Create Entity Template from Folder", edited in "Manage Entity Templates".', level='studio'),
    Pref('group_definitions', 'Grouping', 'list', [],
         label='Group Definitions', help='Rules for the representations each group must or may have (Grouping tab).', level='studio'),
    Pref('review_extensions', 'Grouping', 'text', '.mp4',
         label='Review File Extensions', help="Movie file extensions that count as reviews, space separated (e.g. .mp4 .mov). A movie is a review only when its group also has footage (an image sequence or still), or when it is paired by name with footage - a movie on its own is normal footage. A group definition's Review Repre overrides this list for its group.", level='advanced', widget='review_extensions'),
    # ------------------------------------------------------------------ Install
    Pref('allow_python_repl', 'Install', 'bool', False,
         label='Allow Python in Repl', help='Let Auto-Assign Repl fields run Python (lambda ...). Off by default: presets from a shared folder could otherwise run code on every machine. Per machine only.', level='studio'),
    Pref('ayon_api_key', 'Install', 'text', '',
         label='AYON API Key', help='AYON API key (service user). Stored only on this computer.', level='advanced', widget='api_key'),
    Pref('ayon_server_url', 'Install', 'text', '',
         label='AYON Server URL', help='Address of your AYON server, e.g. https://ayon.studio.com', level='studio', widget='server_url'),
    Pref('ayon_thumbnails_cache', 'Install', 'text', '',
         label='AYON Thumbnails Cache', help='Folder where downloaded AYON thumbnails are cached.', level='studio', widget='ayon_thumbnails_cache'),
    Pref('deadline_concurrent_tasks', 'Install', 'int', 1,
         label='Concurrent Tasks', help='Tasks one machine runs at the same time.', range=(1, 16), level='studio', widget='deadline_concurrent_tasks'),
    Pref('deadline_department', 'Install', 'text', '',
         label='Department', help='Deadline department of the jobs.', level='studio', widget='deadline_department'),
    Pref('deadline_group', 'Install', 'text', '',
         label='Group', help='Deadline group (machines allowed to render).', level='studio', widget='deadline_group'),
    Pref('deadline_job_name', 'Install', 'text', '',
         label='Job Name Template', help='Name of the farm jobs. ' + TOKENS_HINT, level='studio', widget='deadline_job_name'),
    Pref('deadline_machine_limit', 'Install', 'int', 1,
         label='Machine Limit', help='How many machines may work on one job at once (0 = no limit).', range=(0, 1000), level='studio', widget='deadline_machine_limit'),
    Pref('deadline_pool', 'Install', 'text', '',
         label='Primary Pool', help='Deadline primary pool.', level='studio', widget='deadline_pool'),
    Pref('deadline_priority', 'Install', 'int', 50,
         label='Priority', help='Job priority (0-100, higher first).', range=(0, 100), level='studio', widget='deadline_priority'),
    Pref('deadline_publish_console', 'Install', 'text', '',
         label='Publish: AYON Console on the farm', help="ayon_console.exe as the farm machines see it, for 'Publish Ayon Deadline'. Empty = the AYON Console Path of this computer.", level='studio', widget='deadline_publish_console'),
    Pref('deadline_publish_csv_folder', 'Install', 'text', '',
         label='Publish: CSV Folder', help="Shared folder for the group CSV files of 'Publish Ayon Deadline' (farm machines must reach it; a sub-folder per project is made). Empty = next to the Ingest Log. " + ENV_HINT, level='studio', widget='deadline_publish_csv_folder'),
    Pref('deadline_publish_group', 'Install', 'text', '',
         label='Publish: Group', help="Deadline group of the publish jobs. Empty = the Group above.", level='studio', widget='deadline_publish_group'),
    Pref('deadline_publish_pass_ftrack', 'Install', 'bool', True,
         label='Publish: pass credentials', help="Give the publish jobs AYON_USERNAME / AYON_API_KEY and FTRACK_SERVER / FTRACK_API_USER / FTRACK_API_KEY as job environment variables, so ayon_console on the farm is logged in (as SubmissionHelper does). On by default; note that Deadline shows them to anyone who can open the job's properties - switch it off when the farm machines are logged in to AYON (and have Ftrack set up) themselves. AYON_SERVER_URL and AYON_HEADLESS_MODE=1 are always passed.", level='studio', widget='deadline_publish_pass_ftrack'),
    Pref('deadline_publish_timeout', 'Install', 'int', 60,
         label='Publish: timeout (minutes)', help="A publish job still running after this many minutes fails (Deadline task timeout), so a stuck publish does not render forever. 0 = no timeout.", range=(0, 1440), level='studio', widget='deadline_publish_timeout'),
    Pref('deadline_publish_pool', 'Install', 'text', '',
         label='Publish: Primary Pool', help="Deadline pool of the publish jobs. Empty = the Primary Pool above.", level='studio', widget='deadline_publish_pool'),
    Pref('deadline_secondary_pool', 'Install', 'text', '',
         label='Secondary Pool', help='Deadline secondary pool.', level='studio', widget='deadline_secondary_pool'),
    Pref('ffmpeg_path', 'Install', 'text', 'ffmpeg.exe',
         label='FFmpeg Path', help='ffmpeg executable. Token: {ffmpeg}', level='studio', widget='ffmpeg_path'),
    Pref('ffprobe_path', 'Install', 'text', 'ffprobe.exe',
         label='FFprobe Path', help='ffprobe executable (reads video metadata). Token: {ffprobe}', level='studio', widget='ffprobe_path'),
    Pref('ftrack_api_key', 'Install', 'text', '',
         label='Ftrack API Key', help='Ftrack API key.', level='advanced', widget='ftrack_key'),
    Pref('ftrack_api_user', 'Install', 'text', '',
         label='Ftrack API User', help='Ftrack API user.', level='advanced', widget='ftrack_user'),
    Pref('ftrack_server', 'Install', 'text', '',
         label='Ftrack Server', help='Ftrack server URL. Passed to Traypublisher as environment variable.', level='advanced', widget='ftrack_server'),
    Pref('ingest_log_folder', 'Install', 'text', '',
         label='Ingest Log Folder', help='Where Ingest Logs (CSV, one line per published item) and Ingest Reports (PDF) are written. ' + ENV_HINT, level='basic', widget='ingest_log_folder'),
    Pref('load_last_session', 'Install', 'bool', True,
         label='Load Last Session on Open', help='On start, reopen the last session: folder, items, labels, AYON assignments, canvas layout and panel states.', level='basic', widget='load_last_session'),
    Pref('ocio_config', 'Install', 'text', '',
         label='OCIO Config', help='OCIO config used for color conversions. Token: {ocio_config}', level='studio', widget='ocio_config'),
    Pref('oiiotool_path', 'Install', 'text', 'oiiotool.exe',
         label='OIIOTool Path', help='OpenImageIO oiiotool executable. Token: {oiiotool}', level='studio', widget='oiiotool_path'),
    Pref('per_project_logging', 'Install', 'bool', True,
         label='Per Project Logging', help='Write logs into a subfolder named after the AYON project.', level='advanced', widget='per_project_logging'),
    Pref('presets_folder', 'Install', 'text', '',
         label='Presets Folder', help='Where named presets (complete configurations) are stored. A shared network folder lets the team use the same presets. ' + ENV_HINT, level='basic', widget='presets_folder'),
    Pref('sessions_folder', 'Install', 'text', '',
         label='Sessions Folder', help="Your last session (project 'last') is saved here every time the app exits. " + ENV_HINT + ' Example: //server/ingest/sessions/${USERNAME}', level='basic', widget='sessions_folder'),
    Pref('traypublisher_path', 'Install', 'text', 'ayon_console.exe',
         label='AYON Console Path', help="ayon_console.exe (or ayon.exe) used to run Traypublisher for 'Publish Ayon Local'.", level='studio', widget='traypublisher_path'),
    Pref('vfxtranscode', 'Install', 'text', '',
         label='VFX Transcode Path', help='VFX Transcode executable. Token: {vfxtranscode}', level='studio', widget='vfxtranscode'),
]


_BY_KEY = {p.key: p for p in SCHEMA}

# Studio defaults replace the built-in ones above (logic/studio_defaults.py)
from logic.studio_defaults import STUDIO_DEFAULTS  # noqa: E402
for _k, _v in STUDIO_DEFAULTS.items():
    _BY_KEY[_k].default = _v


def get(key):
    """The Pref of a key (KeyError for unknown keys)."""
    return _BY_KEY[key]


def keys(section=None, level=None):
    return [p.key for p in SCHEMA if (section is None or p.section == section)
            and (level is None or p.level == level)]


def preferences_by_section():
    """{section: {key: default}} for every section except Install - what logic/settings.py
    calls PREFERENCES (the dialog tabs, the sections of config.json)."""
    out = {}
    for p in SCHEMA:
        if p.section != "Install":
            out.setdefault(p.section, {})[p.key] = p.default
    return out


def install_defaults():
    return {p.key: p.default for p in SCHEMA if p.section == "Install"}


def dialog_tips():
    """{widget attribute: help text} for the Preferences dialog (gui/tooltips.py)."""
    return {p.widget: p.help for p in SCHEMA if p.widget and p.help}


CATEGORY_LABELS = {"stills": "Stills", "sequences": "Sequences", "videos": "Videos", "other": "Other"}


def preset_problems(presets):
    """Category presets that can't work, one sentence each: Convert Review on with an empty
    Review Cmd (Super-preset "own command") - every review of the preset would fail."""
    out = []
    for cat, plist in (presets or {}).items() if isinstance(presets, dict) else ():
        for p in plist or []:
            if not isinstance(p, dict) or not p.get("Enabled", True):
                continue
            if p.get("Convert Review", True) and not str(p.get("Convert Review Command", "") or "").strip():
                out.append(f"Category preset '{p.get('Name', '') or '?'}' ({CATEGORY_LABELS.get(cat, cat)}): "
                           "Convert Review is on but the Review Cmd is empty (Super-preset: own command) - "
                           "its reviews would fail. Pick a Super-preset, enter a Review Cmd, or turn "
                           "Convert Review off.")
    return out


def check(key, value):
    """A problem with `value` for `key` as one sentence, or "" when it is fine."""
    p = _BY_KEY.get(key)
    if p is None:
        return ""
    if key == "presets":
        return " ".join(preset_problems(value))
    if p.kind == "bool" and not isinstance(value, bool):
        return f"{p.label or key}: expected on/off, got {value!r}"
    if p.kind in ("int", "float"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return f"{p.label or key}: expected a number, got {value!r}"
        if p.range and not (p.range[0] <= value <= p.range[1]):
            return f"{p.label or key}: {value} is outside {p.range[0]}..{p.range[1]}"
    if p.kind == "regex" and isinstance(value, str) and value.strip():
        try:
            re.compile(value)
        except re.error as e:
            return f"{p.label or key}: not a valid regex ({e})"
    if p.kind == "choice" and p.choices and value not in p.choices:
        return f"{p.label or key}: {value!r} is not one of {', '.join(map(str, p.choices))}"
    return ""


def validate(flat):
    """[(key, problem)] for every known key in a flat settings dict."""
    out = []
    for k, v in (flat or {}).items():
        msg = check(k, v)
        if msg:
            out.append((k, msg))
    return out


def markdown():
    """docs/preferences.md: every setting by section, with its level, default and help."""
    lines = ["# IngestDesktop preferences", "",
             "Generated from `logic/schema.py` (`python -m logic.schema > docs/preferences.md`).", "",
             "Level: **basic** = artists, **advanced** = power users, **studio** = pipeline TD.", ""]
    section = None
    for p in SCHEMA:
        if p.section != section:
            section = p.section
            lines += ["", f"## {section}", "", "| Setting | Key | Level | Default | What it does |",
                      "| --- | --- | --- | --- | --- |"]
        default = p.default
        if isinstance(default, (dict, list)) or (isinstance(default, str) and len(default) > 40):
            default = "(see config)"
        cell = lambda s: str(s).replace("|", "\\|").replace("\n", "<br>")
        lines.append(f"| {cell(p.label or p.key)} | `{p.key}` | {p.level} | `{cell(default)}` | {cell(p.help)} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import sys
    sys.stdout.write(markdown())
