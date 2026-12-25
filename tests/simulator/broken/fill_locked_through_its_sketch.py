# -*- coding: utf-8 -*-
# A fill's sketch can't be opened from a script in a family.
# RUN: dynamo | Detail Items
# EXPECT: stopped | locks | Revit refused it | document is not a project document
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, SketchEditScope)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
scope = SketchEditScope(doc, "Lock region")
