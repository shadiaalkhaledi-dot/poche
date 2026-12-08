# Poché roadmap

## Rule
Everything in Poché works without Claude. Claude features are optional add-ons, never required.

## Now
- Help: About, Update
- Sheets > Print Sets: Survey (read-only, snapshot), Organize (rename / prefix / replace / delete, preview, one undo)
- Shared like the DIALOG DT Crash Kit: synced OneDrive folder + Add-Poche-to-Revit.bat; Publish backs up to GitHub

## Later: Claude connection (optional add-on)
pyRevit's experimental Agent Runtime (MCP server, `pyrevit mcp`) can let Claude read the live model
and propose changes that are approved in Revit (pyRevit docs: agent-runtime.md).
Before enabling, per machine:
- ask DT; it changes shared pyRevit settings and may be locked by an administrator
- check the project's confidentiality rules: whatever Claude reads leaves the machine
- start read-only (`policy readonly`); Organize keeps doing the changes
Poché's role then: ship agent skills / helpers (e.g. reuse lib/poche_printsets.py) so Claude follows
the same tested rules as the buttons. The buttons stay the main way to use Poché.
