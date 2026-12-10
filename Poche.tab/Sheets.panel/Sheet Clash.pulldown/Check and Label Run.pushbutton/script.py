# -*- coding: utf-8 -*-
"""Sheets > Sheet Clash > Check and Label Run.  READ ONLY: never changes the model. Logic in lib/poche_sheetcheck_run.py."""
__title__ = "Check and\nLabel Run"
__doc__ = (u"The full check, for an issue: tag the run (Bid, Add 1 ...), confirm the discipline of any new "
           u"linked model, and see every flag grouped by discipline and model.\n\n"
           u"Use when: on the day a set is issued, so later checks compare against it.\n"
           u"Changes in the model: nothing. Read only. Saves the labelled run, the history Excel and the "
           u"settings to your Poché folder.")
import poche_sheetcheck_run
poche_sheetcheck_run.main(quick=False, script_file=__file__)
