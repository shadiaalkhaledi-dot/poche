# -*- coding: utf-8 -*-
# Not broken: a small part for the scripts that need one loaded.
# RUN: dynamo | Generic Models
# EXPECT: finished | * | * | *
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, XYZ, Line, Plane, SketchPlane, CurveArray, CurveArrArray)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
doc = DocumentManager.Instance.CurrentDBDocument
t = Transaction(doc, "part")
t.Start()
doc.FamilyManager.NewType("One")
pts = [XYZ(0, 0, 0), XYZ(1, 0, 0), XYZ(1, 1, 0), XYZ(0, 1, 0)]
loop, loops = CurveArray(), CurveArrArray()
for i in range(4):
    loop.Append(Line.CreateBound(pts[i], pts[(i + 1) % 4]))
loops.Append(loop)
sp = SketchPlane.Create(doc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero))
doc.FamilyCreate.NewExtrusion(True, loops, sp, 1.0)
t.Commit()
