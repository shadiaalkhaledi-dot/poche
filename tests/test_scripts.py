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

# element TYPES: IronPython can raise "AttributeError: Name" on .Name (seen on RevitLinkType in Sheet Clash).
# Read type names through poche_sheetcheck_revit.type_name() or a type-name parameter instead.
import re as _re
libs = glob.glob(os.path.join(HERE, "..", "lib", "*.py"))
for path in scripts + libs:
    src = open(path, encoding="utf-8").read()
    bad = _re.findall(r"\b(lt|ltype|link_type_el|sym|symbol|tag_type|vft|ftype)\.Name\b", src)
    assert not bad, "%s: .Name on an element type (%s); use type_name()" % (path, ", ".join(bad))
print("TYPE NAME CHECKS PASSED")
