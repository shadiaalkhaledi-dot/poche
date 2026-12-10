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
    assert "Element.Name.GetValue" not in src, "%s: read names with name_of() (lib/poche_names.py)" % path
print("NAME ACCESS CHECKS PASSED")

# IronPython can raise "AttributeError: Name" when reading .Name (seen on RevitLinkType in Sheet Clash).
# Every read goes through poche_names.name_of(); only assignments (x.Name = ...) and parameter
# definitions (.Definition.Name) may use .Name directly.
import re as _re
libs = [p for p in glob.glob(os.path.join(HERE, "..", "lib", "*.py")) if not p.endswith("poche_names.py")]
for path in scripts + libs:
    in_doc = False
    for i, line in enumerate(open(path, encoding="utf-8").read().splitlines()):
        if line.count('"""') % 2 == 1:
            in_doc = not in_doc
            continue
        code = _re.sub(r"u?\"[^\"]*\"|u?'[^']*'", "", line.split("#")[0])
        if in_doc or ".Name" not in code:
            continue
        for m in _re.finditer(r"(\S+)\.Name\b(\s*=(?!=))?", code):
            if m.group(2) or m.group(1).endswith("Definition"):
                continue
            raise AssertionError("%s line %d: read names with name_of(), not .Name" % (path, i + 1))
print("NAME READ CHECKS PASSED")

# name_of() must be really imported (an import line once landed inside a docstring: NameError in Rename Views)
import ast as _ast
for path in scripts + libs:
    src = open(path, encoding="utf-8").read()
    tree = _ast.parse(src)
    calls = [n for n in _ast.walk(tree) if isinstance(n, _ast.Call) and getattr(n.func, "id", None) == "name_of"]
    if calls and not path.endswith("poche_names.py"):
        assert any(isinstance(n, _ast.ImportFrom) and n.module == "poche_names" for n in tree.body), \
            "%s calls name_of() without importing it" % path
print("IMPORT CHECKS PASSED")
