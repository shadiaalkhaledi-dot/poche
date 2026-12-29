# -*- coding: utf-8 -*-
"""Sheets > Keynotes. The project's keynotes in one window: find, write, change, check and save them.

1. Finds the text file this model is linked to, and the Excel that writes it. Asks when it can't.
2. Shows the notes, those nobody uses, the tags with no note and the project's finishes. Nothing is written while the window is open.
3. Saves only the notes that changed, after a backup and after checking that nobody else changed them.
4. Reloads the keynotes in this model: one undo step.

The first save to an Excel on a computer is tried on a copy first. Revit API: see lib/poche_keynotes_revit.py.
Excel: see lib/poche_keynotes_excel.py.
"""
__title__ = "Keynotes"
__doc__ = (u"Shows this project's keynotes in one window, where you can find, write, change and check them. "
           u"It also shows the notes nobody uses, the tags with no note, and the finishes that still need one. "
           u"Changes go to your keynote Excel, or straight to the text file when there is no Excel, with a backup.\n\n"
           u"Use when: you need a new keynote, or want to fix or find one.\n"
           u"Changes in the model: reloads the keynotes, only when you save and leave that box ticked.")

import os

from pyrevit import revit
import poche_keynotes_run as run
import poche_ui as ui


def main():
    run.Keynotes(revit.doc, os.path.join(ui.exchange_dir(__file__), u"keynotes")).main()


main()
