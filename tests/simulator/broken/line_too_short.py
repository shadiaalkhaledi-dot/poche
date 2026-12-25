# -*- coding: utf-8 -*-
# Revit draws nothing shorter than about 0.8 mm.
# RUN: dynamo | Generic Models
# EXPECT: stopped | solids | a size that breaks | too small
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, XYZ, Line)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
Line.CreateBound(XYZ.Zero, XYZ(0.002, 0, 0))
