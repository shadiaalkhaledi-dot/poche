# -*- coding: utf-8 -*-
"""Sheets > Detail Keynotes > Place Keynotes. Element keynotes on the detail in the open view: no new view and no new sheet.

First a trial that is taken back, so the preview says what holds and why the rest is left out. Then one transaction.
"""
__title__ = "Place Keynotes"
__doc__ = (u"Step 2. Puts an element keynote on each part of the detail in the open view, with its line. It shows a preview "
           u"first, and says which parts aren't shared yet.\n\n"
           u"Use when: Check Notes is done.\n"
           u"Changes in the model: adds keynotes to the open view and gives each part's type its keynote. One undo step.")

from pyrevit import revit
import poche_details as P
import poche_details_revit as R
import poche_details_window as W
from poche_details_run import Run
import poche_ui as ui

doc = revit.doc
run = Run(doc, ui.exchange_dir(__file__), u"Detail Keynotes")


def main():
    if not run.ready():
        return
    found = run.here(doc.ActiveView, [i.ToString() for i in revit.uidoc.Selection.GetElementIds()])
    if found is None:
        return
    spot, state = found
    view, kind = state.views()[0], R.tag_type(doc, spot.view)
    matches = P.match(state.set, P.keys_of([view]), P.open_notes(R.keynotes(doc)), run.memory.of(run.model, state.set))
    plan = P.Plan(state.set, [view], matches, P.page(view), [], True)
    if not plan.codes:
        run.say(u"Check the notes first", u"None of this detail's notes is in the project's keynotes. Press Check Notes.")
        return
    if kind is None:
        run.say(u"Load a keynote tag first", u"This model has no keynote tag.")
        return
    before = R.what_is_there(doc, spot.view)
    try:
        R.place_here(doc, plan, kind, spot)
        refused, plan.said = plan.said, before + plan.said
    except Exception as ex:
        run.say(u"Nothing was changed", u"Poch\u00e9 can't place keynotes here.", u"%s\n%s" % (ex, run.report(plan, kind, ex) or u""))
        return
    if refused and not plan.ways and R.seed(doc, spot.view) is None:
        path = run.report(plan, kind)
        run.say(u"Place one keynote by hand first",
                u"Revit doesn't let a tool make an element keynote from nothing. Poch\u00e9 copies one that you placed.",
                u"1. Annotate > Keynote > Element Keynote.\n2. Click any part of this detail in the open view, and place it.\n"
                u"3. Pick its code if Revit asks.\n4. Press Place Keynotes again.\n\nThe report: %s" % path)
        return
    notes = []
    if spot.view.Scale != view[u"scale"] and P.clashes(dict(view, scale=spot.view.Scale)):
        notes.append(u"This view is at 1 : %d. The keynotes are planned for 1 : %d, so some will lie on each other." % (
            spot.view.Scale, view[u"scale"]))
    if not W.preview(plan, None, run.report(plan, kind), W.Here(R.name_of(spot.view), notes)):
        return
    try:
        n = R.place_here(doc, plan, kind, spot, True)
    except Exception as ex:
        run.say(u"Nothing was changed", u"Revit didn't accept it.", u"%s\n%s" % (ex, run.report(plan, kind, ex) or u""))
        return
    path = run.report(plan, kind)
    points = sum(1 for way in plan.ways.values() if way == R.POINT)
    n -= plan.unsure
    run.say(u"%d keynote%s placed" % (n, u"" if n == 1 else u"s"),
            u"%d more came out blank. Ctrl+Z takes them all back." % plan.unsure if plan.unsure else u"Ctrl+Z takes them back.",
            u"\n".join(([u"%d of them on a keynote point" % points] if points else []) +
                       ([u"Left out:"] + W.left_out(plan) if plan.why else []) + [u"The report: %s" % path] * bool(path)) or None)


main()
