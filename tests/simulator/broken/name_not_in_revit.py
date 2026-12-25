# -*- coding: utf-8 -*-
# A name that doesn't exist in Revit 2025.
# RUN: dynamo | Generic Models
# EXPECT: stopped | * | wrong call | has no attribute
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
doc.FamilyCreate.NewExtrude(1)
