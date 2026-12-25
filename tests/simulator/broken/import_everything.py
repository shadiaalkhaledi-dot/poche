# -*- coding: utf-8 -*-
# import * crashed Dynamo.
# RUN: dynamo | Generic Models
# EXPECT: crashed | * | script fault | everything
import clr
clr.AddReference("RevitAPI")
from Autodesk.Revit.DB import *
