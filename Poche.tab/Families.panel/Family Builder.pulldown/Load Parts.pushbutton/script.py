# -*- coding: utf-8 -*-
"""Families > Load Parts.

Loads the parts that Poché saved into the open family, over the ones that are in it. It says which file it takes for each part, checks that every link
and size still works, and undoes all of it if not. The work and the reasons for the care are in lib/poche_family_load.py.

Until it has passed in Revit once on this computer, it only runs in a copy with TRIAL in its name. Build Family still loads nothing.
"""
__title__ = "Load\nParts"
__doc__ = (u"Loads the parts that Poch\u00e9 saved into the family that is open, over the old ones, and checks that the family still works.\n\n"
           u"Use when: you made the saved parts shared, or built them again, and the bigger family needs the new ones. Or before a build, when parts are missing.\n"
           u"Changes in the model: replaces the parts in the open family. One undo step, and everything is undone if a link or a size stops working. It doesn't save.")

import os

from pyrevit import revit, script
import poche_dialogs as D
import poche_family_listen as listen
import poche_family_load as loading
import poche_family_record as known
import poche_family_run as run
import poche_ui as ui

SEC = "families"
doc = revit.doc
home = os.path.join(ui.exchange_dir(__file__), "families")
reports, built, begun = [os.path.join(home, n) for n in ("reports", "built", "main")]
downloads = os.path.join(os.path.expanduser("~"), "Downloads")


def stop(title, message, detail=None):
    """say why, and leave. Only before anything is loaded: after script.exit() Revit takes back what the click did."""
    D.notice(title, message, detail=detail, eyebrow=u"Families", section=SEC, ok=u"Close")
    script.exit()


if doc is None or not doc.IsFamilyDocument:
    stop(u"Open the family first", u"Open the family that holds the parts, then click Load Parts again.")
for folder in (built, begun):
    try:
        known.tidy(folder, os.path.join(home, "backups"))
    except Exception:                                # a backup is never picked anyway
        pass
recipes = [f["recipe"] for f in run.find([os.path.join(home, "recipes"), downloads])]
rows, lost = loading.wanted(doc, recipes, reports, [built, begun])
if not rows:
    stop(u"No saved parts for this family", u"Poch\u00e9 knows no saved file of a part in this family. Build the parts first, or load them by hand.",
         u"\n".join([u"It still needs:"] + lost) if lost else None)
if loading.first_on_a_copy(reports) and not loading.is_copy(doc):
    stop(u"Try it on a copy first", u"This button hasn't run in Revit yet. Use File > Save As > Family, put TRIAL at the end of the name, and click Load Parts again in that copy.",
         u"For example: %s TRIAL" % loading.title(doc))

lines, places = [], sorted(set(os.path.dirname(r["path"]) for r in rows))
for place in places:
    lines += [u"From %s:" % place] + [u"%s%s, saved after the build of %s" % (r["family"], u"" if r["inside"] else u" (new here)", r["when"]) for r in rows
                                      if os.path.dirname(r["path"]) == place] + [u""]
if lost:
    lines += [u"No saved file, load by hand:"] + lost
if D.confirm(u"Load %d part%s into %s?" % (len(rows), u"" if len(rows) == 1 else u"s", loading.title(doc)),
             u"They replace the ones in this family. Poch\u00e9 checks every link and size before and after, and undoes all of it if something stops working. "
             u"Nothing is saved.", yes=u"Load them", detail=u"\n".join(lines).strip(), eyebrow=u"Families", section=SEC):
    done = loading.load(doc, rows, reports, u"Poche button", listen=listen.listen)
    out = script.get_output()                        # no script.exit() from here on: Revit would take the parts out again
    ui.setup(out, u"Poch\u00e9 \u00b7 Load Parts", SEC)
    out.print_html(loading.page(done))
    if done["file"] and D.confirm(u"The report is saved", loading.headline(done["report"]) + u"\n\nThe page behind this window says what to do now.",
                                  yes=u"Open its folder", no=u"Close", detail=u"%s\n\nin %s" % (os.path.basename(done["file"]), os.path.dirname(done["file"])),
                                  eyebrow=u"Families", section=SEC):
        try:
            os.startfile(os.path.dirname(done["file"]))
        except Exception as ex:
            D.notice(u"The folder didn't open", u"Open it by hand. The report is there.", detail=u"%s\n%s" % (os.path.dirname(done["file"]), ex),
                     eyebrow=u"Families", section=SEC, ok=u"Close")
