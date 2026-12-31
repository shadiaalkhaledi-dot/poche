# -*- coding: utf-8 -*-
"""Sheets > Detail Keynotes > Place Details. The details of a door or wall type on the open sheet, in columns.

Details that are on the sheet move to their place. Those that aren't there yet, and are loaded, get a view and their
keynotes. It works with some of them loaded, and again when more come in. Layout: poche_details.arrange.
"""
__title__ = "Place Details"
__doc__ = (u"Puts the details of a door or wall type on the open sheet: two above each other and lined up, the next two beside "
           u"them, and the keynote list to the right. You see the sheet before anything changes.\n\n"
           u"Use when: another detail family is loaded, or the details on a sheet need lining up.\n"
           u"Changes in the model: adds views with their keynotes, and moves the details and the keynote list on this sheet. "
           u"One undo step.")

from pyrevit import DB, revit
import poche_details as P
import poche_details_revit as R
import poche_details_window as W
import poche_dialogs as D
from poche_details_run import Run
import poche_ui as ui

doc = revit.doc
run = Run(doc, ui.exchange_dir(__file__), u"Place Details")


def main():
    if not run.ready():
        return
    sheet = doc.ActiveView
    if not isinstance(sheet, DB.ViewSheet):
        run.say(u"Open the sheet first", u"Open the sheet that the details go on, then press Place Details again.")
        return
    have = R.loaded(doc)
    sets = [s for s in run.sets if any((v[u"family"], v[u"type"]) in have for v in s[u"views"])]
    if not sets:
        run.say(u"No details loaded yet", u"Load at least one detail family into this project first.")
        return
    i = 0
    if len(sets) > 1:
        i = D.choose(u"Which details?", [(u"%d" % n, s[u"name"], u"%d details" % len(s[u"views"])) for n, s in enumerate(sets)], eyebrow=run.name)
        if i is None:
            return
    s = sets[int(i)]
    try:
        paper = R.OnSheet(doc, sheet, s)
    except Exception as ex:
        run.say(u"Nothing was changed", u"Poch\u00e9 can't read this sheet.", u"%s" % ex)
        return
    views = [v for v in s[u"views"] if v[u"title"] in paper.old or (v[u"family"], v[u"type"]) in have]
    state = W.State([s])
    state.ticked = [v[u"title"] for v in views if v[u"title"] not in paper.old]
    if state.ticked and not run.notes(state):
        return
    matches = P.match(s, P.keys_of(views), P.open_notes(R.keynotes(doc)), run.memory.of(run.model, s))
    plan, one = P.Placed(s, views, matches, paper), R.seed(doc)
    if not plan.fits:
        run.say(u"No room on this sheet", u"The details don't fit beside what is there. Make room, or open another sheet.")
        return
    missing = [v[u"title"] for v in s[u"views"] if v not in views]
    if missing:
        plan.notes.append(u"Not loaded yet: %s. Press Place Details again when they are." % u", ".join(missing))
    plan.notes += [u"%s stays at 1 : %d. The detail file has 1 : %d." % (v[u"title"], paper.old[v[u"title"]][1], v[u"scale"])
                   for v in views if v[u"title"] in paper.old and paper.old[v[u"title"]][1] != v[u"scale"]]
    if one is None and state.ticked:
        plan.ways, plan.why = {}, [(u"", u"Every note", [R.NO_SEED])]
    else:
        try:
            R.try_notes(doc, plan, one)
        except Exception as ex:
            run.say(u"Nothing was changed", u"Revit didn't let Poch\u00e9 place these details.", u"%s\n%s" % (ex, run.report(plan, one, ex) or u""))
            return
    plan.said.append(u"Places: %s" % (u"the title block's %d by %d cells" % paper.cells[4:] if paper.cells else u"even gaps"))
    path = run.report(plan, one)
    if not W.preview(plan, sheet.SheetNumber, path):
        return
    try:
        made = R.make(doc, plan, paper, one)
    except Exception as ex:
        run.say(u"Nothing was changed", u"Revit didn't accept it.", u"%s\n%s" % (ex, run.report(plan, one, ex) or u""))
        return
    plan.said += made.said
    path = run.report(plan, one)
    lines = [u"New: %s" % x for x in made.views] + [u"Moved: %s" % x for _, x in sorted(plan.old.items())]
    lines.append(u"Keynotes: %d%s" % (made.tags, u", and %d more came out blank" % made.blank if made.blank else u""))
    if made.said:
        lines += [u""] + made.said
    if plan.why:
        lines += [u"", u"Keynotes left out:"] + W.left_out(plan)
    run.say(u"The details are on %s" % sheet.SheetNumber, u"Ctrl+Z takes it all back.", u"\n".join(lines + [u"The report: %s" % path] * bool(path)))


main()
