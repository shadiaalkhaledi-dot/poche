# -*- coding: utf-8 -*-
# Revit has no <= in a formula. Write not(A > B).
# RUN: dynamo | Generic Models
# EXPECT: stopped | formulas | a formula | invalid formula
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, GroupTypeId, SpecTypeId)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
fm.NewType("One")
p = fm.AddParameter("Width", GroupTypeId.Geometry, SpecTypeId.Length, False)
q = fm.AddParameter("Fits", GroupTypeId.Constraints, SpecTypeId.Boolean.YesNo, False)
fm.SetFormula(q, "Width <= 900 mm")
