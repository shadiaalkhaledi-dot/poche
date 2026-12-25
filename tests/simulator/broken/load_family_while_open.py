# -*- coding: utf-8 -*-
# Loading a family while a change is open crashed Revit. Load by hand.
# RUN: dynamo | Generic Models
# EXPECT: crashed | nested parts and links | wrong call | Revit crashes
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
doc.LoadFamily("Part.rfa")
