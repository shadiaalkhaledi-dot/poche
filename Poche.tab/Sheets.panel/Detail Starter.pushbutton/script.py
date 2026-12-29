# -*- coding: utf-8 -*-
"""Sheets > Detail Starter. Pick a door or wall type, and get its details on a sheet.

1. Reads the detail files from Downloads and exchange\\details, and which detail families are loaded.
2. You pick the details and a sheet. Notes are looked up in this model's keynotes by their words.
3. A preview of the sheet, then one transaction: views, details, keynotes, viewports and the keynote list.

Families are never loaded from here: the window says which one to load. Revit API: see lib/poche_details_revit.py.
"""
__title__ = "Detail\nStarter"
__doc__ = (u"Sets up a sheet with the details of a door or wall type: the views, the details, their keynotes and the keynote "
           u"list, with a preview first.\n\n"
           u"Use when: you start the detail sheet of a door or wall whose detail families are loaded.\n"
           u"Changes in the model: adds drafting views and puts them on the sheet you pick. One undo step.")

import os

from pyrevit import revit
import poche_details as P
import poche_details_revit as R
import poche_details_window as W
import poche_dialogs as D
import poche_ui as ui
from poche_sheetcheck_revit import model_key, model_path

EYE = W.EYE
doc = revit.doc
exchange = ui.exchange_dir(__file__)
HOME = os.path.join(exchange, u"details")


def say(title, message, detail=None):
    D.notice(title, message, detail=detail, eyebrow=EYE)


def look(state, answers):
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
    state.matches = P.match(state.set, P.keys_of(state.set[u"views"]), P.open_notes(R.keynotes(doc)), answers)


def settle(state, memory, model):
    """asks about each note that is close to one in the model."""
    for key in sorted(k for k, m in state.matches.items() if m.state == P.CLOSE):
        text, near = state.set[u"notes"][key][u"text"], state.matches[key].near
        code = D.choose(u"Is it one of these?", [(c, u"%s   %s" % (c, t), None) for c, t in near] +
                        [(u"", u"No, it's a new note", u"It is left off the drawing until you add it.")],
                        message=u"The detail says: %s" % text, eyebrow=EYE, width=620)
        if code is None:
            return
        memory.keep(model, text, code, dict(near).get(code))


def send(state, model):
    """leaves the missing notes for the Keynotes window."""
    keys = [k for k in P.keys_of(state.set[u"views"]) if state.matches[k].state == P.MISSING]
    name = u"".join(c for c in doc.Title if c not in u'\\/:*?"<>|')
    P.write_json(os.path.join(exchange, u"keynotes", u"Poche wanted notes %s.json" % name), P.wanted_file(state.set, keys, model))
    say(u"The notes are waiting in Keynotes", u"Open Sheets > Keynotes, add the ones you want and save. Then come back here.",
        u"\n".join(state.set[u"notes"][k][u"text"] for k in keys))


def go(state):
    """the preview, then the making. True when it is made."""
    sheet = R.sheet_by(doc, state.sheet)
    views = state.views()
    paper, kind = R.Paper(doc, sheet), R.tag_type(doc)
    matches = dict((k, state.matches[k]) for k in P.keys_of(views))
    plan = P.Plan(state.set, views, matches, paper.size, paper.taken, paper.list_there)
    way, why, said = None, u"", []
    if plan.codes and kind is None:
        why = u"This model has no keynote tag. Load one, then press Look again."
    elif plan.codes:
        first = views[0]
        way, said = R.way_of_notes(doc, R.loaded(doc)[(first[u"family"], first[u"type"])], kind, plan.codes)
        if way is None:
            why = u"Revit didn't let Poch\u00e9 write them. Load the family %s, go back, then press Look again." % R.POINT_FAMILY
            if len(said) > 1 and u"isn't loaded" not in said[-1]:
                why = u"Revit didn't let Poch\u00e9 write them. " + u" ".join(said)
    if not W.preview(plan, sheet.SheetNumber, way, why):
        return False
    try:
        made = R.make(doc, plan, paper, way, kind)
    except Exception as ex:
        say(u"Nothing was changed", u"Revit didn't accept it.", u"\n".join([u"%s" % ex] + said))
        return False
    lines = made.views + [u"", u"Keynotes: %d%s" % (made.tags, u", with the keynote point" if way == R.POINT else u"")]
    if made.list:
        lines.append(u"Keynote list: %s" % made.list)
    if way is None:
        lines += said
    if plan.beside():
        lines.append(u"Beside the sheet, for you to move: %s" % u", ".join(plan.beside()))
    say(u"The details are on %s" % sheet.SheetNumber, u"Ctrl+Z takes it all back.", u"\n".join(lines))
    return True


def main():
    if doc is None or doc.IsFamilyDocument:
        say(u"Open a project first", u"Details go on a project's sheet, not in a family.")
        return
    sets, bad = P.read_sets([(HOME, u""), (os.path.join(os.path.expanduser(u"~"), u"Downloads"), u"Poche details ")])
    if not sets:
        say(u"No details yet", u"Put a detail file (Poche details ... .json) in Downloads, then try again.",
            u"\n".join(u"%s: %s" % b for b in bad) or None)
        return
    memory, model, state = P.Memory(os.path.join(HOME, u"answers", u"answers.json")), model_key(model_path(doc)), W.State(sets)
    while True:
        look(state, memory.of(model))
        what = W.pick(state)
        if what is None:
            return
        if what == W.SETTLE:
            settle(state, memory, model)
        elif what == W.SEND:
            send(state, model)
        elif what == W.PREVIEW and go(state):
            return


main()
