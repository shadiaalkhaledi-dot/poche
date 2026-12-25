# -*- coding: utf-8 -*-
# IronPython refuses a whole number in a .1f format.
# RUN: pyrevit | Generic Models
# EXPECT: stopped | * | script fault | format
from pyrevit import DB, revit
doc = revit.doc
fm = doc.FamilyManager
t = DB.Transaction(doc, "broken on purpose")
t.Start()
text = "{:.1f} mm".format(3)
