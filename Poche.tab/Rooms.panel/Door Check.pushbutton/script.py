# -*- coding: utf-8 -*-
"""Rooms > Door Check. The project's doors beside its own door schedule: what is empty, and what disagrees.

1. Finds the door schedule. Asks when there are several, and remembers the answer for this model.
2. Reads the doors and shows what needs a look. The columns of the schedule are the fields it checks.
3. Shows a door in Revit, or saves the list to Excel. Read only: no transaction.

What is remembered and the Excel lists stay on this computer, in the exchange folder. Revit API: see
lib/poche_doors_revit.py. UIDocument.ShowElements and Selection.SetElementIds: RevitAPIUI.xml.
"""
__title__ = "Door\nCheck"
__doc__ = (u"Reads the doors beside this project's own door schedule, and lists what is empty or disagrees: marks missing or "
           u"used twice, empty columns, and fire ratings that don't fit with the wall's or with the other doors'. "
           u"It doesn't check the building code.\n\n"
           u"Use when: before a door schedule goes out.\n"
           u"Changes in the model: nothing (read only).")

import os
import time

from pyrevit import revit
import poche_dialogs as D
import poche_doors as C
import poche_doors_revit as R
import poche_doors_window as W
import poche_ui as ui
import poche_xlsx as X
from poche_sheetcheck_io import slug
from poche_sheetcheck_revit import model_key, model_path

doc = revit.doc
home = os.path.join(ui.exchange_dir(__file__), u"doors")


def ask_schedule(some):
    """the id of the schedule to use, or None when the person closed the question."""
    return D.pick([(uid, None, name, None) for uid, name, s in some], u"Which door schedule should the doors be checked with?",
                  message=u"Its columns are the fields Poch\u00e9 checks. Poch\u00e9 remembers your answer for this model.",
                  button=u"Use this one", noun=u"schedules", eyebrow=W.EYE, section=W.SEC)


def save_list():
    """a function that writes the list to a new Excel file, opens it and says where it is."""
    def save(rows):
        path = model_path(doc)
        name = doc.Title if path.startswith(u"cloud:") else os.path.splitext(os.path.basename(path))[0]
        if not os.path.isdir(home):
            os.makedirs(home)
        book = os.path.join(home, u"Door check %s %s.xlsx" % (slug(name), time.strftime("%Y-%m-%d %H%M%S")))
        X.write_table(book, C.HEAD, rows, widths={0: 12, 1: 20, 2: 30, 3: 34, 4: 26, 5: 60}, sheet_name=u"Doors")
        try:
            os.startfile(book)
        except Exception:
            return u"Saved, but it couldn't be opened: %s" % book
        return u"Saved and opened: %s" % os.path.basename(book)
    return save


def remember(memory, model, **what):
    """a file that can't be written must not stop the check."""
    try:
        memory.keep(model, **what)
    except (IOError, OSError):
        pass


def work():
    model, memory = model_key(model_path(doc)), C.Memory(os.path.join(home, u"projects.json"))
    some, again = R.schedules(doc), False
    while True:
        known = memory.get(model)
        uid = known.get(u"schedule") if not again else None
        if uid not in [x[0] for x in some]:
            uid = some[0][0] if len(some) == 1 else ask_schedule(some) if some else None
            if uid is None and some:
                return
            if uid:
                remember(memory, model, schedule=uid)
        name, schedule = ([(n, s) for u, n, s in some if u == uid] or [(None, None)])[0]
        got = R.read(doc, schedule)
        if not got.doors:
            D.notice(u"There are no doors to check", u" ".join(got.notes) or u"This model has no doors of its own. Doors in linked "
                     u"models are not read.", eyebrow=W.EYE, section=W.SEC)
            return
        desk = C.Desk(got.doors, got.columns, got.rating, got.spelled, known.get(u"ticks"), got.notes, known.get(u"kind"),
                      known.get(u"door"))
        n, look = len(got.doors), desk.count[None]
        about = u"%d door%s in this model, %s. %s" % (
            n, u"" if n == 1 else u"s", u"compared with the schedule %s" % name if name else u"which has no door schedule. So only marks and ratings are checked",
            u"Nothing needs a look." if not look else u"%d need%s a look." % (look, u"s" if look == 1 else u""))
        what = W.show(desk, about, save_list(), len(some) > 1)
        remember(memory, model, ticks=desk.kept, kind=desk.kind, door=desk.open)
        if what == W.SHOW:
            R.show(revit.uidoc, got.ids[desk.open])
        if what != W.SCHEDULE:
            return
        again = True


if doc is None or doc.IsFamilyDocument:
    D.notice(u"Open a project first", u"The door check reads a project's doors, not a family.", eyebrow=W.EYE, section=W.SEC)
else:
    work()
