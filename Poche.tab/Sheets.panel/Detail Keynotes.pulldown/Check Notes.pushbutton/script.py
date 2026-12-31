# -*- coding: utf-8 -*-
"""Sheets > Detail Keynotes > Check Notes. The notes of the detail in the open view, and the new ones into the keynote file.

The Keynotes tool adds them, with its own window (title, code and words can change there) and backups. Nothing is drawn.
"""
__title__ = "Check Notes"
__doc__ = (u"Step 1. Lists the notes that the detail in the open view needs. You change, clear or keep each one, and the new ones "
           u"go in the project's keynote file, under the right title.\n\n"
           u"Use when: a detail is on your sheet and has no keynotes yet.\n"
           u"Changes in the model: only reloads its keynotes. The keynote file changes, with a backup.")

from pyrevit import revit
import poche_details as P
import poche_details_revit as R
from poche_details_run import Run
import poche_ui as ui

run = Run(revit.doc, ui.exchange_dir(__file__), u"Detail Keynotes")


def main():
    if not run.ready():
        return
    found = run.here(revit.doc.ActiveView, [i.ToString() for i in revit.uidoc.Selection.GetElementIds()])
    if found is None or not run.notes(found[1], True):
        return
    state = found[1]
    ready = sorted((m.code, m.text) for m in state.matches.values() if m.code)
    left = [m.text for m in state.matches.values() if m.state == P.MISSING]
    lines = [u"%s   %s" % x for x in ready] + ([u"", u"Not in the keynote file:"] + left if left else [])
    run.say(u"%d note%s ready" % (len(ready), u" is" if len(ready) == 1 else u"s are"),
            u"Now press Place Keynotes, in the same view.", u"\n".join(lines) or None)


run.go(main)
