# =====================================================================
#  POCHE FAMILY BUILDER  -  Revit 2025 / Dynamo 3.x / CPython3
#  Builds one family from the recipe inside this file, tries every test
#  size and saves a report. It is the same engine as the Poche button.
#
#  1. In Revit, open a new family from the template the family page names.
#  2. If the page says so, load the inner family by hand (Insert, Load Family).
#  3. Press Run once, and wait. Revit is busy while it tests.
#  4. Read the Watch node. If it says so, save the family by hand.
#  5. Upload the report to the family page.
#  To run a newer file, close Dynamo and this graph first.
# =====================================================================
OUT = ["Started - if this is all you see, the script was cut off."]

BUILD_FILE_BASE64 = "@@RECIPE_JSON_BASE64@@"
FAMILY_NAME_BASE64 = "@@FAMILY_NAME@@"
REPORT_FOLDER = "DLG Revit Reports"                  # made inside your Documents folder

import base64, clr, json, os, sys, types
clr.AddReference("RevitAPI")
from Autodesk.Revit import DB
clr.AddReference("RevitServices")
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager

# Poche's own files, word for word, in the order they need each other. Don't edit them here.
FILES = {}
#@@FILES@@


def load_files():
    """makes the files above importable under their own names, always these copies and never an older run's."""
    shim = types.ModuleType("pyrevit")
    shim.DB = DB
    sys.modules["pyrevit"] = shim
    for name in FILES:
        sys.modules.pop(name, None)
    for name, text in FILES.items():
        module = types.ModuleType(name)
        module.__file__ = name + ".py"
        sys.modules[name] = module
        exec(compile(text, name + ".py", "exec"), module.__dict__)


def main():
    if BUILD_FILE_BASE64.startswith("@@"):
        return ["This is the empty template. Download the Dynamo file for your family from the family page."]
    doc = DocumentManager.Instance.CurrentDBDocument
    if doc is None or not doc.IsFamilyDocument:
        return ["Open a new family first, from the template the family page names. Then run again."]
    load_files()
    run, report = sys.modules["poche_family_run"], sys.modules["poche_family_report"]
    data = json.loads(base64.b64decode(BUILD_FILE_BASE64).decode("utf-8"))
    name = base64.b64decode(FAMILY_NAME_BASE64).decode("utf-8")
    recipe, standards = run.unpack(data)
    reasons = run.why_not(recipe, standards) if recipe else ["This file holds no recipe."]
    if reasons:
        return ["NOT BUILT. Go back to the family page, then download the file again."] + reasons
    TransactionManager.Instance.ForceCloseTransaction()
    folder = os.path.join(os.path.expanduser("~"), "Documents", REPORT_FOLDER)
    done = run.run(doc, recipe, standards, name, folder, "Dynamo")
    headline, steps = run.summary(done, recipe, name)
    return [headline] + ["%d. %s" % (i + 1, s) for i, s in enumerate(steps + done["problems"])] + [""] + \
        report.as_text(done["report"]).splitlines()


try:
    OUT = main()
finally:
    for key in list(FILES) + ["pyrevit"]:
        sys.modules.pop(key, None)
