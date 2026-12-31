# -*- coding: utf-8 -*-
"""Sheets > Detail Keynotes > Keynote Trial. Tries five ways to put keynotes on a linked part, reads each, and takes it all back."""
__title__ = "Keynote Trial"
__doc__ = (u"For the test project only. Tries to put keynotes on a part in a linked model and writes down what Revit does.\n\n"
           u"Use when: a section or an elevation with linked parts is open, and one user keynote is placed by hand on a detail.\n"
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
    if trial.missing():
        run.say(u"One thing first", trial.missing())
        return
    if not D.confirm(u"Try keynotes on a linked part?",
                     u"Next, click one part of a linked model. Use a test project. Each try is taken back, so your model stays as it is.",
                     yes=u"Pick a part", eyebrow=run.name):
        return
    try:
        trial.aim(revit.uidoc.Selection.PickObject(ObjectType.LinkedElement, u"Click one part of a linked model"))
    except OperationCanceledException:
        return
    good = trial.run()
    path = os.path.join(run.home, u"report", u"keynote trial.txt")
    try:
        P.write_text(path, u"\n".join(trial.lines))
        where = u"The report: %s" % path
    except (IOError, OSError):
        where = u"\n".join(trial.lines)
    run.say(u"%d of %d ways worked" % (len(good), len(T.WAYS)), u"Everything is taken back. Send the report.",
            u"\n".join(good + [where]))


run.go(main)
