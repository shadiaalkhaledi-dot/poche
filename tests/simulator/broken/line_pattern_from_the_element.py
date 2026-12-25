# -*- coding: utf-8 -*-
# GetLinePattern needs the document and an id; the element has no such call.
# RUN: dynamo | Generic Models
# EXPECT: stopped | * | wrong call | No method matches
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, FilteredElementCollector, LinePatternElement)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
e = FilteredElementCollector(doc).OfClass(LinePatternElement).FirstElement()
pattern = e.GetLinePattern()
