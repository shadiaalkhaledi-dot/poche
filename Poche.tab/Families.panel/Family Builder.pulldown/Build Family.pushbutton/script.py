# -*- coding: utf-8 -*-
"""Families > Build Family.

Builds one family from the file the family page made, inside the new, empty family that is open, then tries
every test size and saves a report. The work is in lib/poche_family_engine.py; its header lists the Revit
calls it makes and where they were checked. This file only asks, starts it and shows what happened.

It builds only what was approved: the yes to the tables and the page's check stamp must both be for exactly
this recipe. It never loads or saves a family: nested families are loaded, and the result is saved, by hand.

A family with a part that swaps takes two clicks. After the first one a person ties the parts to their parameter, which no
script can do. The second one finds the same family open and offers to check it, without building anything.

With a detail item loaded in an empty 3D family it also offers a trial: can a script place that 2D family in a view, lock it there,
and does it show inside a solid? It leaves a box with two of them, to look at in a project. That family isn't meant to be saved.
"""
__title__ = "Build\nFamily"
__doc__ = (u"Builds a Revit family from the file you downloaded from the family page, tries every test size, and saves a report to upload back.\n\nUse when: a recipe is approved and checked, and a new family is open from the right template.\nChanges in the model: fills the open, empty family. One undo step, and everything is undone if it stops halfway. It doesn't save.")

import os

from pyrevit import DB, forms, revit, script
from poche_names import name_of
import poche_dialogs as D
import poche_family_listen as listen
import poche_family_page as page
import poche_family_recipe as R
import poche_family_run as run
import poche_family_settle as settle
import poche_ui as ui

SEC = "families"                                     # Verdigris
TRY_HOLLOW, TRY_ROUND = False, False                 # two small trials before the first family. False skips one
TRY_SWAP = True                                      # the trial before a family with parts, when a second one is loaded
FLAT = u"flat"                                        # the trial that is offered when a detail item is loaded in an empty 3D family
SHOWN = 6                                            # how many files the first window lists

doc = revit.doc
home = os.path.join(ui.exchange_dir(__file__), "families")
notes = os.path.join(home, "check")                  # about families that wait for a step by hand
downloads = os.path.join(os.path.expanduser("~"), "Downloads")


def stop(title, message, detail=None):
    D.notice(title, message, detail=detail, eyebrow=u"Families", section=SEC, ok=u"Close")
    script.exit()


def show(done, recipe, name):
    """the page, and a last window with the report."""
    out = script.get_output()
    ui.setup(out, u"Poch\u00e9 \u00b7 Build Family", SEC)
    r = done["report"]
    headline, steps = run.summary(done, recipe, name)
    selected = bool(r["by_hand"]) and select([i for h in r["by_hand"] for i in h["ids"]])
    out.print_html(page.page(r, name, headline, steps, done["problems"], selected))
    offer(done, headline)


def offer(done, headline):
    """the last window: where the report is."""
    if done["file"] and D.confirm(u"The report is saved", headline + u"\n\nThe page behind this window says what to do now.",
                                  yes=u"Open its folder", no=u"Close", detail=u"%s\n\nin %s" % (os.path.basename(done["file"]), os.path.dirname(done["file"])),
                                  eyebrow=u"Families", section=SEC):
        try:
            os.startfile(os.path.dirname(done["file"]))
        except Exception as ex:
            stop(u"The folder didn't open", u"Open it by hand. The report is there.", u"%s\n%s" % (os.path.dirname(done["file"]), ex))


def try_flat(symbols):
    """the trial with a 2D family inside this 3D one."""
    symbol = symbols[0]
    if symbols[1:]:
        pick = D.choose(u"Which 2D family?", [(i, name_of(s.Family), u"Loaded in this family") for i, s in enumerate(symbols)],
                        eyebrow=u"Families", section=SEC, message=u"Poch\u00e9 places it and tries to lock it. Then it leaves two of them to look at.")
        if pick is None:
            script.exit()
        symbol = symbols[pick]
    done = run.flat_trial(doc, symbol, os.path.join(home, "reports"), u"Poche button", listen=listen.listen)
    out = script.get_output()
    ui.setup(out, u"Poch\u00e9 \u00b7 Build Family", SEC)
    title = u"%s inside a 3D family" % name_of(symbol.Family)
    out.print_html(page.trial(done["report"], title, page.trial_steps(done["report"]), done["problems"]))
    offer(done, u"Revit answered.")


def select(ids):
    """select the parts for the step by hand. If it doesn't work, the page says to do that by hand too."""
    try:
        revit.get_selection().set_to([doc.GetElement(i) for i in ids])
        return True
    except Exception:
        return False


open_family = doc is not None and doc.IsFamilyDocument

# ---- 0. is this a family that waits for its check? -------------------------------
note = run.built_here(doc, notes) if open_family else None
if note:
    swap = u" and ".join(p["name"] for p in R.swaps(R.family_of(note["recipe"], note["name"])))
    choice = D.choose(u"Check %s?" % note["name"], [
        (u"check", u"Check this family", u"Tries every test size, with %s doing the swapping. Nothing is changed" % swap),
        (u"build", u"Build another family", u"Open a new, empty family for it first")],
        eyebrow=u"Families", section=SEC, message=u"Poch\u00e9 built the open family on %s. Check it once its parts are tied to %s." % (note["when"], swap))
    if choice is None:
        script.exit()
    if choice == u"check":
        reasons = run.why_not(note["recipe"], note["standards"])
        if reasons:
            stop(u"This family can't be checked", u"Its recipe isn't approved any more.", u"\n".join(reasons))
        show(run.check(doc, note, os.path.join(home, "reports"), u"Poche button", listen=listen.listen), note["recipe"], note["name"])
        script.exit()

# ---- 1. which file ---------------------------------------------------------------
found = run.find([os.path.join(home, "recipes"), downloads])[:SHOWN]
options = [(i, u"%s, version %s" % (f["recipe"].get("detail") or f["recipe"].get("id"), f["recipe"].get("version")),
            os.path.basename(f["path"])) for i, f in enumerate(found)]
has = lambda cls: DB.FilteredElementCollector(doc).OfClass(cls).GetElementCount()
empty = open_family and not [c for c in (DB.Extrusion, DB.Sweep, DB.Blend, DB.SweptBlend, DB.Revolution, DB.FamilyInstance) if has(c)]
flat = settle.flat_symbols(doc) if empty else []
if flat:
    options.append((FLAT, u"Trial: a 2D family inside this 3D one", u"Places a loaded detail item, tries to lock it, and leaves two to look at"))
options.append((u"pick", u"Pick another file", u"The build file you downloaded from the family page"))
choice = D.choose(u"Build a family", options, eyebrow=u"Families", section=SEC,
                  message=u"Pick the file from the family page. These are the newest in your Downloads folder.")
if choice is None:
    script.exit()
if choice == FLAT:
    try_flat(flat)
    script.exit()
if choice == u"pick":
    path = forms.pick_file(files_filter=u"Family build file (*.json)|*.json", init_dir=downloads)
    if not path:
        script.exit()
    chosen = run.read(path)
    if not chosen:
        stop(u"This is not a build file", u"Pick the .json file you downloaded from the family page.", path)
else:
    chosen = found[choice]
recipe, standards = chosen["recipe"], chosen["standards"]
if standards is None and os.path.isfile(os.path.join(home, "standards.json")):
    standards = R.load(os.path.join(home, "standards.json"))
reasons = run.why_not(recipe, standards)
if reasons:
    stop(u"This file can't be built yet", u"Go back to the family page, then download it again.", u"\n".join(reasons))

# ---- 2. which family, and is the right template open ------------------------------
families = recipe["families"]
loaded = [name_of(f) for f in DB.FilteredElementCollector(doc).OfClass(DB.Family)] if open_family else []
rows = []
for i, f in enumerate(families):
    missing = [n for n in run.needs(f) if n not in loaded]
    rows.append((f["name"], u"%d. %s" % (i + 1, f["name"]),
                 u"Load %s into this family first" % u" and ".join(missing) if missing else
                 u"Ready to build" if open_family else u"Needs a new family from %s" % f["template"]))
name = rows[0][0] if len(rows) == 1 else D.choose(
    u"Which family?", rows, eyebrow=u"Families", section=SEC, message=u"Build them in this order. Each one goes inside the next.")
if name is None:
    script.exit()
family = R.family_of(recipe, name)
if not open_family:
    stop(u"Open a new family first", u"Use File > New > Family and pick the template below. Then click Build Family again.",
         family["template"])
missing = [n for n in run.needs(family) if n not in loaded]
if missing:
    stop(u"Load the inner family first", u"Use Insert > Load Family for the family below. Then click Build Family again.",
         u"\n".join(missing))

# ---- 3. show it, then build ------------------------------------------------------
try:
    sizes, _ = R.cases(recipe, family), R.locks(family)
except (KeyError, R.RecipeError) as ex:
    stop(u"This file can't be built", u"Something in the recipe doesn't add up. Tell the family page.", u"%s" % ex)
detail = u"\n".join([u"Recipe     %s, version %s" % (recipe["id"], recipe["version"]), u"Open now   %s" % doc.Title,
                     u"Parameters %d" % len(family["parameters"]),
                     u"Parts      %d" % sum(len(family.get(k, [])) for k in ("solids", "lines", "nested")),
                     u"Test sizes %d" % len(sizes)])
if not D.confirm(u"Build %s?" % name, u"Poch\u00e9 fills the open family, then tries every test size. Revit is busy until it is "
                 u"done. Nothing is saved.", yes=u"Build", detail=detail, eyebrow=u"Families", section=SEC):
    script.exit()
done = run.run(doc, recipe, standards, name, os.path.join(home, "reports"), u"Poche button", listen=listen.listen,
               try_hollow=TRY_HOLLOW, try_round=TRY_ROUND, try_swap=TRY_SWAP, notes=notes)

# ---- 4. what happened ------------------------------------------------------------
show(done, recipe, name)
