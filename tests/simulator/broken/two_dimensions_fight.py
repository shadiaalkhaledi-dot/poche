# -*- coding: utf-8 -*-
# Two labelled dimensions hold the same planes at different sizes.
# RUN: dynamo | Generic Models
# EXPECT: not known | * | * | *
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
q = fm.AddParameter("Depth", GroupTypeId.Geometry, SpecTypeId.Length, False)
fm.Set(p, 2.0)
fm.Set(q, 2.0)
planes = [doc.FamilyCreate.NewReferencePlane(XYZ(x, -1, 0), XYZ(x, 1, 0), XYZ.BasisZ, doc.ActiveView) for x in (1.0, 3.0)]
doc.Regenerate()
for i, label in enumerate((p, q)):
    refs = ReferenceArray()
    for rp in planes:
        refs.Append(rp.GetReference())
    line = Line.CreateBound(XYZ(1, -2 - i, 0), XYZ(3, -2 - i, 0))
    doc.FamilyCreate.NewDimension(doc.ActiveView, line, refs).FamilyLabel = label
doc.Regenerate()
fm.Set(p, 2.5)
doc.Regenerate()
