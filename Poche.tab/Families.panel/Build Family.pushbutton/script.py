# -*- coding: utf-8 -*-
"""Families > Build Family.

Builds one family from the file the family page made, inside the new, empty family that is open, then tries
every test size and saves a report. The work is in lib/poche_family_engine.py; its header lists the Revit
calls it makes and where they were checked. This file only asks, starts it and shows what happened.

It builds only what was approved: the yes to the tables and the page's check stamp must both be for exactly
this recipe. It never loads or saves a family: nested families are loaded, and the result is saved, by hand.
"""
__title__ = "Build\nFamily"
__doc__ = (u"Builds a Revit family from the file you downloaded from the family page, tries every test size, and saves a report to upload back.\n\nUse when: a recipe is approved and checked, and a new family is open from the right template.\nChanges in the model: fills the open, empty family. One undo step, and everything is undone if it stops halfway. It doesn't save.")

import os

from pyrevit import DB, forms, revit, script
from poche_names import name_of
import poche_dialogs as D
import poche_family_listen as listen
import poche_family_recipe as R
import poche_family_report as report
import poche_family_run as run
import poche_ui as ui

SEC = "families"                                     # Verdigris
TRY_HOLLOW, TRY_ROUND = False, False                 # two small trials before the first family. False skips one
TRY_SWAP = True                                      # the trial before a family with parts, when a second one is loaded
SHOWN = 6                                            # how many files the first window lists

doc = revit.doc
home = os.path.join(ui.exchange_dir(__file__), "families")
downloads = os.path.join(os.path.expanduser("~"), "Downloads")


def stop(title, message, detail=None):
    D.notice(title, message, detail=detail, eyebrow=u"Families", section=SEC, ok=u"Close")
    script.exit()


# ---- 1. which file ---------------------------------------------------------------
found = run.find([os.path.join(home, "recipes"), downloads])[:SHOWN]
options = [(i, u"%s, version %s" % (f["recipe"].get("detail") or f["recipe"].get("id"), f["recipe"].get("version")),
            os.path.basename(f["path"])) for i, f in enumerate(found)]
options.append((u"pick", u"Pick another file", u"The build file you downloaded from the family page"))
choice = D.choose(u"Build a family", options, eyebrow=u"Families", section=SEC,
                  message=u"Pick the file from the family page. These are the newest in your Downloads folder.")
if choice is None:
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
open_family = doc is not None and doc.IsFamilyDocument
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
    sizes, held = R.cases(recipe, family), R.locks(family)
except (KeyError, R.RecipeError) as ex:
    stop(u"This file can't be built", u"Something in the recipe doesn't add up. Tell the family page.", u"%s" % ex)
detail = u"\n".join([u"Recipe     %s, version %s" % (recipe["id"], recipe["version"]), u"Open now   %s" % doc.Title,
                     u"Parameters %d" % len(family["parameters"]),
                     u"Parts      %d" % sum(len(family.get(k, [])) for k in ("solids", "lines", "nested")),
                     u"Locks      %d" % len(held), u"Test sizes %d" % len(sizes)])
if not D.confirm(u"Build %s?" % name, u"Poch\u00e9 fills the open family, then tries every test size. Revit is busy until it is "
                 u"done. Nothing is saved.", yes=u"Build", detail=detail, eyebrow=u"Families", section=SEC):
    script.exit()
done = run.run(doc, recipe, standards, name, os.path.join(home, "reports"), u"Poche button", listen=listen.listen,
               try_hollow=TRY_HOLLOW, try_round=TRY_ROUND, try_swap=TRY_SWAP)

# ---- 4. what happened ------------------------------------------------------------
out = script.get_output()
ui.setup(out, u"Poch\u00e9 \u00b7 Build Family", SEC)
r = done["report"]
headline, steps = run.summary(done, recipe, name)
tested = [c for c in r["cases"] if not c.get("skipped")]
held = [l for l in r["locks"] if l["tests"] and l["held"] == l["tests"]]
esc = ui.esc
html = [ui.header(u"Families", name, headline),
        ui.stats([(r["result"], u"Result", None),
                  (u"%d of %d" % (len([c for c in tested if not c.get("faults")]), len(tested)), u"Test sizes passed", None),
                  (u"%d of %d" % (len(held), len(r["locks"])), u"Locks held", None),
                  (u"v%s" % r["recipe"]["version"], u"Recipe version", None)]),
        u'<div class="dt-card dt-pre">%s</div>' % u"\n".join(
            u"%d. %s" % (i + 1, esc(s)) for i, s in enumerate(steps + done["problems"])),
        u'<div class="dt-card dt-pre">%s</div>' % esc(report.as_text(r))]
out.print_html(u'<div class="dt-page">%s</div>' % u"".join(html))
if done["file"] and D.confirm(u"The report is saved", headline, yes=u"Open its folder", no=u"Close",
                              detail=u"%s\n\nin %s" % (os.path.basename(done["file"]), os.path.dirname(done["file"])),
                              eyebrow=u"Families", section=SEC):
    try:
        os.startfile(os.path.dirname(done["file"]))
    except Exception as ex:
        stop(u"The folder didn't open", u"Open it by hand. The report is there.", u"%s\n%s" % (os.path.dirname(done["file"]), ex))
