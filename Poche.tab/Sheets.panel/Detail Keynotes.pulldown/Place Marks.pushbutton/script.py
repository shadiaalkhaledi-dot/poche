# -*- coding: utf-8 -*-
"""Sheets > Detail Keynotes > Place Marks. Callouts and section lines in the open view that point at the details on the sheet."""
__title__ = "Place Marks"
__doc__ = (u"Adds the callouts and section lines that point at your details, in the open plan, elevation or section. "
           u"It picks the right detail for each one. You click where they go.\n\n"
           u"Use when: the details are on a sheet, and the door is in the open view.\n"
           u"Changes in the model: adds the marks you tick, never one that is there already. One undo step.")

from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.UI.Selection import ObjectSnapTypes
from pyrevit import revit
import poche_details_marks as M
import poche_details_revit as R
import poche_dialogs as D
from poche_details_run import Run
import poche_ui as ui

doc = revit.doc
run = Run(doc, ui.exchange_dir(__file__), u"Place Marks")
SNAP = ObjectSnapTypes.Endpoints | ObjectSnapTypes.Midpoints | ObjectSnapTypes.Intersections | ObjectSnapTypes.Nearest


def main():
    if not run.ready():
        return
    view = doc.ActiveView
    kind = M.kind_of(view)
    if kind is None:
        run.say(u"Open a plan, an elevation or a section", u"The marks go in the view that shows the door, not on the sheet.")
        return
    sets = [s for s in run.sets if any(M.usable(m) for v in s[u"views"] for m in v.get(u"marks") or [])]
    if not sets:
        run.say(u"This detail file has no marks yet", u"Save the newest detail file in Downloads, then try again.")
        return
    i = 0
    if len(sets) > 1:
        i = D.choose(u"Which details?", [(u"%d" % n, s[u"name"], None) for n, s in enumerate(sets)], eyebrow=run.name)
        if i is None:
            return
    new, old, gone = M.find(doc, view, sets[int(i)], kind)
    notes = [u"Marked here already: %s." % x for x in old] + [u"Not found: a view with %s. Place Details makes it." % x for x in gone]
    if not new:
        run.say(u"Nothing to mark", u"There is no new mark for this %s." % kind, u"\n".join(notes) or None)
        return
    if R._theirs(doc, view):
        run.say(u"Someone else has this view", u"Ask them to sync, then try again. Nothing was changed.")
        return
    rows = [(n, m.words(), m.detail[u"title"], M.sheet_of(m.target) or None) for n, m in enumerate(new)]
    got = D.pick(rows, u"Place these marks?", u"In this %s. After this window, click in the view, in this order: %s. Esc stops it.%s" % (
        kind, u"; ".join(u"%d. %s" % (n + 1, w) for n, w in enumerate(M.clicks(new))), u" " + u" ".join(notes) if notes else u""),
        multiselect=True, button=u"Click the places", lead_width=130, preselect=[r[0] for r in rows], eyebrow=run.name, width=760)
    marks = [m for n, m in enumerate(new) if n in (got or [])]
    if not marks:
        return
    try:
        points = M.ask(doc, view, M.clicks(marks), lambda w: revit.uidoc.Selection.PickPoint(SNAP, u"Click %s" % w))
    except OperationCanceledException:
        run.say(u"Nothing was changed", u"You stopped before all the places were clicked.")
        return
    said = []
    made = M.make(doc, view, marks, points, said)
    if made:
        run.done = u"The marks are made, but Poch\u00e9 stopped after that. Ctrl+Z takes them back."
    lines = [u"%s to %s" % (m.words(), m.detail[u"title"]) for m in made] + notes + said
    path = run._write([u"%s, %s: %s" % (run.name, kind, R.name_of(view))] + lines)
    if path:
        lines.append(u"The report: %s" % path)
    if not made:
        run.say(u"Nothing was changed", u"Revit didn't accept the marks.", u"\n".join(lines))
        return
    run.say(u"%d mark%s placed" % (len(made), u"" if len(made) == 1 else u"s"),
            u"Drag a mark if it isn't where you want it." + (u" If a level cut looks up, select it and press its flip arrows."
                                                            if any(m.spec[u"tool"] == u"section" for m in made) else u"") + u" Ctrl+Z takes them back.",
            u"\n".join(lines))


run.go(main)
