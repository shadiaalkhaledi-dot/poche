# -*- coding: utf-8 -*-
# A Detail Item template has no family type, so a value can't be set.
# RUN: dynamo | Detail Items
# EXPECT: stopped | parameters | Revit refused it | There is no current type
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import (Transaction, GroupTypeId, SpecTypeId)
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
doc = DocumentManager.Instance.CurrentDBDocument
TransactionManager.Instance.ForceCloseTransaction()
fm = doc.FamilyManager
t = Transaction(doc, "broken on purpose")
t.Start()
p = fm.AddParameter("Width", GroupTypeId.Geometry, SpecTypeId.Length, False)
fm.Set(p, 1.0)
