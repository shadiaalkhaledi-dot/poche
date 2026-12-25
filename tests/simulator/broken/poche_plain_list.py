# -*- coding: utf-8 -*-
# IronPython needs a .NET list of ids where Revit asks for a collection.
# RUN: pyrevit | Generic Models
# EXPECT: stopped | * | wrong call | overload
from pyrevit import DB, revit
doc = revit.doc
fm = doc.FamilyManager
t = DB.Transaction(doc, "broken on purpose")
t.Start()
doc.Delete([DB.ElementId(1), DB.ElementId(2)])
