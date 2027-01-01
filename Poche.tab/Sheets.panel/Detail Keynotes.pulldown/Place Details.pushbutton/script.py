# -*- coding: utf-8 -*-
"""Sheets > Detail Keynotes > Place Details. The details of a door or wall type on the open sheet, in columns.

Details that are on the sheet move to their place. Those that aren't there yet, and are loaded, get a view and their
keynotes. It works with some of them loaded, and again when more come in. Layout: poche_details.arrange.
"""
__title__ = "Place Details"
__doc__ = (u"Puts the details of a door or wall type on the open sheet: two above each other and lined up, the next two beside "
           u"them, in the boxes of your title block. You see the sheet before anything changes.\n\n"
           u"Use when: another detail family is loaded, or the details on a sheet need lining up.\n"
           u"Changes in the model: adds views with their keynotes, and moves the details on this sheet. A keynote schedule stays where it is. "
           u"One undo step.")

import difflib
import os

from pyrevit import DB, revit
import poche_details as P
import poche_details_breaks as B
import poche_details_frame as F
import poche_details_revit as R
import poche_details_window as W
import poche_dialogs as D
from poche_details_run import Run
import poche_ui as ui

doc = revit.doc
run = Run(doc, ui.exchange_dir(__file__), u"Place Details")


def boxes(paper):
    """the title block's boxes: read, known, or shown by three corners. Returns what to report."""
    frame = F.Frame(doc, paper, run.home)
    if not frame.cells and D.confirm(
            u"Show Poch\u00e9 the boxes?", u"Poch\u00e9 can't read the boxes of this title block. Click three corners: the upper left corner of "
            u"all the boxes, the lower right corner of the first box, and the lower right corner of all the boxes. Zoom in for each, "
            u"so it is exact. It is asked once for this title block.", yes=u"Show them", no=u"Skip", eyebrow=run.name):
        try:
            from Autodesk.Revit.UI.Selection import ObjectSnapTypes
            snap, x, y = ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections, paper.corner[0], paper.corner[1]
            spots = [revit.uidoc.Selection.PickPoint(snap, u"Click the %s" % w) for w in (
                u"upper left corner of all the boxes", u"lower right corner of the first box", u"lower right corner of all the boxes")]
            if not frame.shown(*[(p.X * R.MM - x, p.Y * R.MM - y) for p in spots]):
                frame.said.append(u"The three corners don't make boxes on this sheet.")
        except Exception as ex:                                      # Esc too: even gaps instead
            frame.said.append(u"No box was shown: %s" % ex)
    paper.cells, paper.border = frame.cells, frame.border
    return frame.said


def on_views(plan, matches, paper, one, titles):
    """the keynotes for details that have a view already: [(Plan, Spot)]. What can be placed is added to the plan."""
    out, there = [], dict((x.family, x) for x in [R.Spot(*x) for x in paper.loose.values()] + R.spots(doc, paper.sheet))
    for i, v in enumerate(plan.views):
        if v[u"title"] not in titles or v[u"family"] not in there:
            continue
        sub = P.Plan(plan.set, [v], matches, P.page(v), [], True)
        try:
            R.place_here(doc, sub, one, there[v[u"family"]])
        except Exception as ex:
            plan.why.append((v[u"title"], u"Every note", [u"%s" % ex]))
            continue
        plan.why += sub.why
        plan.ways.update(((i, k), way) for (_, k), way in sub.ways.items())
        if sub.ways or sub.again or sub.updated:
            out.append((sub, there[v[u"family"]]))
    return out


def cuts(s, views, sheet):
    """(which break line, how many ends need one). The one that a person placed on these details, or else asked once for the model."""
    here = [x for x in R.spots(doc, sheet) if x.family in [v[u"family"] for v in views]]
    count = len(B.ends(doc, here, s)) + sum(len(v.get(u"cuts") or []) for v in views if v[u"family"] not in [x.family for x in here])
    if not count:
        return None, 0
    pick, all_ = B.placed(doc, here), R.break_lines(doc)
    if pick is not None:
        return pick, count
    names = dict((u"%s | %s" % (R.name_of(k.Family), R.name_of(k)), k) for k, _ in all_)
    path = os.path.join(run.home, u"break lines.json")
    kept = P.Memory(path)
    start = kept.data.get(run.model)
    if start != B.DRAWN and start not in names:
        start = next((n for n in sorted(names) if u"single" in n.lower()), sorted(names)[0] if names else B.DRAWN)
    options = [(u"%s | %s" % (R.name_of(k.Family), R.name_of(k)), R.name_of(k.Family), u"Type %s, placed %d times in this project" % (R.name_of(k), n))
               for k, n in all_[:8]]
    if start in names and start not in [x[0] for x in options]:
        options.append((start, R.name_of(names[start].Family), u"Type %s" % R.name_of(names[start])))
    options += [(B.DRAWN, u"Drawn by Poch\u00e9", u"Lines on a masking region, no family"), (u"none", u"No break lines", None)]
    got = D.choose(u"Which break line?", options, message=u"Cut ends that need one: %d. Poch\u00e9 sizes and turns it, and it hides what is beyond." % count,
                   eyebrow=run.name, start=start)
    if got in (None, u"none"):
        return None, 0
    kept.data[run.model] = got
    try:
        P.write_json(path, kept.data)
    except (IOError, OSError):
        pass
    return names.get(got, B.DRAWN), count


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
    one, state = R.seed(doc, None, paper.homes), W.State([s])
    bare = [t for t in paper.bare if t in paper.old or t in paper.loose]
    state.ticked = [v[u"title"] for v in views if v[u"title"] in bare or v[u"title"] not in paper.old and v[u"title"] not in paper.loose]
    if one is None and state.ticked and not D.confirm(
            u"Place one keynote by hand first", R.NO_SEED + u" Without it the details come without keynotes.",
            yes=u"Go on without", no=u"Stop here", eyebrow=run.name):
        return
    said = boxes(paper)
    if state.ticked and not run.notes(state):
        return
    matches = P.match(s, P.keys_of(views), P.open_notes(R.keynotes(doc)), run.memory.of(run.model, s))
    swaps, codes, told = run.codes(s, views, matches)
    said += told
    plan = P.Placed(s, views, matches, paper)
    plan.recoded = len(swaps)
    plan.notes += codes
    if not plan.fits:
        run.say(u"No room on this sheet", u"The details don't fit beside what is there. Make room, or open another sheet.")
        return
    missing = [v for v in s[u"views"] if v not in views]
    if missing:
        names = sorted(set(f for f, _ in have))
        for v in missing:
            if v[u"family"] in names:
                near = u"The family is here, but not its type %s." % v[u"type"]
            else:
                near = difflib.get_close_matches(v[u"family"], [n for n in names if n not in [x[u"family"] for x in s[u"views"]]], 1, 0.8)
                near = u"This project has %s. If that is the one, rename it." % near[0] if near else u"Load it, then press Place Details again."
            plan.absent.append(u"Not found: %s. Poché looks for the family %s. %s" % (v[u"title"], v[u"family"], near))
        said += plan.absent
        said += [u"Not found: %s. Its family is %s, type %s." % (v[u"title"], v[u"family"], v[u"type"]) for v in missing]
        said.append(u"Detail families here: %s" % u", ".join(sorted(set(f for f, _ in have))[:60]))
    if paper.cells and not plan.in_cells:
        plan.notes.append(u"The details need more boxes than are free here, so they get even gaps.")
    plan.notes += paper.elsewhere + [u"%s uses its view from an earlier run, %s." % (t, R.name_of(paper.loose[t][0])) for _, t in sorted(plan.loose.items())]
    plan.notes += [u"%s stays at 1 : %d. The detail file has 1 : %d." % (v[u"title"], paper.old[v[u"title"]][1], v[u"scale"])
                   for v in views if v[u"title"] in paper.old and paper.old[v[u"title"]][1] != v[u"scale"]]
    pick, wanted = cuts(s, views, sheet)
    plan.breaks = wanted
    if pick is not None:
        plan.notes.append(u"Break lines: %s" % (u"drawn by Poch\u00e9." if pick == B.DRAWN else u"%s, sized and turned for each end." % R.name_of(pick.Family)))
    if paper.upright:
        plan.notes.append(u"%d keynote%s on %s side. Poché turns %s level." % ((len(paper.upright),) + (
            (u" stands", u"its", u"it") if len(paper.upright) == 1 else (u"s stand", u"their", u"them"))))
    more = []
    if one is None and state.ticked:
        plan.ways, plan.why = {}, [(u"", u"Every note", [R.NO_SEED])]
    else:
        def trial():
            R.try_notes(doc, plan, one)
            return on_views(plan, matches, paper, one, bare) if one is not None else []
        try:
            more = R.with_codes(doc, swaps, trial)
        except Exception as ex:
            run.say(u"Nothing was changed", u"Revit didn't let Poch\u00e9 place these details.", u"%s\n%s" % (ex, run.report(plan, one, ex) or u""))
            return
    if more:
        plan.notes.append(u"Keynotes also go on what is here already: %s." % u", ".join(sub.views[0][u"title"] for sub, _ in more))
    plan.said += plan.notes + paper.seen + said + [u"Places: %s" % (u"the title block's %d by %d boxes" % paper.cells[4:] if plan.in_cells else u"even gaps")]
    path = run.report(plan, one)
    if not W.preview(plan, sheet.SheetNumber, path):
        return
    side = B.side(doc, pick.Family, plan.said) if pick not in (None, B.DRAWN) else None         # reads the family: before any change
    group = DB.TransactionGroup(doc, u"Poch\u00e9: place details")
    group.Start()
    try:
        R.put_codes(doc, swaps)
        placed = blank = 0
        turned = R.turn(doc, paper.upright, plan.said) if paper.upright else 0
        for sub, spot in more:
            try:
                placed += R.place_here(doc, sub, one, spot, True) - sub.unsure
                blank += sub.unsure
            except Exception as ex:                                  # its own step is taken back, and the rest goes on
                plan.said.append(u"No keynotes on %s. %s" % (sub.views[0][u"title"], ex))
        if more or turned:                                                     # their boxes have grown: measure and plan again
            now = R.OnSheet(doc, sheet, s)
            now.cells, now.border = paper.cells, paper.border
            again = P.Placed(s, views, matches, now)
            if again.fits:
                again.ways, again.why, again.said, again.notes = plan.ways, plan.why, plan.said, plan.notes
                plan, paper = again, now
        made = R.make(doc, plan, paper, one)
        made.tags, made.blank = made.tags + placed, made.blank + blank
        cut = B.place(doc, R.spots(doc, sheet), s, pick, side, plan.said) if pick is not None else 0
        if cut:                                                      # the views have grown: centre them again
            now = R.OnSheet(doc, sheet, s)
            now.cells, now.border = paper.cells, paper.border
            again = P.Placed(s, [v for v in views if v[u"title"] in now.old], matches, now)
            if again.fits:
                made.said += [x for x in R.make(doc, again, now, one).said if x not in made.said]
        group.Assimilate()
        run.done = u"The change is made, but Poch\u00e9 stopped after that. Ctrl+Z takes it back."
    except Exception as ex:
        if group.HasStarted() and not group.HasEnded():
            group.RollBack()
        run.say(u"Nothing was changed", u"Revit didn't accept it.", u"%s\n%s" % (ex, run.report(plan, one, ex) or u""))
        return
    plan.said += made.said
    path = run.report(plan, one)
    lines = [u"New: %s" % x for x in made.views] + [u"Moved: %s" % x for _, x in sorted(plan.old.items())]
    if swaps:
        lines.append(u"Codes replaced: %s" % u", ".join(sorted(set(u"%s to %s" % (x.old, x.new) for x in swaps))))
    lines.append(u"Keynotes: %d%s" % (made.tags, u", and %d more came out blank" % made.blank if made.blank else u""))
    if pick is not None:
        lines.append(u"Break lines: %d of %d" % (cut, wanted))
        lines += [x for x in plan.said if x.startswith(u"Break line on") and u"doesn't fit" in x]
    if turned:
        lines.append(u"Turned level: %d" % turned)
    if made.said:
        lines += [u""] + made.said
    if plan.why:
        lines += [u"", u"Keynotes left out:"] + W.left_out(plan)
    run.say(u"The details are on %s" % sheet.SheetNumber, u"Ctrl+Z takes it all back.", u"\n".join(lines + [u"The report: %s" % path] * bool(path)))


run.go(main)
