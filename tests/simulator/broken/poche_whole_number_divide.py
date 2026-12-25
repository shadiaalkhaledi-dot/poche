# -*- coding: utf-8 -*-
# IronPython divides whole numbers to a whole number, so half of 3 is 1.
# RUN: pyrevit | Generic Models
# EXPECT: stopped | * | script fault | half is wrong
from pyrevit import DB, revit
doc = revit.doc
fm = doc.FamilyManager
t = DB.Transaction(doc, "broken on purpose")
t.Start()
if 3 / 2 != 1.5:
    raise Exception("half is wrong")
