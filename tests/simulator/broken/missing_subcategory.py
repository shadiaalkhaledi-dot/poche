# -*- coding: utf-8 -*-
# A part is put on a subcategory that was never made.
# RUN: dynamo | Generic Models
# EXPECT: stopped | subcategories | Revit refused it | no subcategory
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, XYZ, Line, Plane, SketchPlane, CurveArray, CurveArrArray)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
fm.NewType("One")
a = 1.0
pts = [XYZ(0, 0, 0), XYZ(a, 0, 0), XYZ(a, a, 0), XYZ(0, a, 0)]
loop, loops = CurveArray(), CurveArrArray()
for i in range(4):
    loop.Append(Line.CreateBound(pts[i], pts[(i + 1) % 4]))
loops.Append(loop)
sp = SketchPlane.Create(doc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero))
box = doc.FamilyCreate.NewExtrusion(True, loops, sp, a)
doc.Regenerate()
sub = next((c for c in doc.OwnerFamily.FamilyCategory.SubCategories if c.Name == "Never Made"), None)
box.Subcategory = sub
