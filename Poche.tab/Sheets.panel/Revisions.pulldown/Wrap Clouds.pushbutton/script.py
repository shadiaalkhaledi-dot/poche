# -*- coding: utf-8 -*-
"""Sheets > Revisions > Wrap Clouds. The flow lives in lib/poche_revisions_run.py (shared with Combine Clouds)."""
__title__ = "Wrap\nClouds"
__doc__ = (u"Adds one new rectangular cloud per view, on a revision you pick or a new one, around every cloud of the "
           u"revisions you choose in that view (5 mm clear on paper). The original clouds and revisions are not "
           u"touched. The preview shows each wrap's size on paper, so you can spot one that covers too much.\n\n"
           u"Use when: the clouds in a view sit close together and one tidy cloud should mark the area.\n"
           u"Changes in the model: adds clouds (and a revision, if you pick New). Deletes and moves nothing. "
           u"An issued target is un-issued for the change and issued again. One undo step.")
import poche_revisions_run as RR

RR.main(u"wrap")
