# -*- coding: utf-8 -*-
"""Sheets > Issue Check.  READ ONLY: never changes the model. Logic in lib/poche_issuecheck_run.py."""
__title__ = "Issue\nCheck"
__doc__ = (u"Checks one revision and its print set before it goes out: sheets missing from the set, sheets on another "
           u"revision, clouds on the wrong revision or with no tag, views that would print a working name, and sheet "
           u"numbers used twice.\n\n"
           u"Use when: right before you issue.\n"
           u"Changes in the model: nothing. Read only, and no file is saved.")
import poche_issuecheck_run
poche_issuecheck_run.main()
