# -*- coding: utf-8 -*-
# A family has one Left reference. A second plane can't take it.
# RUN: dynamo | Generic Models
# EXPECT: stopped | * | Revit refused it | already has this Is Reference
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, XYZ, BuiltInParameter)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
for x in (-1.0, -2.0):
    rp = doc.FamilyCreate.NewReferencePlane(XYZ(x, -1, 0), XYZ(x, 1, 0), XYZ.BasisZ, doc.ActiveView)
    rp.get_Parameter(BuiltInParameter.ELEM_REFERENCE_NAME).Set(0)
