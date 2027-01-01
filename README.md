# Poché

**Building or changing a tool? Read [docs/BUILD_RULES.md](docs/BUILD_RULES.md) first** (IronPython traps, Revit API rules, Poché UI). `tests/test_scripts.py` enforces the tested ones.

Small Revit tools for pyRevit. Poché is French for *pocket*, and the architect's word for the solid fill in a cut wall: tools you keep in your pocket, and the solid stuff that holds a drawing set together.

Every tool is checked against a verified reference (Revit API 2025, the Revit SDK samples, Autodesk's help, the pyRevit docs). **Poché tab → Help → About** lists the sources and which tool relies on which.

## Tools

| Panel | Tool | What it does |
|---|---|---|
| Help | About | Sources, versions and the tool trace |
| Help | Update | Pulls the latest Poché from GitHub, then Reload |
| Sheets | Print Sets ▼ Survey | Read-only list of every print set and its sheets (collapsible), with revisions and sheet collections. Saves a snapshot for planning. |
| Sheets | Print Sets ▼ Organize | Rename, prefix, suffix, find & replace, tidy or delete print sets, by hand or from an Excel plan. Preview, progress bar, one undo step, all-or-nothing. |
| Sheets | Print Sets ▼ Create from Revision | Pick a revision (searchable); one window with Prefix · Name · Description, suggested from the revision, its sheets' collection or Stage, and the project's naming system. Codes and kinds are one-click chips; typing anything also works. |
| Sheets | Print Sets ▼ Naming System | This project's naming system, defined by a person (never guessed): in Excel, or in a key schedule `POCHÉ - NAMING SYSTEM` edited in Revit. Its codes and kinds become chips wherever print sets are named. |
| Sheets | Rename Views | Views on sheets become `<prefix> - <current name>`, one prefix per sheet collection typed in a table. The current name goes into Title on Sheet first (only where it's empty), so sheets print the same. Preview, one undo step. |
| Sheets | Detail Starter | Pick a door or wall type and a sheet. Check what the notes say (new ones go in the project's keynote file through the Keynotes tool), look at the sheet, then get the drafting views at scale and Fine, the details, element keynotes on the parts and the keynote list. Says which families to load and which parts aren't shared. One undo step. |
| Sheets | Detail Keynotes ▼ Check Notes | Step 1, for a detail that is on your sheet already. Lists the notes it needs, by its detail file. Change, clear or keep each one; the new ones go in the project's keynote file through the Keynotes tool. |
| Sheets | Detail Keynotes ▼ Place Keynotes | Step 2. Element keynotes on the parts of the detail in the open view, with a preview and one undo step. Names the parts that aren't shared yet, and leaves keynotes that are there alone. |
| Sheets | Revisions ▼ Combine Clouds | Adds one new cloud per view, on a revision you pick or a new one, made from the outlines of the chosen revisions' clouds. Never deletes, moves or re-assigns existing clouds or revisions. Whole project or some sheets. Preview, one undo step. |
| Sheets | Revisions ▼ Wrap Clouds | Same, but the new cloud is one rectangle around all of them in that view (5 mm clear on paper); the preview shows each wrap's printed size. |
| Sheets | Sheet Clash | Read only. Checks the sheets in the host and every loaded link: same number in two models of one discipline, sheets outside collections, issue revisions that don't match the issued run or print set, and more. Each run is kept (runs/*.json); the history Excel and the page data are rebuilt after every run. |
| Sheets | Issue Check | Read only. Press before issuing: one revision and its print set. Shows sheets missing from the set, sheets on another current revision, clouds on the wrong revision or with no tag or sheet, views that would print a working name, and sheet numbers used twice. Saves nothing. Sheet Clash looks at every sheet in every model instead, any day. |
| Families | Wall and Ceiling ▼ Survey Types | Read only. Lists every wall, ceiling, floor and roof type: layers, materials, rating, marks, and how often each is placed. Saves it all in one file in `exchange\types`. |
| Families | Wall and Ceiling ▼ Bring In Types | Adds the wall and ceiling types you pick to this project, from another open project or from your own list file (`Downloads` or `exchange\types`). From a project it asks for the phase, and offers only what is built in it. Door families are saved in `exchange\families\from projects`, to load by hand. A type that is already here is never changed. Preview first, one undo. |
| Families | Wall and Ceiling ▼ Correct Types | Corrects types, such as a rating, a name or how thick a layer is, from a list of fixes made for that project (`Downloads` or `exchange\types`). Changes a field only where it still says what the list expected. Preview first, one undo, read back. |
| Families | Material Look | Copies the look of a material in a linked model to one of your own: shading colour, transparency, and the surface and cut patterns with their colours. The keynote comes along; the preview shows what its code says in this project's keynote file, and asks when it is missing or says something else. Click a linked wall to see every material on it with its hatch, or pick from the list. It asks before taking a pattern of yours away. Your material keeps its name and its rendered look. A pattern you don't have is added; one with the same name and other lines is never changed. Before and after preview, one undo. |
| Families | Survey Doors | Read only. Lists the doors by how they are made: family, the leaf and frame picked in it, sizes, materials, ratings and wall, with how many of each. Saves it all in one file in `exchange\doors`. |
| Families | Study Schedule | Read only. Reads one schedule: which fields are shared, project or built-in parameters, with their ids, the filters and the sorting. Then checks every placed family: which fields it lacks and which filter keeps it out. Saves it all in one file in `exchange\schedules`. In an open family it adds the shared fields that the studied schedule needs from it, and picks the short codes they print, such as a panel type: asked first, one undo step. It makes the empty family that carries a code; you load it. |
| Families | Schedule Values | Shows what a studied schedule prints for the selected thing, such as its material and finish, and changes what you type: asked first, one undo step. A material name that is new renames the material in use, so it keeps its look. In an open family it sets what a new one starts with. |
| Families | Family Builder ▼ Build Family | Builds a family from an approved build file, tries every test size and saves a report. In a pivot door leaf with its plan swing loaded, it also places that swing: locked to the hinge and the face, linked to the width and the thickness, tested, and with the leaf hidden in plan if you want. In a door whose panels hold a swing, it hides everything else in plan. In a pair of pivot doors with its elevation lines loaded, it places them in front of the leaves in elevation: locked, linked to the sizes and ticks of the door, and tested. Nothing is loaded or saved for you. |
| Families | Family Builder ▼ Load Parts | Loads the parts Poché saved into the open family, over the old ones: one confirm that names each file, one undo. It reads every link and tries every size before and after, and undoes all of it if a part stops following. Never a backup file, and it doesn't save. The first run is in a copy with TRIAL in its name. |
| Families | Family Builder ▼ Family Library | Two tabs. Families: every family, its version, whether it passed and is saved, and whether this project holds an older one; it only looks. Walls: the P, S and W wall types, one concrete wall and one block wall, of this project, the other open projects and the saved Survey Types files, drawn to one scale with its layers, materials, rating, STC and what in it doesn't agree. Help me choose is for someone who doesn't know the marks: pick a stud size and a rating, then the picture that looks like the wall; it says how the mark reads and shows which build-ups no wall has. Missing ones without a rating can be made from this project's own walls, one or several ticked ones at once, with the STC of the 2023 Alberta code where its table has the wall. The ticked ones are copied in from the open project that has them, with their materials. Preview first, one undo; a type that is already here is never changed. |
| Rooms | Door Check | Read only. Compares the doors with the project's own door schedule: marks missing or used twice, empty columns, values written two ways, and fire ratings that don't fit with the wall's or the other doors'. Shows a door in Revit or saves the list to Excel. It doesn't check the building code. |

## Install (Windows, pyRevit already installed, no admin rights)

Poché is shared like the DIALOG DT Crash Kit: a synced folder plus a one-click registration.

1. Open the shared **Poche** OneDrive folder and click **Add shortcut to My files**.
2. In the synced folder, double-click **Add-Poche-to-Revit.bat**.
3. In Revit: **pyRevit → Reload**. The **Poché** tab appears.

Owner: `admin/Publish-Poche.bat` (one click) commits and pushes to GitHub, then copies the
extension into the shared folder (never `.git`, `admin`, `tests`, `docs`, `exchange`, `sources`).
Colleagues get it the next time Revit starts.

Optional, for people who should install from GitHub instead: `install/Install-Poche.cmd`
with a read key made by `admin/New-Poche-Key.cmd`. The key register lives in the owner's
OneDrive (`Poche-admin`), never in this repository, because it holds names.

## Update

- Shared-folder installs: nothing to do. When the folder syncs, **pyRevit → Reload**.
- GitHub installs: **Poché → Help → Update**, then Reload.

Poché does not check for updates when Revit starts: pyRevit's guidance is that extensions make no network calls on load, so Revit starts fast.

## Where files go

All Poché windows share one design (`lib/poche_dialogs.py`): option cards, a searchable list, text fields with naming chips. Esc closes, Enter accepts.

Survey also copies a ready-made request for Claude to your clipboard; the plan format is in `docs/PLAN_FORMAT.md`.

Snapshots and plans go to `C:\Users\<you>\Poche\exchange\` (or the `POCHE_EXCHANGE` environment variable).
They contain model data, so they never go into this repository.

## For developers

- Shared look: `lib/poche_ui.py` (see the Poché style guide).
- Print-set logic without Revit: `lib/poche_printsets.py`, tested by `python tests/test_printsets.py`.
- Works on pyRevit's IronPython 2.7 and CPython 3 engines.
