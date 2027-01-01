# -*- coding: utf-8 -*-
"""Sheets > Detail Keynotes > Keynote Trial. Tries six ways to put keynotes on a linked part, reads each, and takes it all back."""
__title__ = "Keynote Trial"
__doc__ = (u"Tries to put keynotes on a part in a linked model and writes down what Revit does.\n\n"
           u"Use when: a section or an elevation with linked parts is open, and one user keynote is placed by hand on a linked part.\n"
           u"Changes in the model: nothing stays. Every try is taken back.")

import os

from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.UI.Selection import ObjectType
from pyrevit import revit
import poche_details as P
import poche_details_trial as T
import poche_dialogs as D
from poche_details_run import Run
import poche_ui as ui

doc = revit.doc
run = Run(doc, ui.exchange_dir(__file__), u"Keynote Trial")


def main():
    if doc is None or doc.IsFamilyDocument:
        run.say(u"Open a project first", u"Links and keynotes are in a project, not in a family.")
        return
    trial = T.Trial(doc, doc.ActiveView)
    lacks = trial.missing()
    if lacks:
        run.say(*lacks)
        return
    if not D.confirm(u"Try keynotes on a linked part?",
                     u"Next, click a linked part, not the one that has your keynote. Each try is taken back, so your model stays as it is. The keynote file is only read.",
                     yes=u"Pick a part", eyebrow=run.name):
        return
    try:
        picked = revit.uidoc.Selection.PickObject(ObjectType.LinkedElement, u"Click one part of a linked model")
    except OperationCanceledException:
        return
    if not trial.aim(picked):
        run.say(u"Revit didn't give that part", u"It may sit in a link inside a link. Nothing was changed. Try another linked part.")
        return
    good = trial.run()
    path = os.path.join(run.home, u"report", u"keynote trial.txt")
    try:
        P.write_text(path, u"\n".join(trial.lines))
        where = u"The report: %s" % path
    except (IOError, OSError):
        where = u"\n".join(trial.lines)
    run.say(u"%d of %d ways worked" % (len(good), len(T.WAYS)), u"Everything is taken back. Send the report.",
            u"\n".join(trial.about() + good + [where]))


run.go(main)
