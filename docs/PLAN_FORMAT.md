# Poché print-set plan format (for Claude or anyone)

**Print Sets ▼ Survey** saves `printsets_<model>.json` in the exchange folder.
**Print Sets ▼ Organize → Load a plan** reads `printsets_<model>_plan.xlsx` (or `.csv`).

## Snapshot (JSON), what Claude reads
- `sets[]`: `id`, `name`, `order` (auto/manual), `sheets[]` (sheet ids), `other_views[]`
- `sheets[]`: `id`, `number`, `name`, `in_sets[]`, `params{}` (every sheet parameter with a value:
  revision, issue date, package fields…)
- `counts`: sets, sheets, sheets_in_no_set, empty_sets

## Plan (.xlsx, or CSV), what Claude writes back
One row per set. Columns, in this order:

| column | meaning |
|---|---|
| `id` | the set's id from the snapshot. **Matching is by id, never by name.** |
| `current_name` | the name in the snapshot (for people reading the file) |
| `new_name` | the proposed name (same as current when nothing changes) |
| `action` | `keep`, `rename` or `delete` |
| `group` | the category, e.g. `PCN`, `SI`, `Issued set`, `Ceiling Ph1`, `Archive` |
| `reason` | one short line: why this name / group / delete |

Rules Organize enforces (so plans should respect them):
- names must be unique (case-insensitive) after the change; deleting a set frees its name
- no `\ : { } [ ] | ; < > ? `` ~` in names
- a set not listed in the plan is kept as is
- nothing is applied until the person previews and approves it; it is one undo step

## How to propose a scheme
1. Group the sets by what they are for, using sheet parameters (revision descriptions, issue
   dates, numbering ranges), not names alone.
2. Propose one naming pattern per group, e.g. `[ISSUE] - [PURPOSE] - [ZONE]`, and show it before
   writing the CSV.
3. Mark sets for `delete` only when they are empty or clearly superseded, and say why.

## Project naming system (stored in the model)
`{CODE} {KIND} - {ITEM}`. CODE per workstream, found from keywords in the revision description first,
then the sheets' Sheet Collection (Revit 2025+), then their Stage (wildcards like `ZONE - *` allowed; a code's matches can list collection names and Stage values). KIND: PCN and SI take a number (padded to
3 digits); BID, IFC and REC are word kinds (tender/bid, IFC/conformance, record); anything else ISS.
Each project has its own system, always defined by a person (Excel template or a file; Poché never guesses):
Print Sets > Naming System. A prepared file
`poche_system_<model>.json` in the exchange folder can be imported once.
