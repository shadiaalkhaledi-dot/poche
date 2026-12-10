# -*- coding: utf-8 -*-
"""Sheets > Revisions > Combine Clouds. The flow lives in lib/poche_revisions_run.py (shared with Wrap Clouds)."""
__title__ = "Combine\nClouds"
__doc__ = (u"Adds one new cloud per view, on a revision you pick or a new one, drawn from the outlines of the clouds "
           u"of the revisions you choose. Same shapes, one cloud. The original clouds and revisions are not touched.\n\n"
           u"Use when: several revisions' changes in a view should also show as one revision (e.g. working revisions "
           u"rolled into an addendum), and the old clouds should stay as a record.\n"
           u"Changes in the model: adds clouds (and a revision, if you pick New). Deletes and moves nothing. "
           u"An issued target is un-issued for the change and issued again. One undo step.")
import poche_revisions_run as RR

RR.main(u"combine")
