# -*- coding: utf-8 -*-
# CPython3 can't read .Name on a type. Read the built-in type name parameter.
# RUN: dynamo | Detail Items
# EXPECT: stopped | * | wrong call | property cannot be read
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, FilteredElementCollector, FilledRegionType)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
names = [x.Name for x in FilteredElementCollector(doc).OfClass(FilledRegionType)]
