# -*- coding: utf-8 -*-
"""Families > Schedule Values.  Changes the texts and materials that a studied schedule prints (lib/poche_schedule_values.py): one transaction, after a
yes. Never script.exit() after the change is kept, because Revit would undo it."""
__title__ = "Schedule\nValues"
__doc__ = (u"Shows what the schedule prints for the thing you selected, such as its material and finish, and lets you type something else. "
           u"In an open family it sets what a new one starts with.\n\n"
           u"Use when: a schedule shows the wrong material or finish code.\n"
           u"Changes in the model: only what you typed, after your yes, in one undo step. A new material name renames the material in use.")

import io
import json
import os
import time

from pyrevit import revit
import poche_dialogs as D
import poche_fields as F
import poche_fields_family as A
import poche_schedule_values as V
import poche_ui as ui
from poche_names import name_of

doc = revit.doc


def say(title, message, detail=None):
    D.notice(title, message, detail=detail, eyebrow=u"Schedule", section="families", ok=u"Close")


def selected():
    """the selected elements, each one's outermost part, once"""
    found = {}
    for i in revit.uidoc.Selection.GetElementIds():
        e = doc.GetElement(i)
        while getattr(e, "SuperComponent", None) is not None:
            e = e.SuperComponent
        if e is not None and e.Category is not None:
            found[u"%s" % e.Id] = e
    return list(found.values())


def main():
    if doc is None:
        return say(u"Open a project first", u"Open the project or the family, then click Schedule Values.")
    folder = os.path.join(ui.exchange_dir(__file__), "schedules")
    have = [d for _, d in A.studies(folder)]
    if not have:
        return say(u"Study the schedule first", u"In a project, open the schedule and click Study Schedule. Then come back here.")
    if doc.IsFamilyDocument:
        category, place = A.category_of(doc), V.Family(doc)
        what = doc.Title
        if not place.things:
            return say(u"This family has no type yet", u"Make one type in Family Types first.")
    else:
        chosen = selected()
        kinds = sorted(set(name_of(e.Category) for e in chosen))
        if len(kinds) != 1:
            return say(u"Select it first", u"Click the thing in a plan or 3D view, such as a door. Then click Schedule Values again."
                       + (u" You selected more than one kind: %s." % u", ".join(kinds) if kinds else u""))
        category, place = kinds[0], V.Placed(doc, chosen)
        what = F.plural(len(chosen), u"selected element")
    have = [d for d in have if d["category"] == category]
    if not have:
        return say(u"No studied schedule lists %s" % category, u"Open that schedule in a project and click Study Schedule first.")
    which = 0
    if len(have) > 1:
        which = D.pick([(i, None, d["schedule"], u"%s \u00b7 %s" % (d["model"], d["read"])) for i, d in enumerate(have)],
                       u"For which schedule?", button=u"Next", noun=u"schedules", eyebrow=u"Schedule", section="families")
        if which is None:
            return None
    study = have[which]
    rows = V.read(place, study["fields"])
    if not rows:
        return say(u"Nothing to change here", u"%s has no text or material that %s prints and that can be changed." % (what, study["schedule"]))
    start = dict((f["guid"], now[0] if len(now) == 1 else u"") for f, now in rows)
    typed = D.fill_in([(f["guid"], f["heading"] or f["name"],
                        f["name"] + (u" \u00b7 a material's name" if V.is_material(f) else u"") + (u" \u00b7 not all the same now" if len(now) > 1 else u""),
                        start[f["guid"]]) for f, now in rows],
                      u"What should the schedule print?", message=u"%s, in %s. Change only what is wrong." % (what, study["schedule"]),
                      column=u"Prints", first=u"Column", eyebrow=u"Schedule", section="families")
    if typed is None:
        return None
    wants = [(f, typed[f["guid"]]) for f, _ in rows if typed[f["guid"]] != start[f["guid"]].strip()]
    if not wants:
        return say(u"Nothing changed", u"Everything stays as it is.")
    try:
        wants, renames = V.plan(place, wants)
    except V.ValuesError as ex:
        return say(u"That can't be done yet", u"%s" % ex)
    now = dict((f["guid"], u", ".join(x or u"empty" for x in n)) for f, n in rows)
    lines = [u"%s: %s \u2192 %s" % (f["heading"] or f["name"], now[f["guid"]], words or u"empty") for f, words in wants]
    lines += [u"The material %s is renamed to %s. It keeps its look." % (old, new) for _, old, new in renames.values()]
    ask = u"One Ctrl+Z takes it back."
    if renames:
        ask = u"Everything else in this %s with that material shows the new name too. %s" % (u"family" if doc.IsFamilyDocument else u"project", ask)
    if doc.IsFamilyDocument:
        ask += u" It counts for new ones. Those already placed keep their own. The family isn't saved."
    if not D.confirm(u"Change %s?" % what, ask, yes=u"Change", detail=u"\n".join(lines), eyebrow=u"Schedule", section="families"):
        return None
    done = V.change(place, wants, renames)
    done.update(model=doc.Title, schedule=study["schedule"], asked=lines, what=what)
    path = os.path.join(folder, u"Values set %s.txt" % time.strftime("%Y-%m-%d %H%M%S"))
    try:
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps(done, indent=1, sort_keys=True, ensure_ascii=False))
    except Exception as ex:
        path = u"The report couldn't be saved: %s" % ex
    if done["broke"]:
        said = (u"Everything was undone." if done["undone"] else u"Press Ctrl+Z once." if done["kept"] else u"Close this file without saving.")
        return say(u"It didn't work", u"%s Send the report to Claude." % said,
                   u"\n".join([u"%s%s" % (done["at"] + u": " if done["at"] else u"", done["broke"]), path]))
    say(u"It's changed", u"Save the family and load it into the project." if doc.IsFamilyDocument else u"Look at the schedule.", u"\n".join(lines + [path]))


main()
