# -*- coding: utf-8 -*-
# A labelled dimension between two planes can't be zero.
# RUN: dynamo | Generic Models
# EXPECT: stopped | * | a size that breaks | must stay above zero
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, GroupTypeId, SpecTypeId, XYZ, Line, ReferenceArray)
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
fm.Set(p, 2.0)
planes = [doc.FamilyCreate.NewReferencePlane(XYZ(x, -1, 0), XYZ(x, 1, 0), XYZ.BasisZ, doc.ActiveView) for x in (1.0, 3.0)]
doc.Regenerate()
refs = ReferenceArray()
for rp in planes:
    refs.Append(rp.GetReference())
d = doc.FamilyCreate.NewDimension(doc.ActiveView, Line.CreateBound(XYZ(1, -2, 0), XYZ(3, -2, 0)), refs)
d.FamilyLabel = p
doc.Regenerate()
fm.Set(p, 0.0)
doc.Regenerate()
