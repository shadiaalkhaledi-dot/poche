# -*- coding: utf-8 -*-
"""Sheets > Detail Starter. Pick a door or wall type, and get its details on a sheet.

1. Reads the detail files from Downloads and exchange\\details, and which detail families are loaded.
2. You pick the details and a sheet, then check what the notes say. The Keynotes tool adds the new ones to this project's
   keynote file, with its own window and backups.
3. A preview of the sheet, then one transaction: views, details, element keynotes, viewports and the keynote list.

Families are never loaded from here: the window says which one to load. Revit API: see lib/poche_details_revit.py.
"""
__title__ = "Detail\nStarter"
__doc__ = (u"Sets up a sheet with the details of a door or wall type: the views, the details, their keynotes and the keynote "
           u"list. You check the notes first, and see the sheet before it is made.\n\n"
           u"Use when: you start the detail sheet of a door or wall whose detail families are loaded.\n"
           u"Changes in the model: adds drafting views and puts them on the sheet you pick. Gives each part's type its keynote. "
           u"One undo step. New notes go in the project's keynote file, with a backup; undo doesn't take those back.")

from pyrevit import revit
import poche_details as P
import poche_details_revit as R
import poche_details_window as W
from poche_details_run import Run
import poche_ui as ui

doc = revit.doc
run = Run(doc, ui.exchange_dir(__file__))
say, report = run.say, run.report


def look(state, mine):
    """reads the model again into the state."""
    have, names = R.loaded(doc), R.view_names(doc)
    families = set(f for f, _ in have)
    state.stops = {}
    for v in state.set[u"views"]:
        if u"%s - %s" % (state.set[u"name"], v[u"title"]) in names:
            state.stops[v[u"title"]] = u"Already in this model"
        elif v[u"family"] not in families:
            state.stops[v[u"title"]] = u"Load this family: %s" % v[u"family"]
        elif (v[u"family"], v[u"type"]) not in have:
            state.stops[v[u"title"]] = u"Load it again with its type %s: %s" % (v[u"type"], v[u"family"])
    state.sheets = R.sheets(doc)
    if state.ticked is not None:
        state.ticked = [t for t in state.ticked if t not in state.stops]
    state.matches = P.match(state.set, P.keys_of(state.set[u"views"]), P.open_notes(R.keynotes(doc)), mine)


def go(state):
    """the preview, then the making. True when it is made."""
    sheet, one = R.sheet_by(doc, state.sheet), R.seed(doc)
    paper = R.Paper(doc, sheet)
    plan = P.Plan(state.set, state.views(), state.matches, paper.size, paper.taken, paper.list_there)
    if plan.codes and one is None:
        plan.ways, plan.why = {}, [(u"", u"Every note", [R.NO_SEED])]
    else:
        try:
            R.try_notes(doc, plan, one)
        except Exception as ex:
            path = report(plan, one, ex)
            say(u"Nothing was changed", u"Revit didn't let Poch\u00e9 place these details.", u"%s\n%s" % (ex, path or u""))
            return False
    path = report(plan, one)
    if not W.preview(plan, sheet.SheetNumber, path):
        return False
    try:
        made = R.make(doc, plan, paper, one)
    except Exception as ex:
        path = report(plan, one, ex)
        say(u"Nothing was changed", u"Revit didn't accept it.", u"%s\n%s" % (ex, path or u""))
        return False
    run.done = u"The change is made, but Poch\u00e9 stopped after that. Ctrl+Z takes it back."
    points = sum(1 for way in plan.ways.values() if way == R.POINT)
    lines = made.views + [u"", u"Keynotes: %d%s" % (made.tags, u", %d of them on a keynote point" % points if points else u"")]
    if made.blank:
        lines.append(u"%d more came out blank" % made.blank)
    if made.said:
        plan.said += made.said
        report(plan, one)
        lines += made.said
    if made.list:
        lines.append(u"Keynote list: %s" % made.list)
    if plan.why:
        lines += [u"", u"Keynotes left out:"] + W.left_out(plan)
    if plan.beside():
        lines += [u"", u"Beside the sheet, for you to move: %s" % u", ".join(plan.beside())]
    say(u"The details are on %s" % sheet.SheetNumber, u"Ctrl+Z takes it all back.", u"\n".join(lines))
    return True


def main():
    if not run.ready():
        return
    state = W.State(run.sets)
    while True:
        look(state, run.memory.of(run.model, state.set))
        what = W.pick(state)
        if what is None:
            return
        while what == W.GO and run.notes(state):
            if go(state):
                return


run.go(main)
