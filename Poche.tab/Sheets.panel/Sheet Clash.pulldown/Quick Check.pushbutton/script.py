# -*- coding: utf-8 -*-
"""Sheets > Sheet Clash > Quick Check.  READ ONLY: never changes the model. Logic in lib/poche_sheetcheck_run.py."""
__title__ = "Quick\nCheck"
__doc__ = (u"One click, no questions: are any sheet numbers used twice across this model and its links, "
           u"and which sheets aren't in a sheet collection. Everything else is counted.\n\n"
           u"Use when: any time, especially after links are updated or before printing a set.\n"
           u"Changes in the model: nothing. Read only. The run is saved to your Poché folder so later "
           u"checks can show what changed. At the end it offers to open the all-sheets schedule, or to "
           u"make it (one schedule, only if you click).")
import poche_sheetcheck_run
poche_sheetcheck_run.main(quick=True, script_file=__file__)
