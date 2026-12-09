# IngestDesktop preferences

Generated from `logic/schema.py` (`python -m logic.schema > docs/preferences.md`).

Level: **basic** = artists, **advanced** = power users, **studio** = pipeline TD.


## General

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Default Scan Folder | `default_scan_folder` | basic | `C:/Users/jirka/Downloads` | Folder scanned when the app starts (if no last session is loaded). ${VARIABLE} is replaced by the environment variable, e.g. ${USERNAME}. |
| Age Calculation Source | `age_source` | basic | `Modification Date` | Which file date the Age filter uses. |
| Sequence Detection | `detect_sequences` | basic | `True` | Group numbered images (shot.1001.exr, shot.1002.exr...) into one sequence item. |
| Version Collision | `version_collision` | basic | `lowest` | When a version already exists in AYON: fail = refuse to publish it and mark it orange in the spreadsheet; lowest = change it to the lowest version that is still free. |
| Create Ingest Report | `create_ingest_report` | basic | `True` | After publishing, create a PDF report of what was ingested, in the Ingest Log Folder. A row is never split over two pages. |
| Report: Local and Client Times | `report_show_times` | advanced | `True` | Show the local time (offset A) and the client time (offset B) at the top of the Ingest Report. |
| Report: Check Messages | `report_check_messages` | advanced | `True` | For rows with a failed Error or Warning check, write the check messages in red / orange under the row, just above the row divider. |
| Report: Page Size | `report_page_size` | advanced | `A4` | A4, Letter, or Continuous (one long page as tall as the report; its width follows the A4 orientation below). |
| Report: Orientation | `report_orientation` | advanced | `Landscape` | Landscape or Portrait pages. For Continuous, this sets the page width (A4 landscape or portrait width). |
| Timezone Offset A | `timezone_offset_a` | advanced | `+00:00` | Your UTC offset (e.g. +01:00), shown in the Ingest Report. |
| Timezone Offset B | `timezone_offset_b` | advanced | `+00:00` | The client's UTC offset (e.g. -08:00), shown in the Ingest Report. |
| Sounds | `play_sounds` | basic | `False` | Play a system sound when confirmation dialogs appear (settings saved, preset saved, export, ingest finished). Off also silences the Windows beep when you click outside an open dialog. |

## AYON

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| AYON Project | `ayon_project` | basic | `BCV_069_DB` | Default AYON project. |
| Product Name Template | `product_name` | advanced | `{product_type}{label}` | Template of the AYON product name, e.g. {label} or {product_type}{variant}. Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value. |
| Product Name camelCase | `product_name_camel` | advanced | `False` | camelCase the product name: every token after the first starts with a capital letter (plate + Main -> plateMain). |
| Duplicate Identity | `duplicate_identity` | studio | `(see config)` | Template that identifies where an item is published. Two enabled items with the same result are duplicates. Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value. |
| CSV Ingest Folder | `ayon_csv_ingest_folder` | studio | `/edit/csvingest` | AYON folder used by the Traypublisher CSV ingest. It must exist in the project. |
| CSV Ingest Task | `ayon_csv_ingest_task` | studio | `csvingest` | Task in that folder used by the CSV ingest. It must exist. |
| CSV Preset | `ayon_csv_preset` | studio | `Default` | Name of the CSV ingest preset in the AYON project settings. |
| Ignore Validators | `ayon_ignore_validators` | studio | `True` | Publish even when Traypublisher validators (e.g. frame range) complain. |
| Do not publish rows with error | `publish_skip_check_errors` | basic | `True` | Items whose preset checks failed with Error (red rows) are left out of the publish and the exported CSV. Off: they are published anyway (the log still lists the errors). |
| Do not publish rows with warning | `publish_skip_check_warnings` | basic | `False` | Items whose preset checks failed with Warning (orange rows) are left out of the publish and the exported CSV too. |
| Ingest Check | `ayon_ingest_check` | basic | `True` | After publishing, check in AYON that the versions really exist; items get a green (ok) or red (failed) mark. |
| get AYON Thumbnails | `get_ayon_thumbnails` | advanced | `True` | Download AYON thumbnails for the tree and AYON items. |
| Ingested Version Status | `ayon_version_status` | basic | `Pending Review` | Status given to the published versions (e.g. Pending Review). |
| Set version status after Ingest Check | `set_version_status_after_check` | basic | `True` | After the Ingest Check, set the versions to the status above. |
| Set Product Status after Ingest Check | `set_product_status_after_check` | basic | `True` | After the Ingest Check, set the products to the same status. |
| Set Task Status after Ingest Check | `set_task_status_after_check` | basic | `True` | After the Ingest Check, set the tasks to the same status. |
| Set Neighbour Task Status after Ingest Check | `set_neighbour_status_after_check` | basic | `False` | After the Ingest Check, set the status of another task in the same folder (e.g. let comp know new plates arrived). |
| Neighbour Task Name | `neighbour_task_name` | basic | `comp` | Name of the neighbour task, e.g. comp. |
| Neighbour Task Status | `neighbour_task_status` | basic | `Ready to start` | Status for the neighbour task, e.g. Ready to start. |

## AYON Items

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Task Type Priority | `ayon_item_task_type_priority` | advanced | `Compositing Editing` | When pulling AYON items into the view: task types to prefer, in order (space separated). |
| Task Name Priority | `ayon_item_task_name_priority` | advanced | `comp` | Task names to prefer, in order (space separated). |
| Product Type Priority | `ayon_item_product_type_priority` | advanced | `review render plate` | Product types to prefer, in order (space separated). |
| Product Name Priority | `ayon_item_product_name_priority` | advanced | `main` | Product names to prefer, in order (space separated). |
| Product Version | `ayon_item_product_version` | advanced | `Max Version` | Which version to take: the highest, the lowest, the highest with the status below (else the highest), or only one with that status. |
| Product Version Status | `ayon_item_product_version_status` | advanced | `` | Status used by the 'by Status' version modes. |
| Repre Priority by Extension | `ayon_item_repre_priority_extension` | advanced | `mp4 mov png` | Representations to prefer, by extension, in order (e.g. mp4 mov png). |
| AYON item label | `ayon_item_label` | advanced | `{folder_name}  {task_name}` | Label of an AYON item in the view. Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value. |
| Item Info (Tooltip) | `item_info_ayon` | advanced | `{product_name} {version}` | Text of the hover info of AYON items. Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value. |

## Auto-Assign

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Version Parse | `version_parse` | advanced | `File Name Only` | Which text the regex runs on:<br>File Name Only - just the file name<br>Path Only - the folder path without the file name<br>Full Path - folder path + file name<br>Folder +N - the Nth folder below the Source Folder (+1 = first subfolder)<br>Folder -N - the Nth folder counted up from the file (-1 = the file's own folder) |
| Version Regex | `version_regex` | advanced | `_v(\d+)` | Regex that finds the version; the last group is the number. Example: ([._]v\|v)(\d+) |
| Version Repl | `version_repl` | advanced | `` | Repl: optional result built from the regex groups, e.g. \1_\2 or {1}/{2}, with filters: {1\|upper}, {2\|add:1000}, {1\|pad:3}, {1\|replace:a:b}, {1\|slice:0:3}, {1\|default:x} (also lower, title, capitalize, strip, int). Empty = the first group (or the whole match). Python (lambda m: ...) runs only where install.json allows it. |
| Folder Parse | `folder_parse` | advanced | `File Name Only` | Which text the regex runs on:<br>File Name Only - just the file name<br>Path Only - the folder path without the file name<br>Full Path - folder path + file name<br>Folder +N - the Nth folder below the Source Folder (+1 = first subfolder)<br>Folder -N - the Nth folder counted up from the file (-1 = the file's own folder) |
| Folder Regex {folder_name} | `folder_regex` | advanced | `([^_]*_[^_]*_[^_]*_[^_]*)(.*)` | Regex that finds the AYON folder (shot/asset) name -> {folder_name}. Example: ^([^_]*_[^_]*)_.*$ takes 'sq010_sh020' from sq010_sh020_comp_v001.exr |
| Folder Repl | `folder_repl` | advanced | `` | Repl: optional result built from the regex groups, e.g. \1_\2 or {1}/{2}, with filters: {1\|upper}, {2\|add:1000}, {1\|pad:3}, {1\|replace:a:b}, {1\|slice:0:3}, {1\|default:x} (also lower, title, capitalize, strip, int). Empty = the first group (or the whole match). Python (lambda m: ...) runs only where install.json allows it. |
| Folder Capitalization | `folder_capitalization` | advanced | `Keep Original` | How the parsed text is written: Keep Original, all lowercase, ALL UPPERCASE, PascalCase or snake_case. |
| Task Parse | `task_parse` | advanced | `File Name Only` | Which text the regex runs on:<br>File Name Only - just the file name<br>Path Only - the folder path without the file name<br>Full Path - folder path + file name<br>Folder +N - the Nth folder below the Source Folder (+1 = first subfolder)<br>Folder -N - the Nth folder counted up from the file (-1 = the file's own folder) |
| Task Regex {task_name} | `task_regex` | advanced | `comp` | Regex that finds the task name -> {task_name}. |
| Task Repl | `task_repl` | advanced | `` | Repl: optional result built from the regex groups, e.g. \1_\2 or {1}/{2}, with filters: {1\|upper}, {2\|add:1000}, {1\|pad:3}, {1\|replace:a:b}, {1\|slice:0:3}, {1\|default:x} (also lower, title, capitalize, strip, int). Empty = the first group (or the whole match). Python (lambda m: ...) runs only where install.json allows it. |
| Task Capitalization | `task_capitalization` | advanced | `Keep Original` | How the parsed text is written: Keep Original, all lowercase, ALL UPPERCASE, PascalCase or snake_case. |
| Fixed Task Name | `fixed_task_name_enabled` | basic | `True` | Always use the task name on the right instead of parsing it. |
| Fixed Task Name | `fixed_task_name` | basic | `lgt` | Task name used for every item when 'Fixed Task Name' is on. |
| Variant Parse | `variant_parse` | advanced | `Folder -2` | Which text the regex runs on:<br>File Name Only - just the file name<br>Path Only - the folder path without the file name<br>Full Path - folder path + file name<br>Folder +N - the Nth folder below the Source Folder (+1 = first subfolder)<br>Folder -N - the Nth folder counted up from the file (-1 = the file's own folder) |
| Variant Regex {variant_parsed} | `variant_regex` | advanced | `.*` | Regex that finds the variant -> {variant_parsed}. |
| Variant Repl | `variant_repl` | advanced | `` | Repl: optional result built from the regex groups, e.g. \1_\2 or {1}/{2}, with filters: {1\|upper}, {2\|add:1000}, {1\|pad:3}, {1\|replace:a:b}, {1\|slice:0:3}, {1\|default:x} (also lower, title, capitalize, strip, int). Empty = the first group (or the whole match). Python (lambda m: ...) runs only where install.json allows it. |
| Variant Capitalization | `variant_capitalization` | advanced | `Pascal Case` | How the parsed text is written: Keep Original, all lowercase, ALL UPPERCASE, PascalCase or snake_case. |
| Sequence Parse | `sequence_parse` | advanced | `File Name Only` | Which text the regex runs on:<br>File Name Only - just the file name<br>Path Only - the folder path without the file name<br>Full Path - folder path + file name<br>Folder +N - the Nth folder below the Source Folder (+1 = first subfolder)<br>Folder -N - the Nth folder counted up from the file (-1 = the file's own folder) |
| Sequence Regex {sequence} | `sequence_regex` | advanced | `[^_]*_([^_]*)_[^_]*.` | Regex that finds the sequence -> {sequence}. |
| Sequence Repl | `sequence_repl` | advanced | `` | Repl: optional result built from the regex groups, e.g. \1_\2 or {1}/{2}, with filters: {1\|upper}, {2\|add:1000}, {1\|pad:3}, {1\|replace:a:b}, {1\|slice:0:3}, {1\|default:x} (also lower, title, capitalize, strip, int). Empty = the first group (or the whole match). Python (lambda m: ...) runs only where install.json allows it. |
| Sequence Capitalization | `sequence_capitalization` | advanced | `Keep Original` | How the parsed text is written: Keep Original, all lowercase, ALL UPPERCASE, PascalCase or snake_case. |
| Episode Parse | `episode_parse` | advanced | `File Name Only` | Which text the regex runs on:<br>File Name Only - just the file name<br>Path Only - the folder path without the file name<br>Full Path - folder path + file name<br>Folder +N - the Nth folder below the Source Folder (+1 = first subfolder)<br>Folder -N - the Nth folder counted up from the file (-1 = the file's own folder) |
| Episode Regex {episode} | `episode_regex` | advanced | `^[^_]*_[^_]*_[^_]*_([^_]*).*$` | Regex that finds the episode -> {episode}. |
| Episode Repl | `episode_repl` | advanced | `` | Repl: optional result built from the regex groups, e.g. \1_\2 or {1}/{2}, with filters: {1\|upper}, {2\|add:1000}, {1\|pad:3}, {1\|replace:a:b}, {1\|slice:0:3}, {1\|default:x} (also lower, title, capitalize, strip, int). Empty = the first group (or the whole match). Python (lambda m: ...) runs only where install.json allows it. |
| Episode Capitalization | `episode_capitalization` | advanced | `Keep Original` | How the parsed text is written: Keep Original, all lowercase, ALL UPPERCASE, PascalCase or snake_case. |
| Assign first match if more than one leaf folder name matches | `auto_assign_multi_match` | advanced | `True` | If the parsed name matches more than one AYON folder, take the first one instead of leaving the item unassigned. |
| Assign first task if folder match is found, but task match is not | `auto_assign_fallback_task` | advanced | `False` | If the folder is found but the task is not, assign the folder's first task instead of leaving the item unassigned. |
| Guess Matching | `auto_assign_fuzzy` | basic | `Ask` | What the AYON panel's Guess Assign button does with names that have no exact AYON match (vendor spellings like SH010 for sh0010, 010_0020 for sq010/sh0020). The Assign button never matches fuzzily.<br>Ask - show the closest AYON folders and tasks in a popup to confirm<br>Auto + Ask - assign clear winners (score above the threshold, well ahead of the runner-up) and ask about the rest. |
| Guess Auto Threshold | `auto_assign_fuzzy_threshold` | advanced | `0.9` | Score (0.5 - 1.0) a guessed match needs to be assigned without asking in Auto + Ask mode. Case, leading zeros and separators alone give 0.97; the same numbers with different letters give 0.9. |
| Guess: Folder | `guess_folder_on` | advanced | `True` | Guess the AYON folder (set in the Guess window). |
| Guess: Folder From | `guess_folder_source` | advanced | `label` | Where the folder name is looked for: file name, label, path or the Auto-Assign rules. Empty: the Auto-Assign rules when the active preset's name starts with the AYON project name, else the label. |
| Guess: Parts | `guess_folder_groups` | advanced | `1 2` | Which parts of the text to use (1 = first, -1 = last, space separated). Empty: try every part. |
| Guess: Variant Parts | `guess_variant_groups` | advanced | `5` | With Variant From = parsed: which parts of the folder's text make the variant (1 = first, -1 = last, space separated). Empty: the item's parsed variant. |
| Guess: Variant User Value | `guess_variant_value` | advanced | `5` | With Variant From = user: the variant every guessed item gets. Empty: each item's own Variant User. |
| Guess: Only Under | `guess_include_path` | advanced | `/shots` | Guess only folders under this AYON path, e.g. /assets/props (the leading slash is added if missing). Empty: the whole project. |
| Guess: Skip | `guess_exclude_paths` | advanced | `/shots/test01` | Never guess folders under these AYON paths, space separated, e.g. /edit /assets. |
| Guess: Task | `guess_task_on` | advanced | `True` | Prefer the listed tasks. |
| Guess: Task By | `guess_task_mode` | advanced | `name` | Match the wanted tasks against the task type or the task name. |
| Guess: Wanted Tasks | `guess_task_values` | advanced | `comp` | Space separated, case-insensitive. |
| Guess: Variant | `guess_variant_on` | advanced | `True` | Set the variant too. |
| Guess: Variant From | `guess_variant_mode` | advanced | `parsed` | parsed, user (Variant User) or pick (closest variant already published under the AYON task). |

## CSV

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| CSV Delimiter | `csv_delimiter` | studio | `,` | Character between the CSV columns, usually a comma. |
| CSV Quote Character | `csv_quotechar` | studio | `"` | Character around values that contain the delimiter, usually ". |
| CSV Columns | `csv_columns` | studio | `(see config)` | One column per line: Header=Value. The value is a template, e.g. Version={version}. Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value. |

## Conversions

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Run thumbnail conversion after scan | `run_thumb_after_scan` | basic | `True` | Start creating thumbnails as soon as a scan finishes. |
| Run review conversion after scan | `run_review_after_scan` | basic | `False` | Start creating review movies as soon as a scan finishes. |
| Skip Existing Thumbnails | `skip_existing_thumbs` | basic | `True` | Don't create a thumbnail when its file already exists. |
| Skip Existing Reviews | `skip_existing_reviews` | basic | `True` | Don't create a review when its file already exists. |
| Default FPS | `default_fps` | advanced | `25.0` | Frame rate used when a file has none (or metadata is not used). |
| Use FPS from metadata | `use_fps_from_metadata` | advanced | `True` | Read the frame rate from the file's metadata when available. |
| Sequence Thumbnail Frame | `seq_thumb_frame` | advanced | `Middle` | Which frame of a sequence becomes its thumbnail. |
| High-Res Thumbnail Size | `thumb_size` | advanced | `512` | Size of the created thumbnails. Token: {prefs_highres_thumb_size} |
| Thumbnail Location | `thumb_location` | advanced | `Relative to Source Folder` | Where thumbnails are written: next to the file, in a folder relative to the Source Folder, or in a custom folder. |
| Thumbnail Path | `thumb_location_path` | advanced | `_thumbs` | Folder name (relative) or full path (custom) for thumbnails. Together with suffix and format it forms {prefs_thumb_path}. |
| Thumbnail Suffix | `thumb_suffix` | advanced | `_thumbnail` | Added to the file name of the thumbnail (shot_v001_thumbnail.jpg). |
| Thumbnail File Format | `thumb_format` | advanced | `.jpg` | File format of the thumbnails. |
| Thumbnail Quality | `thumb_quality` | advanced | `80` | JPG quality of the thumbnails (higher = better, bigger). Used by the thumbnail commands through {thumb_qscale} (ffmpeg -q:v, 2-31) or {thumb_quality} (0-100). |
| Stills: Thumbnail Command | `cmd_stills` | studio | `(see config)` | Command that creates the thumbnail of a still. Category presets can override it. Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value. |
| Videos: Thumbnail Command | `cmd_videos` | studio | `(see config)` | Command that creates the thumbnail of a video. Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value. |
| Sequences: Thumbnail Command | `cmd_sequences` | studio | `(see config)` | Command that creates the thumbnail of a sequence. Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value. |
| Check the farm | `deadline_poll_enabled` | advanced | `True` | While reviews are on Deadline, check every few seconds whether they are done: a review file that exists and stopped growing is Done, a job Deadline reports as Failed is Failed. The views refresh by themselves. |
| Ingest Check on the farm | `deadline_publish_farm_check` | advanced | `True` | Publish Ayon Deadline: add a last job to the batch that runs the Ingest Check, sets the AYON statuses and writes the PDF report when the publish jobs have finished - so IngestDesktop can be closed after submitting. Off: IngestDesktop checks when the batch has finished (it must stay open). |
| Check every (seconds) | `deadline_poll_seconds` | advanced | `30` | How often the farm is checked while reviews are on Deadline. |
| Rescan after conversions | `rescan_after_conversions` | advanced | `True` | When the Conversion Queue has made new reviews, rescan the source folder (as Rescan does), so the new review movies are paired with their footage and shown. |
| Timeout | `timeout_enabled` | studio | `True` | Cancel a conversion (and a metadata read) that runs longer than Timeout seconds. Off: no limit. |
| Timeout seconds | `timeout_seconds` | studio | `3000` | With Timeout on: a conversion that runs longer than this is cancelled. 0 = no limit. |

## Pairing

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Pair existing thumbnails and reviews by name | `pair_existing_media` | basic | `True` | Same name in the same folder -> pair.<br>Same name in another folder -> pair only if its path contains the folder text below.<br>Paired thumbnails are not listed as separate items. Paired reviews take the AYON path,<br>variant(s), version(s), last version and comment from their main file. Needs a rescan after changing. |
| Pair Name Mode | `pair_name_mode` | advanced | `suffix` | Pair only files with exactly the same name (extension aside): shot_v001.exr + shot_v001.mp4. |
| Reviews folder | `pair_review_folder` | advanced | `_review` | A review in another folder pairs only if its path contains this text (case ignored). |
| Thumbnails folder | `pair_thumb_folder` | advanced | `_thumbs` | A thumbnail in another folder pairs only if its path contains this text (case ignored). |
| Maximum allowed paired reviews | `pair_max_reviews` | advanced | `1` | How many reviews one item can have. When more match, the closest win: equal name, same folder, shortest path. |

## Clipboard

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Default Temp Root | `clip_temp_root` | basic | `C:\Users\${USERNAME}\Downloads` | Folder where pasted images are saved. ${VARIABLE} is replaced by the environment variable, e.g. ${USERNAME}. |
| Folder Template | `clip_folder_template` | advanced | `IngestDesktop_{yy}{mm}{dd}` | Subfolder for pasted images. {yy} {mm} {dd} = today's date. |
| File Prefix | `clip_file_prefix` | advanced | `clipboard` | File name of pasted images, followed by a counter. |
| Counter Padding | `clip_file_counter` | advanced | `3` | Digits of the counter in pasted file names (3 -> clipboard_001.png). |

## GUI

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Default Columns | `default_columns` | basic | `3` | Number of columns of the main view after a scan. |
| Default Text Size | `default_text_size` | basic | `25` | Label font size in the main view after a scan. |
| Default Thumbnail Size | `default_thumb_size` | basic | `1024` | Thumbnail size in the main view after a scan. |
| Allowed Label Characters | `label_allowed_chars` | studio | `^[a-zA-Z_0-9_-]+$` | Regex a label must match, e.g. ^[a-zA-Z_0-9_-]+$. Checked when you finish typing a label or run a label command; a label that doesn't match is not used and the log says why. Empty = no check. Turns red when it is not a valid regex. |
| Inline Video Player | `disable_inline_video` | basic | `False` | Never play videos inside the app; always open them in the system player. |
| Edge Swipe | `edge_swipe_panels` | basic | `False` | Move the mouse quickly out over the left, right or bottom edge of the window to hide or show the AYON, file or spreadsheet panel. A movement that carries on to another screen doesn't count. Off by default. |
| Drawing Cache Location | `drawing_cache_location` | advanced | `relative to source folder` | Where drawings made on thumbnails are stored. |
| Drawing Cache Path | `drawing_cache_path` | advanced | `_drawcache` | Folder name (relative) or full path (custom) for drawings. |
| Item Info Tooltip | `item_info_tooltip` | basic | `False` | Show the Item Info text as a tooltip when the mouse rests on an item (canvas and spreadsheet). Off by default - the canvas 'Info' button shows the same text next to the items. |
| Item Info Placement | `item_info_align` | basic | `Center` | Where the Item Info text (set per category: Stills, File Sequences, Video Containers, Other, AYON Items) sits next to the image when the canvas 'Info' button is on: aligned to the image's top, center or bottom. |

## Presets

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Category Presets | `presets` | advanced | `(see config)` | Category presets per category (stills, sequences, videos, other). |
| Category Extensions | `extensions` | advanced | `(see config)` | File extensions of each category. |
| Stills: Item Info | `item_info_stills` | advanced | `(see config)` | Text of the hover info of stills. Tokens in {curly braces} are replaced per item. |
| Sequences: Item Info | `item_info_sequences` | advanced | `(see config)` | Text of the hover info of sequences. |
| Videos: Item Info | `item_info_videos` | advanced | `(see config)` | Text of the hover info of videos. |
| Other: Item Info | `item_info_other` | advanced | `OTHER<br>{ayon_folder_path}/{task_name}<br>` | Text of the hover info of other files. |
| Stills: Start Frame | `stills_start_frame` | advanced | `1001` | First frame given to stills. |
| Stills: End Frame | `stills_end_frame` | advanced | `1001` | Last frame given to stills. |
| Stills: Use Image as Thumbnail | `stills_thumb_same` | advanced | `True` | Use the image itself as its thumbnail (no conversion). |
| Videos: Start Frame from Timecode | `video_start_from_tc` | advanced | `False` | Take a video's start frame from its timecode. |
| Videos: Start Frame | `video_start_frame` | advanced | `1000` | First frame given to videos. |

## Grouping

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Group by | `group_by` | studio | `(see config)` | Items with the same result of this template are one group: published together as one AYON version with several representations. Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value. |
| Do not export items in group with missing Representations | `group_do_not_export_missing_repres` | studio | `True` | Skip a whole group on export when a representation its group definition requires is missing. |

## AYON

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Entity Templates | `entity_templates` | studio | `(see config)` | Reusable sets of folders and tasks for AYON panel > Create (studio-wide, or for one AYON project). Made with "Create Entity Template from Folder", edited in "Manage Entity Templates". |

## Grouping

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Group Definitions | `group_definitions` | studio | `(see config)` | Rules for the representations each group must or may have (Grouping tab). |
| Review File Extensions | `review_extensions` | advanced | `.mp4` | Movie file extensions that count as reviews, space separated (e.g. .mp4 .mov). A movie is a review only when its group also has footage (an image sequence or still), or when it is paired by name with footage - a movie on its own is normal footage. A group definition's Review Repre overrides this list for its group. |

## Install

| Setting | Key | Level | Default | What it does |
| --- | --- | --- | --- | --- |
| Allow Python in Repl | `allow_python_repl` | studio | `False` | Let Auto-Assign Repl fields run Python (lambda ...). Off by default: presets from a shared folder could otherwise run code on every machine. Per machine only. |
| AYON API Key | `ayon_api_key` | advanced | `` | AYON API key (service user). Stored only on this computer. |
| AYON Server URL | `ayon_server_url` | studio | `` | Address of your AYON server, e.g. https://ayon.studio.com |
| AYON Thumbnails Cache | `ayon_thumbnails_cache` | studio | `` | Folder where downloaded AYON thumbnails are cached. |
| Concurrent Tasks | `deadline_concurrent_tasks` | studio | `1` | Tasks one machine runs at the same time. |
| Department | `deadline_department` | studio | `` | Deadline department of the jobs. |
| Group | `deadline_group` | studio | `` | Deadline group (machines allowed to render). |
| Job Name Template | `deadline_job_name` | studio | `` | Name of the farm jobs. Tokens in {curly braces} are replaced per item - the 'All Tokens' spreadsheet column lists every token with its value. |
| Machine Limit | `deadline_machine_limit` | studio | `1` | How many machines may work on one job at once (0 = no limit). |
| Primary Pool | `deadline_pool` | studio | `` | Deadline primary pool. |
| Priority | `deadline_priority` | studio | `50` | Job priority (0-100, higher first). |
| Publish: AYON Console on the farm | `deadline_publish_console` | studio | `` | ayon_console.exe as the farm machines see it, for 'Publish Ayon Deadline'. Empty = the AYON Console Path of this computer. |
| Publish: CSV Folder | `deadline_publish_csv_folder` | studio | `` | Shared folder for the group CSV files of 'Publish Ayon Deadline' (farm machines must reach it; a sub-folder per project is made). Empty = next to the Ingest Log. ${VARIABLE} is replaced by the environment variable, e.g. ${USERNAME}. |
| Publish: Group | `deadline_publish_group` | studio | `` | Deadline group of the publish jobs. Empty = the Group above. |
| Publish: pass credentials | `deadline_publish_pass_ftrack` | studio | `True` | Give the publish jobs AYON_USERNAME / AYON_API_KEY and FTRACK_SERVER / FTRACK_API_USER / FTRACK_API_KEY as job environment variables, so ayon_console on the farm is logged in (as SubmissionHelper does). On by default; note that Deadline shows them to anyone who can open the job's properties - switch it off when the farm machines are logged in to AYON (and have Ftrack set up) themselves. AYON_SERVER_URL and AYON_HEADLESS_MODE=1 are always passed. |
| Publish: timeout (minutes) | `deadline_publish_timeout` | studio | `60` | A publish job still running after this many minutes fails (Deadline task timeout), so a stuck publish does not render forever. 0 = no timeout. |
| Publish: Primary Pool | `deadline_publish_pool` | studio | `` | Deadline pool of the publish jobs. Empty = the Primary Pool above. |
| Secondary Pool | `deadline_secondary_pool` | studio | `` | Deadline secondary pool. |
| FFmpeg Path | `ffmpeg_path` | studio | `ffmpeg.exe` | ffmpeg executable. Token: {ffmpeg} |
| FFprobe Path | `ffprobe_path` | studio | `ffprobe.exe` | ffprobe executable (reads video metadata). Token: {ffprobe} |
| Ftrack API Key | `ftrack_api_key` | advanced | `` | Ftrack API key. |
| Ftrack API User | `ftrack_api_user` | advanced | `` | Ftrack API user. |
| Ftrack Server | `ftrack_server` | advanced | `` | Ftrack server URL. Passed to Traypublisher as environment variable. |
| Ingest Log Folder | `ingest_log_folder` | basic | `` | Where Ingest Logs (CSV, one line per published item) and Ingest Reports (PDF) are written. ${VARIABLE} is replaced by the environment variable, e.g. ${USERNAME}. |
| Load Last Session on Open | `load_last_session` | basic | `True` | On start, reopen the last session: folder, items, labels, AYON assignments, canvas layout and panel states. |
| OCIO Config | `ocio_config` | studio | `` | OCIO config used for color conversions. Token: {ocio_config} |
| OIIOTool Path | `oiiotool_path` | studio | `oiiotool.exe` | OpenImageIO oiiotool executable. Token: {oiiotool} |
| Per Project Logging | `per_project_logging` | advanced | `True` | Write logs into a subfolder named after the AYON project. |
| Presets Folder | `presets_folder` | basic | `` | Where named presets (complete configurations) are stored. A shared network folder lets the team use the same presets. ${VARIABLE} is replaced by the environment variable, e.g. ${USERNAME}. |
| Sessions Folder | `sessions_folder` | basic | `` | Your last session (project 'last') is saved here every time the app exits. ${VARIABLE} is replaced by the environment variable, e.g. ${USERNAME}. Example: //server/ingest/sessions/${USERNAME} |
| AYON Console Path | `traypublisher_path` | studio | `ayon_console.exe` | ayon_console.exe (or ayon.exe) used to run Traypublisher for 'Publish Ayon Local'. |
| VFX Transcode Path | `vfxtranscode` | studio | `` | VFX Transcode executable. Token: {vfxtranscode} |
