# -*- coding: utf-8 -*-
# Changing the family needs an open transaction.
# RUN: dynamo | Generic Models
# EXPECT: stopped | * | Revit refused it | outside of transaction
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
t.Commit()
fm.NewType("One")
