# -*- coding: utf-8 -*-
# IronPython 2.7 has no f-strings.
# RUN: pyrevit | Generic Models
# EXPECT: stopped | * | script fault | f-string
from pyrevit import DB, revit
doc = revit.doc
fm = doc.FamilyManager
t = DB.Transaction(doc, "broken on purpose")
t.Start()
size = 3
text = f"{size} mm"
