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

import os

from pyrevit import revit
import poche_details as P
import poche_details_revit as R
import poche_details_window as W
import poche_dialogs as D
import poche_keynotes_add as A
import poche_ui as ui
from poche_sheetcheck_revit import model_key, model_path

EYE = W.EYE
doc = revit.doc
exchange = ui.exchange_dir(__file__)
HOME = os.path.join(exchange, u"details")


def say(title, message, detail=None):
    D.notice(title, message, detail=detail, eyebrow=EYE)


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


def notes(state, memory, model):
    """what the notes say, until each has a code or is left out on purpose. False to go back to the first window."""
    keys = P.keys_of(state.views())
    while True:
        table = P.open_notes(R.keynotes(doc))
        state.matches = P.match(state.set, keys, table, memory.of(model, state.set))
        state.words = {}
        what = W.words(state, table)
        memory.keep(model, state.set, state.words)
        if what in (None, W.BACK):
            return False
        state.matches = P.match(state.set, keys, table, memory.of(model, state.set))
        if what == W.GO:
            return True
        codes = A.add(doc, os.path.join(exchange, u"keynotes"), P.to_add(state.set, state.matches))
        if codes is None:                                            # its window has said why
            continue
        # the words may have been changed there too: what the file says now is what the detail says
        now = dict(P.open_notes(R.keynotes(doc)))
        by_words = dict((P.plain(t), now[c]) for t, c in codes.items() if c in now)
        memory.keep(model, state.set, dict((k, by_words[P.plain(m.text)]) for k, m in state.matches.items()
                                           if m.state == P.MISSING and P.plain(m.text) in by_words))
        state.matches = P.match(state.set, keys, P.open_notes(R.keynotes(doc)), memory.of(model, state.set))
        if not any(m.state == P.MISSING for m in state.matches.values()):
            return True


def report(plan, kind, stopped=None):
    """every reason, in a file: the preview shows only a few. Its path, or None when it can't be written."""
    path = os.path.join(HOME, u"report", u"last run.txt")
    lines = [u"Detail Starter, %s" % plan.set[u"name"],
             u"Keynote tag: %s" % (u"%s, %s" % (R.name_of(kind.Family), R.name_of(kind)) if kind is not None else u"none"),
             u"Details: %s" % u", ".join(v[u"title"] for v in plan.views)]
    if stopped:
        lines += [u"Revit stopped it: %s" % stopped]
    ways = plan.ways or {}
    lines += [u"Keynotes on a part: %d, on a keynote point: %d, left out: %d" % (
        sum(1 for w in ways.values() if w == R.PART), sum(1 for w in ways.values() if w == R.POINT), len(plan.why))]
    lines += [u"%s, %s: %s" % (title, text, u" ".join(said)) for title, text, said in plan.why]
    try:
        P.write_text(path, u"\n".join(lines))
        return path
    except (IOError, OSError):
        return None


def go(state):
    """the preview, then the making. True when it is made."""
    sheet, kind = R.sheet_by(doc, state.sheet), R.tag_type(doc)
    paper = R.Paper(doc, sheet)
    plan = P.Plan(state.set, state.views(), state.matches, paper.size, paper.taken, paper.list_there)
    if plan.codes and kind is None:
        plan.ways, plan.why = {}, [(u"", u"Every note", [u"This model has no keynote tag. Load one, then try again."])]
    else:
        try:
            R.try_notes(doc, plan, kind)
        except Exception as ex:
            path = report(plan, kind, ex)
            say(u"Nothing was changed", u"Revit didn't let Poch\u00e9 place these details.", u"%s\n%s" % (ex, path or u""))
            return False
    path = report(plan, kind)
    if not W.preview(plan, sheet.SheetNumber, path):
        return False
    try:
        made = R.make(doc, plan, paper, kind)
    except Exception as ex:
        path = report(plan, kind, ex)
        say(u"Nothing was changed", u"Revit didn't accept it.", u"%s\n%s" % (ex, path or u""))
        return False
    points = sum(1 for way in plan.ways.values() if way == R.POINT)
    lines = made.views + [u"", u"Keynotes: %d%s" % (made.tags, u", %d of them on a keynote point" % points if points else u"")]
    if made.list:
        lines.append(u"Keynote list: %s" % made.list)
    if plan.why:
        lines += [u"", u"Keynotes left out:"] + W.left_out(plan)
    if plan.beside():
        lines += [u"", u"Beside the sheet, for you to move: %s" % u", ".join(plan.beside())]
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
    memory, model, state = P.Memory(os.path.join(HOME, u"words", u"words.json")), model_key(model_path(doc)), W.State(sets)
    while True:
        look(state, memory.of(model, state.set))
        what = W.pick(state)
        if what is None:
            return
        while what == W.GO and notes(state, memory, model):
            if go(state):
                return


main()
