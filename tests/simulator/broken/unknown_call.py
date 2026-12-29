# -*- coding: utf-8 -*-
# A call the simulator has no rule for stops the run. It is never guessed.
# RUN: dynamo | Generic Models
# EXPECT: not known | * | * | *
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
doc.ActiveView.DisplayStyle
