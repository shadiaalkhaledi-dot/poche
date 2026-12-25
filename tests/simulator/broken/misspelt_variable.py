# -*- coding: utf-8 -*-
# An ordinary slip in the script.
# RUN: dynamo | Generic Models
# EXPECT: stopped | * | script fault | not defined
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
fm.NewType(type_nmae)
