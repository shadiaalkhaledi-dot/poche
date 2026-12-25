# -*- coding: utf-8 -*-
# Arraying a part replaces it. Fetch the members from the array again.
# RUN: dynamo | Generic Models
# EXPECT: stopped | * | Revit refused it | not valid
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, XYZ, FilteredElementCollector, FamilySymbol, LinearArray, ArrayAnchorMember)
from Autodesk.Revit.DB.Structure import StructuralType
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
fm.NewType("One")
symbol = FilteredElementCollector(doc).OfClass(FamilySymbol).FirstElement()
symbol.Activate()
part = doc.FamilyCreate.NewFamilyInstance(XYZ.Zero, symbol, StructuralType.NonStructural)
doc.Regenerate()
LinearArray.Create(doc, doc.ActiveView, part.Id, 3, XYZ(2, 0, 0), ArrayAnchorMember.Last)
doc.Regenerate()
where = part.Location.Point
