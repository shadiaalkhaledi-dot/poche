# Poché

Small Revit tools for pyRevit. Poché is French for *pocket*, and the architect's word for the solid fill in a cut wall: tools you keep in your pocket, and the solid stuff that holds a drawing set together.

Every tool is checked against a verified reference (Revit API 2025, the Revit SDK samples, Autodesk's help, the pyRevit docs). **Poché tab → Help → About** lists the sources and which tool relies on which.

## Tools

| Panel | Tool | What it does |
|---|---|---|
| Help | About | Sources, versions and the tool trace |
| Help | Update | Pulls the latest Poché from GitHub, then Reload |
| Sheets | Print Sets ▼ Survey | Read-only list of every print set and its sheets (collapsible). Saves a snapshot for planning. |
| Sheets | Print Sets ▼ Organize | Rename, prefix, suffix, find & replace, tidy or delete print sets, by hand or from a plan CSV. Preview first; one undo step; all-or-nothing. |

## Install (Windows, pyRevit already installed)

1. Shadi sends you a link to **Install-Poche.cmd** and a **key**.
2. Run the installer. A small Poché window asks for the key: paste it, click **Install**.
3. In Revit: **pyRevit → Reload**. The **Poché** tab appears.

Making keys (owner only): run `admin/New-Poche-Key.cmd`. It asks who the key is for, opens
GitHub's token page pre-filled (read-only, expiry), tests the new key, and copies a
ready-to-send message. It logs name, date and the key's last 4 characters, never the key.

## Update

- **Poché → Help → Update**, then **pyRevit → Reload**, or
- run `Install-Poche.bat` again, or `pyrevit extensions update Poche`.

Poché does not check for updates when Revit starts: pyRevit's guidance is that extensions make no network calls on load, so Revit starts fast.

## Where files go

Survey also copies a ready-made request for Claude to your clipboard; the plan format is in `docs/PLAN_FORMAT.md`.

Snapshots and plans go to `C:\Users\<you>\Poche\exchange\` (or the `POCHE_EXCHANGE` environment variable).
They contain model data, so they never go into this repository.

## For developers

- Shared look: `lib/poche_ui.py` (see the Poché style guide).
- Print-set logic without Revit: `lib/poche_printsets.py`, tested by `python tests/test_printsets.py`.
- Works on pyRevit's IronPython 2.7 and CPython 3 engines.
