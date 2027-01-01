# -*- coding: utf-8 -*-
"""Sheets > Detail Keynotes > Place Keynotes. Keynotes on the detail in the open view: no new view and no new sheet.

First a trial that is taken back, so the preview says what holds and why the rest is left out. Then one transaction.
"""
__title__ = "Place Keynotes"
__doc__ = (u"Step 2. Puts a keynote on each part of the detail in the open view, with its line and the part's code. It shows a preview "
           u"first, and says which parts aren't shared yet.\n\n"
           u"Use when: Check Notes is done, and the model has one element keynote placed by hand on a detail.\n"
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
    view, one = state.views()[0], R.seed(doc, spot.view)
    matches = P.match(state.set, P.keys_of([view]), P.open_notes(R.keynotes(doc)), run.memory.of(run.model, state.set))
    plan = P.Plan(state.set, [view], matches, P.page(view), [], True)
    if not plan.codes:
        run.say(u"Check the notes first", u"None of this detail's notes is in the project's keynotes. Press Check Notes.")
        return
    if one is None:
        run.say(u"One keynote by hand first", R.NO_SEED)
        return
    swaps, notes, told = run.codes(state.set, [view], matches)
    plan.recoded = len(swaps)
    try:
        R.with_codes(doc, swaps, lambda: R.place_here(doc, plan, one, spot))
    except Exception as ex:
        run.say(u"Nothing was changed", u"Poch\u00e9 can't place keynotes here.", u"%s\n%s" % (ex, run.report(plan, one, ex) or u""))
        return
    plan.said += told
    if spot.view.Scale != view[u"scale"] and P.clashes(dict(view, scale=spot.view.Scale)):
        notes.append(u"This view is at 1 : %d. The keynotes are planned for 1 : %d, so some will lie on each other." % (
            spot.view.Scale, view[u"scale"]))
    if not W.preview(plan, None, run.report(plan, one), W.Here(R.name_of(spot.view), notes)):
        return
    try:
        n = R.with_codes(doc, swaps, lambda: R.place_here(doc, plan, one, spot, True), True)
    except Exception as ex:
        run.say(u"Nothing was changed", u"Revit didn't accept it.", u"%s\n%s" % (ex, run.report(plan, one, ex) or u""))
        return
    run.done = u"The change is made, but Poch\u00e9 stopped after that. Ctrl+Z takes it back."
    plan.said += told
    path = run.report(plan, one)
    points = sum(1 for way in plan.ways.values() if way == R.POINT)
    n -= plan.unsure
    run.say(u"%d keynote%s placed" % (n, u"" if n == 1 else u"s"),
            u"%d more came out blank. Ctrl+Z takes it all back." % plan.unsure if plan.unsure else u"Ctrl+Z takes it all back.",
            u"\n".join(([u"%d of them on a keynote point" % points] if points else []) +
                       ([u"Left out:"] + W.left_out(plan) if plan.why else []) + [u"The report: %s" % path] * bool(path)) or None)


run.go(main)
