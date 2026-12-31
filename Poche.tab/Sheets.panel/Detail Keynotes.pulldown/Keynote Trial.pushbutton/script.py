# -*- coding: utf-8 -*-
"""Sheets > Detail Keynotes > Keynote Trial. Tries four ways to a real element keynote, reads each, and takes it all back."""
__title__ = "Keynote Trial"
__doc__ = (u"For the test project only. Tries four ways to make real element keynotes and writes down what Revit does.\n\n"
           u"Use when: one keynote is placed by hand on the detail in the open view.\n"
           u"Changes in the model: nothing stays. Every try is taken back.")

import os

from pyrevit import revit
import poche_details as P
import poche_details_trial as T
import poche_dialogs as D
from poche_details_run import Run
import poche_ui as ui

doc = revit.doc
run = Run(doc, ui.exchange_dir(__file__), u"Keynote Trial")


def main():
    if not run.ready():
        return
    found = run.here(doc.ActiveView, [i.ToString() for i in revit.uidoc.Selection.GetElementIds()])
    if found is None:
        return
    trial = T.Trial(doc, found[0])
    if trial.missing():
        run.say(u"One thing first", trial.missing())
        return
    if not D.confirm(u"Try four ways to a real keynote?", u"Use a test project. Each try is taken back, so your model stays as it is.",
                     yes=u"Try them", eyebrow=run.name):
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


main()
