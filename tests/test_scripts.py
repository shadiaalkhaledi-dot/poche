# -*- coding: utf-8 -*-
"""Static checks on the button scripts for Revit API ordering rules."""
import glob
import os

HERE = os.path.dirname(os.path.abspath(__file__))
scripts = glob.glob(os.path.join(HERE, "..", "Poche.tab", "**", "script.py"), recursive=True)
assert scripts
for path in scripts:
    lines = open(path, encoding="utf-8").read().splitlines()
    for i, line in enumerate(lines):
        code = line.split("#")[0]
        if "= pm.ViewSheetSetting" in code or "= doc.PrintManager.ViewSheetSetting" in code:
            before = "\n".join(lines[max(0, i - 6):i])
            assert "PrintRange.Select" in before, (
                "%s line %d: PrintManager.ViewSheetSetting is read before PrintRange = Select "
                "(Revit throws InvalidOperationException)" % (os.path.basename(os.path.dirname(path)), i + 1))
print("SCRIPT ORDER CHECKS PASSED (%d scripts)" % len(scripts))

# IronPython can't read Element.Name through the class property (Element.Name.GetValue / __get__)
for path in scripts:
    src = open(path, encoding="utf-8").read()
    assert "Element.Name.GetValue" not in src, "%s: use instance .Name or a parameter" % path
print("NAME ACCESS CHECKS PASSED")
