# IngestDesktop — The Reference 

This reference guide provides an exhaustive description of every interface panel, visual indicator, context menu, top control, and configuration tab available within **IngestDesktop**.

---

## 🎛️ Workspace Panels & Detailed Controls

### 🗺️ Top Bar (Navigation & Globals)
The control header at the very top of the application manages directory targets, scanning, and global timezones:
* **Source Folder input field**: Displays the currently scanned local or network directory path. Can be edited manually.
* **Select Source Folder button**: Opens a native system folder dialog to select a source directory.
* **Preset dropdown**: Allows to pick a preset - IngestDesktop configuration.
* **Load Preset button**: Allows to load selected preset - IngestDesktop configuration.
* **Clipboard Status indicator**: Displays state information when pasting clipboard imagery.
* **Preferences**: Displays preferences dialog.

---

### 📁 Filter Panel (Right Navigation)
A collapsible sidebar designed to filter and isolate scanned directory files:
* **Search input field**: Live-filters files dynamically as you type. Checkbox for fast disable
* **Age**: Filters files based on their created or last-modified age.
* **Stills / Sequences / Containers / Other** (toggles under Age, all on by default): switch a category off to filter its files out - of the File panel, the canvas, the spreadsheet and the CSV, and they are not ingested. Use it when the source folder has e.g. stills or movie containers that should be ignored. Paired thumbnails and reviews are never filtered by category (a sequence's review movie stays with Containers off). Remembered between sessions.
* **Hierarchy Folder Tree view**: Standard directory folder outline matching the disk structure.
* **Flat View list**: Replaces directory grouping with a unified, alphabetical flat list of all project files.
* **Toggle Buttons**:
  * *Files*: Hide or show scene backdrops and notes.
  * *Flat*: Switches the model from folder tree hierarchy to flat listing.
  * *Unfold* (toggle): keeps every folder of the tree unfolded - also folders of new files that appear later (rescan, thumbnails and reviews written by conversions). Off folds the tree. Only in the folder tree (Files on, Flat off). Remembered between sessions.
  * *Version Stack*: Collapses versioned files to show only the highest version.
  * *Sequences*: Identifies and collapses continuous image sequences into a single representative sequence asset with start/end frames noted.
  
* **📂 Filter Tree Context Menu**:
  * *Reveal in Filesystem*: Opens Windows Explorer at the location of the selected file or folder and highlights it.
  * *OS Open*: Opens the file or folder using default system handler configurations (e.g. standard picture viewer).
  * *Rename to Label*: Updates the physical file on disk to match the assigned label string from the spreadsheet.
  * *Edit / Delete* (Scene Items): Allows editing or deleting backdrop labels and text notes. Only works if *Files* are off.
  
* **🎨 Item Indicators**
  * Gray file name indicate file that is filtered out by name or age.
  * Red file name indicate file that is disabled: will not be published
  * The R icon indicate the file needs a Review. 
    * Orange R: Review not processed
    * Red R: Review processing failed
    * Green R: Review processing done
  * Checkmark or cross to indicate publish status
    * checkmark indicates successful publish
    * cross indicates failed publish

---

### 🖼️ Thumbnail View (Graphics Scene)
A visual canvas displaying asset thumbnails, annotation backdrops, text notes and video overlays.

#### 🎛️ Controls
* **Frame All**: Sets the zoom and pan of the view so all the items are visible. Hotkey: Z. Doubleclicking empty space also works
* **Frame Selection**: Sets the zoom and pan of the view so selected items are filling the view. Hotkey: F. Doubleclicking empty single thumbnail also works when Player is stopped.
* **Cols Spinner**: Directly sets the number of columns to arrange thumbnails into. Only works when thumbnails are not user positioned.
* **Text Toggle**: Toggles the display of label underneath thumbnail.
* **Show Frames Toggle**: Draws the frame around every item (off: only around selected items). The inner frame shows the state: green = enabled (bright when assigned to AYON), red = disabled, **magenta = a review movie** (seen with Show Reviews on).
* **Info Toggle**: Shows the Item Info text (the hover info) to the right of each item; the text column is half as wide as the item. Turning Info on or off never moves the items - where two items are too close, the text overlaps the neighbour; Arrange (Alt+A) makes room for it. Its vertical placement (top / center / bottom of the image) is set in Preferences > GUI > Item Info Placement. With Info on, dots left of each item (outside its frame, from the top) show the state of its thumbnail (**cyan**) and review (**magenta**): a ring = needed but not ready yet (being made or in the queue); a ring with a red disk = failed or not found; a ring with a disk of its own colour = ready. No review dot when the item gets no review (and on review movies themselves).
* **Text Slider**: Scales the font size of labels.
* **Thumb Size Slider**: Scales the thumbnail cards.
* **Player Mode Toggle Button**: Cycles player states:
  * *Player: Stop*: Stops video players.
  * *Player: Selected*: Playback is restricted to the single active highlighted video card.
  * *Player: All*: Playing every visible video in the view.
* **Filter Dropdown**: Can temporarily hide disabled items.
* **Conversion Queue**: Shows spreadsheet with items that need Review. Review movies themselves (paired or their group's) are not listed - they are the reviews of their footage. Its colour tells the state: **orange** converting (or paused), **pink** some conversion failed, **blue** items wait for conversion, **green** all done.
* **Maximize**: Hides other panels for more space. Hotkey: spacebar.

### ⚙️ Conversion Queue Dialog
A dedicated processing window, shows review statuses. Hotkey: Ctrl+Q
Note that top menu convert options allow to force conversion even for items that have existing review or thumbnail file.
* **Convert Reviews Button**: Starts review conversions.
* **Convert Thumbnails Button**: Starts thumbnail conversions.
* **Check Existing Button**: Checks if Reviews exist on HDD. Useful when processing Reviews on farm.
* **Pause**: Pause the conversions
* **Restart**: Restart the conversions

#### 📂 Thumbnail Context Menu
* **Add Text Note**: Inserts a new text note box at the current mouse coordinates. Hotkey: Ctrl+N
* **Add Backdrop**: Inserts a new resizable colored backdrop panel. Hotkey: Alt+N
* **Edit Backdrop** (when triggered over backdrop): Modifies backdrop text and color options.
* **Enable/Disable Selected**: Toggles items between active and "do not convert" (grayed out) states. Hotkey: Ctrl+D
* **Rename...**: One item selected: opens the Rename window to edit the item's Label, Variant User, Version User and Comment (publish note). It shows the resulting Variant and Version (red when the version already exists in AYON); Previous / Next apply the changes and step through the enabled items. Several items selected: opens Sequence Rename. Hotkey: F2
* **Label Tools** (submenu):
  * *Sequence Rename...*: Opens the batch renaming window, numbering the selected items in their on-canvas order (top to bottom, then left to right). Two sections, each with its own checkbox: **Sequence Label Rename** (on by default) generates new labels (Prefix, optional Counter, Suffix); **Sequence Variant Rename** (off by default) sets the items' Variant User the same way (defaults: Prefix `Main`, Counter Start 1, Counter Zeroes 2 -> Main01, Main02...). Paired reviews are not counted - they get their main item's label and variant.
  * *Reset Label*: Reverts custom label strings back to file name (excluding version and sequence number).
  * *Add Prefix / Add Suffix*: Prepends or appends character strings to selected item labels.
  * *Search and Replace*: Standard search-and-replace queries across selected item labels.
  * *Trim Actions (Length / Right / Left)*: Strips or clamps labels to specific text spans.
* **Frame All** (Hotkey: Z) / **Frame Selection** (Hotkey: F): Fit all items, or the selected ones, into the view.
* **Arrange** (Hotkey: Alt+A): Reflows all selected thumbnails cleanly into rows and columns, with customisable gaps. Allows to sort the items by File name, Version, Label, File Size, Width, Height, Age and File extension.
* **OS Open**: Opens the selected files in their default application. Hotkey: Ctrl+O
* **Inspector...**: Opens the Inspector for the one selected item: every token ({label}, {variant}...), all metadata ({metadata.width}...) and the main item fields, with their values. Search filters by key or value (all words must match), Hide empty hides keys without a value, Ctrl+C / Copy Selected copies key=value lines, Refresh reads the values again. Movies also show their container tags (title, comment, encoder...) - for ComfyUI output that is `{metadata.prompt}` and `{metadata.workflow}` (the JSON ComfyUI embeds; some save nodes put it into `{metadata.comment}`), plus the short `{metadata.prompt_text}` and `{metadata.negative_text}`: the positive / negative prompt text found through the sampler. Once an item is assigned to an AYON folder and task (by hand, Auto Assign or Guess Assign), the attributes of that folder and task, and of the project, are added too: `{metadata.ayon_folder_frameStart}`, `{metadata.ayon_project_client_name}`, `{metadata.ayon_folder_frameEnd}`, `{metadata.ayon_task_fps}`, `{metadata.ayon_folder_resolutionWidth}`... (empty attributes are left out; they go when the assignment is cleared or changed), so a Check can compare the item's frame range with the shot's, e.g. `{frame_start}` equals `{metadata.ayon_folder_frameStart}`. They are tokens like any other (Checks, Item Info, CSV columns); the All Tokens column shortens long values, the Inspector shows them in full. Only with exactly one item selected - a main item selected together with its paired reviews (Show Reviews) counts as one and shows the main item; also in the spreadsheet context menu. Hotkey: Ctrl+I
* **Open Review Video in System Player**: Launches the transcoded review in the default OS player.

#### 🎨 Thumbnail Item Indicators
  * Red Rectangle indicates disabled item, green rectangle indicates enabled item
  * Bright Green Rectangle indicates item that has AYON folder and task assigned
  * Top left corner indicates publish status, green for successfully published, red for failed publish.

---

### 📊 Spreadsheet Panel (Table Sheet)
A structured spreadsheet layout detailing metadata, conversion tasks, and validation results.

#### 🎛️ Header Controls
* **Selected Only Button**: Filters the table rows to show only the items highlighted in thumbnail or filter view.
* **Enabled Only Button**: Filters rows to show only active (non-disabled) items.
* **Version Check & Fix**: Validates versions against the AYON database and attempts automatic conflicts resolution (controlled by preferences).
* **Check Duplicities**: Scans spreadsheet records to highlight name collisions.
* **After an AYON assignment** (by hand, Auto Assign, Guess Assign) the Version Check and the Duplicate Check run by themselves, if *Check Versions* / *Check Duplicates* (next to Export / Publish) are on. They are quiet: a window opens only when a version already exists in AYON or items are duplicates. The Version Check looks for the product under the name AYON gives it (the project's product name templates) as well as IngestDesktop's own name.
* **Enable/Disable Selected**: Toggles items between active and ignored (disabled) states.
* **CSV Button**: Switches the view to CSV preview mode. (controlled by preferences)
* **Show Grouped**: Sorts the rows by group and colours each group. While it is on, the *Group By* column becomes **Group Name**: the name of the group definition (Preferences > Grouping) the item's group matched, `-` when none matched. Hover the cell to see both the Group Name and the Group By key.
* **Add Comment**: Mass-appends custom comments or pipeline notes to all selected items. For CSV mode.
* **Row Height Slider**: Scales row spacing using a quadratic slider to size image thumbnails.

#### 📂 Header & Row Context Menus
* **Horizontal Header Context Menu**:
  * *Show All Columns*: Instantly restores visibility of all columns.
  * *Column List Toggles*: Individually toggles the hidden state of each spreadsheet column (File Path, Label, Variant, Product, Category, Version, Codec, etc.).
* **Row Context Menu**: Enable/Disable Selected (Ctrl+D), Rename... (F2), Label Tools (Reset Label, Add Prefix / Suffix, Search and Replace, Trim), Inspector... (Ctrl+I, one row only).

---

### 🤖 AYON Panel
Displays AYON folder and task hierarchy. Allows to assign items to AYON folders and tasks.

#### 📂 Controls
* **Project**: Displays AYON Project list.
* **Refresh**: Re-read the AYON Hierarchy.
* **Create** (button menu; also when you right-click a folder): add folders and tasks to the AYON project, as in the AYON web app.
  * **Where they are made**: in **ftrack** when ftrack is set up (Preferences > Secrets) and reachable - the ftrack sync brings them to AYON, and the panel waits for that (up to 2 minutes) and refreshes. Otherwise in **AYON directly**; the log says why ftrack was not used (not set up, the ftrack_api module missing - run `uv sync`, not reachable, or the project / a type not found in ftrack). Folder types map to the ftrack object types of the same name (Asset -> Asset Build).
  * **Add Folder(s)...**: Parent folder, Type, Label - or with **Sequence** on a numbered run: **Prefix** (the parent's name and `_` in front), **First Name**, **Second Name** (gives the step), **Count**: `sq020_sh200`, `sq020_sh210`, 10 makes `sq020_sh200 ... sq020_sh290`. **Create more** keeps the window open. Folders that exist already are skipped. **Entity template**: pick one to apply it to every new folder in the same go (its tasks on the folder, its folders below it); *(no template)* by default.
  * **Add Task(s)...**: one or more task names (comma separated) and a task type, on the folder - optionally also on every folder of a type (e.g. Shot) below it. Tasks that exist are skipped.
  * **Entity templates** - reusable sets of folders and tasks, like AYON's: **Create Entity Template from Folder...** (right-click a folder: Template name, scope Studio or this project, Overwrite existing, Children only = the folder's tasks and child folders), **Apply Entity Template...** (Template, Fields to apply: Folders / Tasks, On conflict: **Skip** leaves an existing folder alone, **Merge** keeps it and adds what is missing - nothing is ever deleted or renamed), **Manage Entity Templates...** (edit one as JSON, delete). A template's tasks go on the target folder, its folders below it.
  * **Reveal in Ftrack / Reveal in AYON Overview / Reveal in AYON Products** (right-click a folder or a task; a product version: Ftrack and Products): opens the entity in the default browser - AYON at `<server>/projects/<project>/overview|products?...&type=...&id=...` with the entity selected, ftrack's task view with the entity open (`#entityId=<id>&entityType=task&slideEntityId=<id>&slideEntityType=task&itemId=projects&view=tasks`) by the entity's ftrack id (synced from ftrack; a version without one opens its task). Whether you are logged in there is not checked.
* **Assign**: Assign AYON folders and tasks to the selected items (or all) whose names, parsed by the Auto-Assign rules in Preferences, match exactly. Names without a match stay unassigned.
* **Assigned by hand is golden**: an item you assign yourself (double-click a task or product with items selected, or confirm a row in the Guess Assign popup) keeps its folder/task - Assign and Guess Assign never change it. The AYON Path cell's tooltip says how an item was assigned; paths that were only guessed are amber.
* **Guess Assign**: Works on the selected items, or on all items when nothing is selected - always skipping golden (hand-assigned) ones. Review movies are never matched or guessed themselves: a review paired by name gets its footage's assignment automatically, and the review movie of a group copies it from the group's footage. Exact matches are assigned first; every other item gets a row in the **Guess AYON Folder, Task, Variant** window (AYON is the source of truth - every item is offered existing folders, best guess first):
  * **Folder** (checkbox + File name / Label / Path / Auto-Assign rules, and **Parts**): where the folder name is looked for. File name and label are split into parts at `_ - .` and at an uppercase letter between lowercase ones (`plateBg` -> `plate`, `Bg`); the path is split at `/` and `\`. Parts: `1` = first, `-1` = last, several are joined (`2 3` -> `edit01_sh040`); empty = try every part and pair of parts. The Parts column shows the split, the used parts as `<n:...>`. Defaults: Folder from **Label**, Parts `1 2`, Task by **name**, Variant **parsed**, Only under `/shots`. With Folder From set to empty (Auto) in Preferences, the Auto-Assign rules are used when the active preset's name starts with the AYON project name.
  * **AYON paths**: *Only under* - guess only folders under this AYON path (e.g. `/assets/props`; the leading `/` is added if you leave it out); *Skip* - never guess folders under these paths, space separated (e.g. `/edit /assets`). The *Other folder...* list still shows every folder, for picking by hand.
  * **Task** (checkbox + Task type / Task name, **Values**): the first wanted task the folder has, else its first task.
  * **Variant** (checkbox + Parsed / Variant User / Pick from AYON task): the variant to publish with. *Parsed* with **Parts**: those parts of the folder's text (file name / label / path, the label for Auto-Assign rules) make the variant, e.g. `2 3` -> `plate_bg`; they are marked `{n:...}` in the Parts column (empty: the item's parsed variant). *Variant User* with **Value**: the value for every row (empty: each item's own Variant User); *Pick* offers the variants already published under the item's AYON task. The variant is read out of each product name with the project's AYON product name templates (core settings, *Product name profiles*): with `{productType}{Task}{Variant}`, `renderLgtUtils` under task `lgt` is variant `Utils`. When the settings cannot be read, a task name right after the product type is taken off. The most probable variant is picked by looking for its words in the item's file name, label and last folders (`Utils` fits `..._utilities`, `PlateBg` fits `plate_bg`); rows with the same AYON folder, task and version get different variants where there are enough (the row without a matching word gets the one left over). A variant you choose by hand stays, and the other rows of its group move away from it. The same applies when you double-click a product in the AYON panel. The field shown follows the option picked.
  * The window opens with every row ticked; guessing again (changing a rule) keeps your ticks. Rows can be selected (click, Shift+click, Ctrl+click) and ticked or unticked together with **Tick Selected** / **Untick Selected**. Click a column name to sort the rows by it (click again to reverse). The **Label** column shows each item's label.
  * Changing a rule guesses all rows again. **Pick a folder by hand** in a row (or *Other folder...* for the full list): the window finds the folder rule that agrees with your picks and guesses the other rows again with it. Rows you picked by hand are assigned as golden; the others as guessed (amber). The rules are remembered for the next time.
* **Search**: Allows to search for folder / task name, task type, task status or assignee
* **Assigned Only**: Only displays folders and tasks assigned to items
* **Show Thumbs**: Displays thumbnails for AYON folders (currently broken)
* **Clear All Assignments**: Remove AYON folder and task assignment from all items.

#### 📂 Task Tree Hierarchy - Context Menu
Note that only one folder & task can be selected in the AYON hierarchy
* **Assign path to selection**: Binds AYON folder and task assignment to item selection. Doubleclick also works.
* **Unassign path**: Dissolves bindings of folder and task assignment.
* **Select assigned items**: Select items assigned to the folder and task

#### 📦 Products Panel
* Renders a list detailing all existing **Products** under the active AYON task.
* Allows filtering by product type
* Displays last version

* **Double-Click Product**: This will assign folder and task, and also rename the label of selected item(s) to match the doubleclicked product.

#### 🎞️ Representations Panel
Displays representations of the last version selected in the Products Panel above

* **Collapse Checkbox**: When enabled (default), collapses representations to show only the highest version for each representation name.
* **Columns**: Displays *Name* (typically extension), *Version*, *Status*, and *File Path*
* **Double-Click Representation**: Executes the **OS Open** action to open the file with the default system application.
* **Representations Context Menu**:
  * *Reveal in Filesystem*: Opens File Explorer with the selected representation file
  * *OS Open*: Opens representation file with default app.

---

### 📥 Export CSV Button
Compiles all active rows and formats their settings (delimiters, columns) using parameters configured in preferences, saving a CSV spreadsheet that can be used for AYON Traypublisher

### 📥 Publish Ayon Local
Exports CSV file, runs AYON Traypublisher, checks the publish results. Can also write the Ingest Log, generate Ingest Report, and change status of versions and tasks.

### 📥 Publish Ayon Deadline
Like **Publish Ayon Local** (same validation and the same Ingest Log CSV), but the publish runs on the Deadline farm:
* The CSV is split by group (the group key, Preferences > Grouping): each group - one AYON version with its representations - gets its own CSV and its own Traypublisher job (`ayon_console addon traypublisher ingestcsv`). Items without a group are a job each; a paired review goes with its footage.
* **Explore Job Output** (Ctrl+O in the Deadline Monitor): a publish job opens the version folder AYON publishes the group's main item to - worked out from the project anatomy (roots and the publish template that the core *template name profiles* pick for Traypublisher), e.g. `.../shots/sq01/sh010/publish/render/renderCompMain/v001`; the Ingest Check job opens the folder of the ingest log CSV and the PDF report.
* All jobs are submitted in one Deadline **batch** (*IngestDesktop publish <project> <time>*), with a progress bar; Cancel stops after the current job.
* **Ingest Check on the farm** (Preferences > Deadline, on by default): the batch gets one more job, *AYON Ingest Check*, that waits for the publish jobs (it also runs when some failed). It checks in AYON that every row arrived, sets the version / product / task statuses, adds the Check column to the Ingest Log CSV (renamed _checkedOK / _checkedFailed / _checkedMixed) and writes the PDF report next to it - so **IngestDesktop can be closed** after submitting. It runs `ayon_console <job folder>/_farm_check/ingest_check_job.py farm_check.json`: the script, the few logic modules it uses and the thumbnails are copied into the job folder, so the farm needs no IngestDesktop install. When a Publish CSV Folder is set, the Ingest Log CSV is written there too (the farm must reach it). If IngestDesktop stays open, it shows the result when the check job is done; if the check job fails, it checks itself.
* With the farm check off, IngestDesktop checks the farm every few seconds (Preferences > Deadline > *every N s*); when every job of the batch has completed or failed, the Ingest Check and the PDF report run on the whole Ingest Log, as after a local publish (keep the app open).
* Preferences > Deadline > *Publish Ayon Deadline*: **AYON Console on the farm** (the ayon_console path the farm machines use; empty = this computer's), **Publish CSV Folder** (a shared folder the farm can read; empty = next to the Ingest Log, which may be local), **Publish Pool / Group** (empty = the review jobs' ones), **Publish Timeout** (a job still running after this many minutes fails instead of rendering forever; default 60), **Pass AYON / Ftrack credentials** (on by default, as in SubmissionHelper: AYON_USERNAME / AYON_API_KEY and the Ftrack ones as job environment variables, so ayon_console on the farm is logged in; Deadline shows them to everyone who can open the job - switch it off when the farm machines are logged in to AYON themselves).
* Every job gets `AYON_HEADLESS_MODE=1` and `AYON_SERVER_URL`. On a farm machine where AYON has no stored login, ayon_console would otherwise open a login window nobody sees and the job would never finish; headless it fails with a message in the job's log instead.

### 📥 Process Reviews on Deadline
Sends the review conversions to the Deadline farm - of the selected items, or of all items when nothing is selected - one CommandLine job per item. The same button is in the **Conversion Queue** popup, where it sends the selected rows (all rows when none is selected).
* Items already on the farm, review movies and mp4s that are their own review are skipped.
* Submitting runs in the background with a progress bar (*Submitted 3 / 12*); **Cancel** stops after the current job. The window keeps working meanwhile. Each job's Deadline job ID is kept (Conversion Queue > Details).
* While items are on the farm, the Conversion Queue button is orange (*N on Deadline*) and their rows say *On Deadline*.
* **The farm is checked by itself** (Preferences > Deadline > Finished reviews, every 30 s by default): a review file that exists and has stopped growing turns the item **Done** - the review shows up, the views refresh; a job Deadline reports as Failed turns it **Failed**, and so does a job Deadline finished without writing the file. When the last one is back the folder is rescanned (Rescan after conversions). The check also resumes when a project with items on the farm is opened.

---


## ⌨️ Hotkeys
F1 shows them in the app too; context menus list the hotkey next to each item that has one.

| Key | Where | Action |
|---|---|---|
| Ctrl+A | anywhere | Select all (in the panel under the mouse) |
| Ctrl+D | anywhere | Enable / disable the selected items |
| F2 | anywhere | Rename: one item -> Rename window (label, variant, version, comment); several -> Sequence Rename |
| Ctrl+I | anywhere | Inspector for the one selected item |
| Ctrl+G | anywhere | AYON panel: Get Repre of the lowest selected level - representation, else product, else task, else folder(s) |
| Alt+click / Alt+drag | canvas | Select / move one item of a pair (main or review) alone - the pair is unlocked for that click; a plain click links it again. Alt+rubber band selects only what is inside |
| Ctrl+O | canvas, file panel | Open the selected files in their default application |
| Space | canvas, spreadsheet | Maximize the panel under the mouse |
| Z / F | canvas | Frame all / frame the selection |
| + / - | canvas | Zoom in / out |
| Alt+A | canvas | Arrange |
| Ctrl+N / Alt+N | canvas | Add text note / add backdrop |
| D | canvas | Draw mode |
| Del | canvas, file panel | Delete selected notes, backdrops, drawings or AYON items |
| Alt+Up / Alt+Down | canvas | Next / previous version of a version stack (with Ctrl: highest / lowest) |
| Ctrl+V | spreadsheet | Paste into cells |
| Ctrl+S, Ctrl+Q, Ctrl+, , F1 | menus | Save project, Conversion Queue, Preferences, hotkey guide |

---

## ⚙️ Preferences Dialog

At the top: **Show** Basic / Advanced / All (Basic = what artists usually set), a **search** box and **Changed only**. Settings that differ from their default have an orange name. Every setting with its key, level and default: [preferences.md](preferences.md).

### 📁 General Tab
* **Default Scan Folder**: Default folder loaded on application launch.
* **Presets Folder**: Path to store named configurations.
* **Ingest Log Folder**: Directory where Ingest Logs (CSV files) and optionally also Ingest Reports are stored.
* **Per Project Logging**: Creates sub-directories matching AYON project names for clean logs organization.
* **Age Calculation Source**: Toggles between checking the file's *Modification Date* or *Creation Date*.
* **Sequence Detection**: Enables grouping of frame lists into sequence summaries.
* **Version Collision Settings**:
  * *fail on existing*: Aborts publishes if the version exists. Marks versions orange in Spreadsheet.
  * *set to lowest available*: Finds the first unused version slot, and edits the version to it
* **Create Ingest Report Checkbox**: Enables a PDF report when validation finishes. Each row is drawn whole: a row that does not fit on the page moves to the next page, and the table header repeats on every page. After a publish, the result window (the Ingest Check summary, or a short note when the Ingest Check did not run) lists the **Ingest log** CSV and the **PDF report** with their paths, each with **Open** (default application) and **Reveal** (shows the file in Explorer / Finder). The buttons do not close the window; Enter opens the PDF report.
* **Timezone Offset A input**: Defines the local UTC offset to be part of the Ingest Report
* **Timezone Offset B input**: Defines the client UTC offset to be part of the Ingest Report
* **Report: Show local and client times**: Writes the Local / Client times at the top of the report (on by default).
* **Report: Show check error / warning messages**: For rows with failed Error / Warning checks, writes the messages in red / orange under the row, above the row divider (on by default).
* **Report Page**: A4, Letter or Continuous (one long page), and Landscape or Portrait. Continuous uses the A4 width of the chosen orientation.
* **Sounds**: Play a system sound with confirmations (settings saved, export, ingest finished). Off by default. While off, Windows also does not beep when you click outside an open dialog.

### 🤖 AYON Tab
* **AYON Server URL**: Target AYON database URL endpoint.
* **AYON Console Path**: Location of `ayon_console.exe` or `ayon.exe` on disk.
* **Product Name Template**: Text pattern (e.g. `{label}`) representing output naming.
* **Product Name camelCase**: Normalizes output folder targets.
* **Project Name**: Default AYON project name.
* **CSV Ingest Folder & Task**: Folder and task for Traypublisher CSV. Make sure it exists in the project.
* **CSV Preset**: AYON now allows multiple CSV configurations, make sure preset exists in project settings.
* **Ignore Validators** This option allows to ignore Traypublisher validators like frame range.
* **Do not publish rows with error** (on by default): items whose preset checks failed with Error (red rows) are left out of the publish and the exported CSV. Off: they are published anyway; the log still lists the errors.
* **Do not publish rows with warning** (off by default): leave out the items with failed Warning checks (orange rows) too.
* **Ingest Check** Enables checking if published versions actually exist in AYON. The product is looked for under the name AYON gives it: the project's product name templates (core settings, *Product name profiles*, host traypublisher) are filled with the item's product type, variant and task, e.g. `{productType}{Task}{Variant}` -> `renderLgtExplosion`; then IngestDesktop's own product name; then any product of the same type whose name reads back as the item's variant. A failed row lists the names that were tried.
* **Ingested Version Status**: Set the default status for published versions (e.g. `Pending Review`).
* **Set Product Status after Ingest Check**: set product status, same as version status
* **Set Task Status after Ingest Check**: set task status, same as version status
* **Set Neighbour Task Status after Ingest Check**: Finds the Neighbour task in the same folder, and sets it's status

### 🧩 Auto-Assign Tab
* **Set up from an example name...**: pick a typical file (the list shows the scanned files relative to the scanned folder), tick which parts are the AYON folder, task, version, sequence, episode or variant, check the preview on the scanned files and Apply - the Parse, Regex and Repl fields below are filled in for you. The regexes are simple ones written with the separators of the example, the way you would type them - e.g. the task of `sq010_sh020_comp_v003.1001.exr` is `^[^_]*_[^_]*_([^_]*)_.*$` - so files must use the same separators as the example. The parts table scrolls sideways and has, after the parts of the file name, the folders of its path: **Folder +1 / +2 / +3** (first, second, third folder below the scanned folder) and **Folder -1 / -2 / -3** (the file's own folder and the ones above it), each with its name; a folder the example doesn't have is greyed out. A role uses parts of the file name next to each other, or one whole folder. Under the parts, **Show: Results / Rules** switches the table between what each scanned file would get (default) and the rules themselves - Parse, Regex, Repl and Capitalization of every role.
* **Repl** (after each regex): `\1`, `{1}`, `{name}` and filters - `{1|upper}`, `{2|add:1000}`, `{1|pad:3}`, `{1|replace:a:b}`, `{1|slice:0:3}`, `{1|default:x}` (also lower, title, capitalize, strip, int). Python (`lambda m: ...`) only runs where install.json has `"allow_python_repl": true`.
* **Version / Folder / Task / Sequence / Episode Regex**: Regular expressions for parsing the file name.
* **Fixed Task Name**: Forces a custom task name.
* **Sequence Regex / Episode Regex**: Extracts sequence and episode strings.
* **Assign first match if more than one leaf folder name matches**: Resolves conflicts by picking the first directory leaf directory match.
* **Assign first task if folder match is found, but task match is not**: Allows to assign whatever task folder has.

### 📊 CSV Tab
* **CSV Delimiter / Quote Character**: CSV format config.
* **CSV Columns Header list**: Multi-line plain text area defining CSV column headers and corresponding string tokens.

### 🎬 Conversions Tab
* **Run Thumbnail conversion after scan**: Automates transcode immediately upon scanner finishes.
* **Run Review conversion after scan**: Automates transcode immediately upon scanner finishes.
* **Skip Existing Thumbnails**: Skips conversions with existing thumbnails.
* **Skip Existing Reviews**: Skips conversions with existing reviews.
* **Sequence Thumbnail Frame**: Pick which frame (First/Second/Middle) of a sequence is picked for the thumbnail.
* **High-Res Thumbnail Size**: For thumbnail conversion. Token: {prefs_highres_thumb_size}
* **Thumbnail Location & Path**: Destination configuration (same folder, relative folder, custom path). Together with suffix and file format forms Token: {prefs_thumb_path}
* **Thumbnail Suffix**: Thumbnail is named the same as the file, suffix can be used to make the thumbnail file unique.
* **Thumbnail File Format**: Thumbnail extension (.jpg / .png).
* **Command Templates**: Custom commands for generating thumbnails from categories (stills, videos, sequences). Typically uses FFmpeg. Can be overriden by category presets.
* **Tool Paths**: Absolute targets for FFMpeg, FFProbe, OIIOTool, VFX Transcode, and OCIO configuration files.
* **Timeout seconds** Conversion is cancelled if it takes longer than the timeout. Zero turns this feature off.

### 📋 Clipboard Tab
* **Default Temp Root**: Directory folder where pasted clipboard visuals are saved. Note that paths in IngestDesktop can use environment variables in curly brackets, prefixed by dollar sign *${envvarname}*
* **Folder Template / File Prefix / Counter Padding**: Configures filenames for images pasted from clipboard.

### 🎨 GUI Tab
* **Default Grid Columns / Text Size / Thumb Size**: Configures grid scale parameters.
* **Allowed Label Characters**: Regex restricting inline label renaming characters.
* **Inline Video Player toggle**: Disable default Qt player to use OS default mappings.
* **Edge Swipe**: Moving the mouse quickly out over a window edge hides / shows the panel on that side. Off by default.
* **Item Info Placement**: Where the Item Info text sits next to the image (Top / Center / Bottom) when the canvas Info button is on. The text itself is set per category (Stills, File Sequences, Video Containers, Other, AYON Items).

### 🏷️ Stills / Sequences / Videos / Other Tabs
IngestDesktop uses 5 file categories.
* Stills
* File Sequences
* Video Containers
* Other files
* Unknown / to be ignored files
Stills, Sequences, Videos and Other are defined by the list of allowed file extensions. File sequence with only one file is considered a still.

#### 🏷️ Category Presets
**Super-preset** (at the bottom of a preset): make the review with a vfx-transcode super-preset - colour, burn-ins, slate and encode saved together in the vfx-transcode tuner. Picking one writes the Review Cmd. **Open Tuner...** starts the tuner to make or change super-presets, with the selected item loaded as its input (the selected item that uses this preset, else the first selected one); on the canvas, right-click an item > **Open in vfx-transcode Tuner** opens it on that footage.
**Use Super-preset** (next to Convert Thumbnail / Override Command): the thumbnail is made by vfx-transcode with the same super-preset as the review (`-ot` - the thumbnail only), so one super-preset sets the look of both. The file is written to the thumbnail path from Preferences (`{prefs_thumb_path}`), in its format (jpg or png; another thumbnail format falls back to the normal thumbnail command). Works only when the Review Cmd runs a super-preset (the box is greyed out otherwise); while it is on, Override Command and Thumb Cmd are not used. A super-preset with a Thumbnail area would also make a thumbnail during the review run, next to the review movie; with Use Super-preset on, that one is sent to the thumbnail path from Preferences as well (never over a paired thumbnail file). Thumbnails are still made first and the reviews after them, so the pictures show up early.
**A preset that can't work**: Convert Review on with an empty Review Cmd (Super-preset: *own command*) would fail every review. Preferences warns about it on Apply and Save (the preset is saved anyway), and so does the app when it starts or loads a preset with such a preset; `python -m core check-prefs` reports it too. Pick a Super-preset, enter a Review Cmd, or turn Convert Review off.
**A movie already in its review format** (an mp4 with Rev. Format .mp4 - a "self-review") is its own review: it gets no review file, nothing is converted for it (not in the Conversion Queue, not sent to Deadline, no review dot), and the canvas player plays the file itself. Another movie of the same group (e.g. a ProRes mov next to it) uses that mp4 as its review.
**Where reviews are written**: a review conversion (local or Deadline, with or without a super-preset) always writes to the preset's Review Loc / Rev. Path / Rev. Suffix / Rev. Format - `{prefs_review_path}` in the Review Cmd means that target. An existing review movie paired with the item (by name or its group's movie) is never overwritten; publishing and the CSV keep using it.
Stills, Sequences, Videos and Other categories can have one or more presets. Each preset has a filter (matching extension or part of the file name).
When file is assigned Category and Category Preset, it sets up many values useful for the publishing or conversions.

#### ✅ Checks (in every category preset)
A preset can have any number of checks (**Add Check** at the bottom of the preset, **Remove** on each check). Each check has:
* **Enabled** - an off check does nothing.
* **If** - when to run it, e.g. `{extension}` equals `mov`. Empty: every item of the preset.
* **Check** - what must be true, e.g. `{metadata.codec_name}` equals `prores`, or `{metadata.width}x{metadata.height}` equals `1920x1080`.
* **Error / Warning / Required for preset / Remove from preset**:
  * *Error*: when the Check is not met the item is flagged red (spreadsheet rows, tooltip, `{error}` token) and it is **not exported or published** (Preferences > AYON > Do not publish rows with error); the log lists why.
  * *Warning*: when the Check is not met the item is flagged orange (`{warning}` token); it is still exported unless Preferences > AYON > Do not publish rows with warning is on.
  * *Required for preset*: the item gets this preset only when the Check is met - otherwise the next preset of the category is tried. Use it to give e.g. ProRes movies and H.264 movies different presets.
  * *Remove from preset*: the item does not get this preset when the Check is met (e.g. the label contains `_proxy`).
* In the **File panel**, a file with failed checks has a thin red (Error) or orange (Warning) frame around its name while it is not selected; hovering the name (selected or not) shows the messages.
* **Message** (Error / Warning) - text with `{tokens}`, e.g. `{label}: codec {metadata.codec_name}, expected ProRes`. Empty: the check is described.

Conditions are *left - operator - right*; left and right are text with `{tokens}` (a token without a value is empty). Operators: equals, not equals, in, not in (the right side is a comma separated list, e.g. `mov, mp4`; a left side with commas must have every value in / none in the list), contains, not contains, starts with, ends with, matches (regular expression), < <= > >= (numbers; not a number = not met), is empty, is not empty. Text compares ignore case. No Python is run.
Checks on metadata (codec, resolution, frame rate) are run again when the metadata has been read - presets with Required / Remove checks are matched again then too, and the log says how many items got another preset. The command line (`python -m core scan`) runs the same checks and prints the messages.

### 🧷 Grouping Tab - which movies are reviews
* **Review File Extensions** (default `.mp4`, several allowed, e.g. `.mp4 .mov`): movie extensions that count as reviews.
* A movie is a **review** only when it has something to review:
  * it is paired by name with footage (e.g. `sh010_plate.mov` next to `sh010_plate.####.exr`), or
  * its group (Group by) also contains footage - an image sequence or a still - and its extension is in Review File Extensions (a group definition's *Review Repre* replaces the list for that group).
* A movie on its own, or a group of only movies (e.g. a ProRes plate delivered as `.mov`), is normal footage: always visible, not affected by the Show Reviews toggles.
* Reviews are hidden while Show Reviews is off; turning it on only shows them (the selection stays as it is). If a scan finds only reviews, Show Reviews is turned on in all panels.
* When nothing but the version is parsed for an item (no folder, task or variant), it is a group of its own - unrelated files are never grouped together (the Group By column shows `-`).
* **Do not publish group if** (in every group definition, all three on by default): **Always repres with error** (Always Repres and Always/Convert Repres), **Optional repres with error**, **Review repres with error** (Review Repre and the group's review movies). When an item of those representations has failed Error checks (preset checks, red rows), no item of the group is published or exported; the group's rows turn dark red, the log says which repre held it back and so does the Group By / Group Name tooltip.

### 🔗 Pairing (File panel)
* Select one file: the files that belong to it are marked in the list and named under it. ● = paired (by name, or the review movie of its group) - can be unpaired; ○ = made by the app for this item (thumbnail / review at the paths from Preferences) - nothing to unpair.
* Right-click > **Unpair Thumbnail**: the item stops using a thumbnail file found next to it and gets its own. A thumbnail at the app's own thumbnail path is not a pairing (use Regenerate Thumbnail instead).
* Right-click > **Unpair Review**: works for movies paired by name and for the review movie of the item's group. The movie becomes normal footage (visible with Show Reviews off) unless it still reviews other footage. Several selected files: all their reviews.
* Unpairs are remembered - a rescan does not pair them again. **Pair** (same menu) pairs a remembered movie again.
* Where they are kept: every remembered decision (Unpair, Pair, Set as Review / Thumbnail) is stored per folder in `pairing.json` next to `config.json`. A scan uses the decisions of the scanned folder only; the command line (`python -m core scan`) reads the same file, so it pairs files like the app. A saved project file keeps its folder's decisions and puts them back when opened.
* **Reset Pairing** (same menu): forget every remembered decision (Unpair, Pair, Set as Review / Thumbnail) for the selected files - the number shows how many; **Reset Pairing in Folder** forgets them for every file of the source folder. The folder is rescanned and paired by name and the preset locations again.
* **Set as Review / Set as Thumbnail** (pair by hand): click the main file, then Ctrl+click the second file - exactly two files - and right-click. A movie with a Review File Extension (Preferences > Grouping) can be set as the review, an image (.jpg, .jpeg, .png or the thumbnail format) as the thumbnail. Remembered - a rescan keeps it; an image used as a thumbnail is no longer an item of its own.

### 🏷️ Secrets Tab
**Accounts (Windows Credential Manager)** - the recommended way:
* **AYON > Sign in...**: your AYON user name and password. Only the session token is kept (in the Windows Credential Manager, for your Windows user), never the password; when the session expires, the app falls back as below and *Sign in...* asks for the password again. **Sign out** ends the session.
* **ftrack > Sign in...**: *Sign in with web browser* (ftrack sends your personal API key back to the app) or type the user name and API key. **Sign out** forgets the key.
* The server URLs come from the AYON Server URL (General tab) and Ftrack Server fields.
* Where the credentials come from, first found wins: the environment the app was started with (e.g. by the AYON launcher: AYON_SERVER_URL / AYON_API_KEY, FTRACK_SERVER / FTRACK_API_USER / FTRACK_API_KEY) > the Windows Credential Manager > the fallback fields below. The status line next to each account says which one is used.

**Fallback** (stored in `secrets.json`), used when not signed in above:
AYON API Key: for AYON authentication.
FTRACK Server, API Key and User: for FTRACK authentication. The ftrack credentials in use are passed to AYON Traypublisher (CSV publish) as environment variables.

Where they are stored: the two API keys (AYON, FTRACK) only in `secrets.json` next to the app; every other per-machine value (tool paths, server URLs, FTRACK user, Deadline...) in `install.json`. Keys are never written to `install.json`, `config.json`, presets or project files; an API key found in `install.json` is moved to `secrets.json` at start-up. Both files are git-ignored - don't commit or share them.

### 🏷️ Deadline Tab
Values used for processing Reviews on the farm.
* **Finished reviews: Check the farm every N s** (on, 30 s): how often the app looks for reviews made on the farm (the review file, and the jobs Deadline reports as Failed / Completed for your user).

---

## ⌨️ Command line (no window)

`python -m core` runs the same scan, CSV and checks as the app, with your preferences (read-only):

* `python -m core scan D:/incoming --csv D:/tmp/ingest.csv [--preset NAME] [--no-metadata]`
* `python -m core check-prefs` - preferences that can't work as they are (bad regex, value out of range...)
* `python -m core publish-command D:/tmp/ingest.csv PROJECT` - the Traypublisher command for a CSV

From Python: `from core import Session` (see core/__init__.py).
