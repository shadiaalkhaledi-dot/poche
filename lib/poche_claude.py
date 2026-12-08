# -*- coding: utf-8 -*-
"""The instructions Survey writes next to every snapshot, so ANY Claude (on any
computer, with only the exchange folder) knows what to do. Ships inside the
extension, so it reaches everyone with Poché.
"""
import json

TEMPLATE = u"""# Poché print-set snapshot: instructions for Claude

Model: {model}
Snapshot: {snapshot}
Plan to write: {plan}

You are helping organize this Revit model's print sets (View/Sheet Sets).
Poché (a pyRevit toolbar) made the snapshot; Poché > Print Sets > Organize
will load your plan, preview it, and apply it as one undo step. Nothing you
write changes the model until the person reviews and applies it.

## What the snapshot holds (JSON)
- sets[]: id, name, order (auto/manual), sheets[] (sheet ids), revisions {{revision id: sheets}},
  collections {{sheet collection name: sheets}}, other_views[]
- sheets[]: id, number, name, in_sets[], revisions[] (revision ids), collection (Revit 2025 sheet
  collection name, or null), params{{}} (every sheet parameter
  with a value: Stage, Series, Current Revision Description, issue dates...)
- revisions[]: id, sequence, number, date, description, issued, issued_to, issued_by
- naming_system: this project's naming system (its naming schedule, else stored in the model), or null.
  A code's stages list matches sheet collection names first, then Stage values.
- counts

## How to work
1. Use the naming system below exactly. Never invent codes or kinds. If there is none, stop and ask
   the person to define it (Poché > Print Sets > Naming System > blank Excel template), or to tell
   you the codes and kinds; only then write a plan.
2. Name pattern: {pattern}   (PCN / SI numbers padded to {pad} digits; a short description may follow)
3. Cross-check sets against revisions: a set usually matches one revision's sheets.
4. Mark delete only for empty sets or exact duplicates (identical sheet lists) and say why.
5. Show the person the scheme and the questionable rows before writing the plan.

## The plan (what you write back)
An .xlsx (or .csv) named exactly as "Plan to write" above, in the same folder.
One row per set, columns in this order:
  id | current_name | new_name | action | group | reason
- id: the set id from the snapshot. Matching is by id, never by name.
- action: keep, rename or delete.   group: e.g. "CPBS · PCN".   reason: one short line.
Rules Organize enforces: names unique (case-insensitive) after the change; no \\ : {{ }} [ ] | ; < > ? ` ~
in names; sets not in the plan are kept. Organize applies only what the plan says.

## This project's naming system
{system}
"""


def write(path, model, snapshot_name, plan_name, system):
    sysd = system or {}
    text = TEMPLATE.format(
        model=model, snapshot=snapshot_name, plan=plan_name,
        stage_parameter=sysd.get(u"stage_parameter", u"Stage"),
        pattern=sysd.get(u"pattern", u"{CODE} {KIND} - {ITEM}"),
        pad=sysd.get(u"pad", 3),
        system=(u"```json\n" + json.dumps(system, indent=1, ensure_ascii=False) + u"\n```") if system
        else u"None defined yet: ask the person (step 1).")
    import io
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(text)
