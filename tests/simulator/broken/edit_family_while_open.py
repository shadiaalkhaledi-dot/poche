# -*- coding: utf-8 -*-
# Editing a family while a change is open crashed Revit.
# RUN: dynamo | Generic Models
# EXPECT: crashed | nested parts and links | wrong call | Revit crashes
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, FilteredElementCollector, Family)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
doc.EditFamily(FilteredElementCollector(doc).OfClass(Family).FirstElement())
