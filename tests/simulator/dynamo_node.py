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
#  If Revit shows a window with a warning or an error, take a screenshot of
#  it first. Then press Cancel. Never press Remove Constraints.
#  If Revit stops answering or closes, look in Documents, DLG Revit Reports,
#  for a file with "in progress" in its name. It says where it stopped.
#  To run a newer file, close Dynamo and this graph first.
# =====================================================================
OUT = ["Started - if this is all you see, the script was cut off."]

BUILD_FILE_BASE64 = "@@RECIPE_JSON_BASE64@@"
FAMILY_NAME_BASE64 = "@@FAMILY_NAME@@"
REPORT_FOLDER = "DLG Revit Reports"                  # made inside your Documents folder

TRY_HOLLOW, TRY_ROUND = False, False                 # two small trials before the first family. False skips one
TRY_SWAP = True                                      # the trial before a family with parts, when a second one is loaded

import os, sys, time

# Poche's own files, word for word, in the order they need each other. Don't edit them here.
FILES = {}
#@@FILES@@


def load_files(DB):
    """makes the files above importable under their own names, always these copies and never an older run's."""
    import types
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


def report_folder():
    return os.path.join(os.path.expanduser("~"), "Documents", REPORT_FOLDER)


def main():
    if BUILD_FILE_BASE64.startswith("@@"):
        return ["This is the empty template. Download the Dynamo file for your family from the family page."]
    import base64, clr, json
    clr.AddReference("RevitAPI")
    from Autodesk.Revit import DB
    from Autodesk.Revit.DB.Structure import StructuralType     # so that DB.Structure is there
    clr.AddReference("RevitServices")
    from RevitServices.Persistence import DocumentManager
    from RevitServices.Transactions import TransactionManager
    doc = DocumentManager.Instance.CurrentDBDocument
    if doc is None or not doc.IsFamilyDocument:
        return ["Open a new family first, from the template the family page names. Then run again."]
    load_files(DB)
    run, report = sys.modules["poche_family_run"], sys.modules["poche_family_report"]
    data = json.loads(base64.b64decode(BUILD_FILE_BASE64).decode("utf-8"))
    name = base64.b64decode(FAMILY_NAME_BASE64).decode("utf-8")
    recipe, standards = run.unpack(data)
    reasons = run.why_not(recipe, standards) if recipe else ["This file holds no recipe."]
    if reasons:
        return ["NOT BUILT. Go back to the family page, then download the file again."] + reasons
    TransactionManager.Instance.ForceCloseTransaction()
    done = run.run(doc, recipe, standards, name, report_folder(), "Dynamo", code=run.code_id(FILES),
                   try_hollow=TRY_HOLLOW, try_round=TRY_ROUND, try_swap=TRY_SWAP)
    headline, steps = run.summary(done, recipe, name)
    return [headline] + ["%d. %s" % (i + 1, s) for i, s in enumerate(steps + done["problems"])] + [""] + \
        report.as_text(done["report"]).splitlines()


def failed(ex):
    """what to send back when something broke outside the build itself. A build that breaks has its own report."""
    lines, tb = [], sys.exc_info()[2]
    while tb is not None:
        lines.append("%s line %d" % (os.path.basename(tb.tb_frame.f_code.co_filename), tb.tb_lineno))
        tb = tb.tb_next
    run = sys.modules.get("poche_family_run")
    code = run.code_id(FILES) if hasattr(run, "code_id") else "not loaded"
    out = ["FAILED before or after the build. Close the family without saving.",
           "Error: %s: %s" % (type(ex).__name__, ex), "Where: " + ", ".join(lines), "Python: " + sys.version,
           "Code: " + code]
    try:
        if not os.path.isdir(report_folder()):
            os.makedirs(report_folder())
        path = os.path.join(report_folder(), "Poche family builder FAILED %s.txt" % time.strftime("%Y-%m-%d %H%M%S"))
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(out))
        return out + ["Send this file to Claude: " + path]
    except Exception as again:
        return out + ["This could not be saved (%s). Copy these lines." % again]


try:
    OUT = main()
except Exception as ex:
    OUT = failed(ex)
finally:
    for key in list(FILES) + ["pyrevit"]:
        sys.modules.pop(key, None)
