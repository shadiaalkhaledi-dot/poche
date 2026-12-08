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

1. Get a **read token** for this repository from Shadi.
2. Download `install/Install-Poche.bat` and double-click it. Paste the token when asked.
3. In Revit: **pyRevit → Reload**. The **Poché** tab appears.

Or from a terminal:

```
pyrevit extend ui Poche https://github.com/shadiaalkhaledi-dot/poche.git --token=<token> --persist-credentials
```

## Update

- **Poché → Help → Update**, then **pyRevit → Reload**, or
- run `Install-Poche.bat` again, or `pyrevit extensions update Poche`.

Poché does not check for updates when Revit starts: pyRevit's guidance is that extensions make no network calls on load, so Revit starts fast.

## Where files go

Snapshots and plans go to `C:\Users\<you>\Poche\exchange\` (or the `POCHE_EXCHANGE` environment variable).
They contain model data, so they never go into this repository.

## For developers

- Shared look: `lib/poche_ui.py` (see the Poché style guide).
- Print-set logic without Revit: `lib/poche_printsets.py`, tested by `python tests/test_printsets.py`.
- Works on pyRevit's IronPython 2.7 and CPython 3 engines.
