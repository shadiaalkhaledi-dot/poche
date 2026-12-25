# -*- coding: utf-8 -*-
# IronPython can't read .Name on a type. Use name_of().
# RUN: pyrevit | Detail Items
# EXPECT: stopped | * | wrong call | Name
from pyrevit import DB, revit
doc = revit.doc
fm = doc.FamilyManager
t = DB.Transaction(doc, "broken on purpose")
t.Start()
names = [x.Name for x in DB.FilteredElementCollector(doc).OfClass(DB.FilledRegionType)]
