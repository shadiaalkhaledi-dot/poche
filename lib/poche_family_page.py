# -*- coding: utf-8 -*-
"""The page Build Family shows after a build.

Open at the top: did it pass, a step that only a person can do, what went wrong, which parameters to lock, and what to do now. The rest of the report is
below it in closed sections. The saved report always holds everything."""
import poche_family_record as known
import poche_family_report as report
import poche_ui as ui

SHOWN = 5                                            # how many sizes or refusals are named before "and n more"
TEXT = u"font-size:14px;line-height:1.55;color:#1b2430;white-space:pre-wrap"
CLICK = (u"var n=document.getElementById('%s'),c=document.getElementById('%s-c'),o=n.style.display=='none';"
         u"n.style.display=o?'block':'none';c.innerHTML=o?'&#9662;':'&#9656;';")
LEFT_OUT = (u"PARAMETERS TO LOCK", u"TIE THE", u"LOOK AT", u"REVIT CALLS USED")      # open at the top already, and a line only the saved report needs


def card(title, inner):
    return (u'<div class="dt-label">%s</div><div class="dt-card" style="padding:16px 22px">%s</div>' % (ui.esc(title), inner))


def row(left, inner):
    return (u'<div style="display:flex;padding:6px 0;%s"><div style="width:26px;flex-shrink:0;color:#8a8e95">%s</div>'
            u'<div style="flex:1;min-width:0">%s</div></div>' % (TEXT, left, inner))


def hand_step(r, selected):
    """the step that only a person can do, in numbered lines: tie the swapped parts, or look at a size. selected = Poch\u00e9 has selected them already."""
    out = u""
    for title, lines in report.hand_step(r):
        if selected:
            lines = [lines[0] + u" Poch\u00e9 did that for you. If nothing is blue, do it yourself."] + lines[1:]
        out += numbered(title, lines)
    first = u"".join(numbered(title, lines) for title, lines in report.place_step(r) + report.link_step(r))
    return first + out + u"".join(numbered(title, lines) for title, lines in report.look_step(r))


def numbered(title, lines):
    return card(title, u"".join(row(u"%d." % (i + 1), ui.esc(line)) for i, line in enumerate(lines)))


def tick_list(r):
    """the parameters whose Lock box in Family Types is to be ticked, one on a line, or a line that says not yet."""
    groups = report.to_tick(r)
    if report.none_to_tick(r):
        return card(u"Parameters to lock", row(u"&bull;", ui.esc(report.NONE_TO_LOCK)))
    if not groups:
        return card(u"Parameters to lock", row(u"&bull;", ui.esc(report.NOT_YET))) if r["result"] != report.PASSED and not r.get("look") else u""
    box = u'<span style="display:inline-block;width:11px;height:11px;border:1px solid #1b2430;margin-top:5px"></span>'
    inner = u'<div style="%s;padding-bottom:6px">%s</div>' % (TEXT, ui.esc(report.LOCK_HOW))
    for group, names in groups:
        inner += u'<div style="%s;color:#8a8e95;padding-top:8px">%s</div>' % (TEXT, ui.esc(group))
        inner += u"".join(row(box, u"<b>%s</b>" % ui.esc(n)) for n in names)
    return card(u"Tick Lock beside these parameters (%d)" % sum(len(names) for _, names in groups), inner)


def fold(n, title, lines):
    """one closed section. A click on its row opens it. A title with nothing under it is a plain row."""
    if not lines:
        return u'<div class="dt-row"><div class="dt-main">%s</div></div>' % ui.esc(title)
    spot = u"dt-part%d" % n
    return (u'<div class="dt-row" style="cursor:pointer" onclick="%s"><span class="dt-chev" id="%s-c">&#9656;</span>'
            u'<div class="dt-main">%s</div></div><div id="%s" class="dt-pre" style="display:none;padding:0 0 16px 16px">%s</div>'
            % (CLICK % (spot, spot), spot, ui.esc(title), spot, ui.esc(u"\n".join(lines))))


def wrong(r):
    """what to look at, in a few lines: the break, the sizes that failed, what Revit refused, and what a pass doesn't judge."""
    out, b = [], r["break"]
    if b:
        out.append(u"It stopped at step %s, %s.\n%s" % (b["step_number"], b["step"], b["error"]))
    bad = [c for c in r["cases"] if c.get("faults")]
    out += [u"%s\n%s%s" % (c["name"], c["faults"][0], u" And %d more." % (len(c["faults"]) - 1) if c["faults"][1:] else u"") for c in bad[:SHOWN]]
    if len(bad) > SHOWN:
        out.append(u"And %d more sizes, under Test sizes below." % (len(bad) - SHOWN))
    if not b:
        out += [u"By hand: %s" % (x.get("why") or x.get("error")) for x in r["refused"][:SHOWN]]
        if len(r["refused"]) > SHOWN:
            out.append(u"And %d more, under Refused below." % (len(r["refused"]) - SHOWN))
    said, d = r.get("revit_said") or [], r.get("dropped") or {}
    if said and not b:                               # after a break these words are the error itself
        out.append(u"Revit said this when it kept the family: %s%s" % (said[0]["text"], u" And %d more, below." % (len(said) - 1) if said[1:] else u""))
    late = [l for l in r.get("late") or [] if l not in (r.get("look") or [])]      # those have a card of their own
    if late:
        out.append(u"Something was right only when Revit was asked twice, at %d of the sizes: %s.%s" % (
            len(late), u"; ".join(l["type"] + u", " + (report.typed(l) or u"as it is") for l in late[:SHOWN]),
            u"" if [l for l in late if l["kept"]] else u" Once Revit had kept the family, it was right at once."))
    if r.get("without") and not b:
        out.append(u"Revit didn't take %d of the locks that hold parts to planes. This family can do without them, and the tests "
                   u"measured those parts. They are under Details." % len(r["without"]))
    for q in r.get("learned") or []:                 # nothing was measured there: a wall in a project is seldom as thick
        if q["settles"] == report.THICKER and q["answer"] != q["expected"] and not [x for x in r["refused"] if x.get("error") == q["answer"]]:
            out.append(u"The check in a thicker wall didn't run: %s Place it once in a thicker wall in a project and look." % q["answer"])
    if d.get("not judged"):
        out.append(u"Revit took out %d of the locks that hold parts to planes. %d of them could not be judged, because their planes "
                   u"never move in the tests: %s" % (len(d["locks"]), len(d["not judged"]), u", ".join(d["not judged"])))
    return out


def stands(rows, step):
    """where every family of the recipe stands, and the next step. rows = poche_family_record.stands(), step = its next_step()."""
    if not rows:
        return u""
    done = len([r for r in rows if r["done"]])
    marks = {known.WRONG: u"&#10007;", known.STEP: u"&#8226;"}
    inner = u"".join(row(u"&#10003;" if r["done"] else marks.get(r["state"], u"&#9675;"), u"<b>%s</b><br>%s" % (ui.esc(r["family"]), ui.esc(known.words(r)))) for r in rows)
    first = row(u"&#8594;", u"<b>What's next.</b> %s" % ui.esc(step)) if step else row(u"&#10003;", u"All of them passed and are saved.")
    return card(u"Where this recipe stands: %d of %d built" % (done, len(rows)), first + inner)


def set_page(out, recipe, headline, steps, stand=u""):
    """the page after a click that built all the small parts: what to do now, then a closed line for each part."""
    rows = out["rows"]
    faults = [u"%s: %s" % (r["family"], r["why"]) for r in rows if r["why"]] + list(out["problems"])
    parts = [ui.header(u"Families", u"%s, the parts" % (recipe.get("detail") or recipe["id"]), headline),
             ui.stats([(u"%d of %d" % (len([r for r in rows if r["saved"]]), len(rows)), u"Parts saved", None)]),
             card(u"What went wrong", u"".join(row(u"&bull;", ui.esc(f)) for f in faults)) if faults else u"",
             card(u"What to do now", u"".join(row(u"%d." % (i + 1), ui.esc(s)) for i, s in enumerate(steps))), stand]
    lines = [(u"%s: %s" % (r["family"], u", ".join([r["result"], u"saved" if r["saved"] else u"not saved"])),
              report.as_text(r["done"]["report"]).split(u"\n") if r["done"] else [r["why"]]) for r in rows]
    parts.append(u'<div class="dt-label">Each part &middot; click a line to open it</div><div class="dt-rows">%s</div>' % (
        u"".join(fold(i, t, text) for i, (t, text) in enumerate(lines))))
    return u'<div class="dt-page">%s</div>' % u"".join(parts)


def share_page(recipe, rows, steps):
    """the page after ticking Shared in the saved parts."""
    good = [r for r in rows if r["ok"]]
    return u'<div class="dt-page">%s</div>' % u"".join([
        ui.header(u"Families", u"%s, the parts" % (recipe.get("detail") or recipe["id"]), u"%d of %d parts are shared." % (len(good), len(rows))),
        card(u"What to do now", u"".join(row(u"%d." % (i + 1), ui.esc(s)) for i, s in enumerate(steps))),
        card(u"The parts", u"".join(row(u"&#10003;" if r["ok"] else u"&#10007;", ui.esc(u"%s %s" % (r["path"].replace(u"\\", u"/").split(u"/")[-1], r["said"]))) for r in rows))])


def page(r, name, headline, steps, problems=(), selected=False, stand=u""):
    """the html of the whole page. stand = stands(). steps and headline come from poche_family_run.summary."""
    tested = [c for c in r["cases"] if not c.get("skipped")]
    out = [ui.header(u"Families", name, headline),
           ui.stats([(u"1 step left" if r.get("by_hand") or r.get("to_place") or r.get("to_link") or r.get("look") else r["result"], u"Result", None),
                     (u"%d of %d" % (len([c for c in tested if not c.get("faults")]), len(tested)) if tested else u"None yet", u"Test sizes passed", None)]), hand_step(r, selected)]
    faults = wrong(r) + list(problems)
    broke = r["break"] or [c for c in r["cases"] if c.get("faults")]
    told = card(u"What went wrong" if broke else u"Look at this",
                u"".join(row(u"&bull;", ui.esc(f)) for f in faults)) if faults else u""
    out += [tick_list(r), told] if report.to_tick(r) or r["result"] == report.PASSED else [told, tick_list(r)]
    out.append(card(u"What to do now", u"".join(row(u"%d." % (i + 1), ui.esc(s)) for i, s in enumerate(steps))) + stand)
    parts = [(t, lines) for t, lines in report.sections(r) if not t.upper().startswith(LEFT_OUT)]
    out.append(u'<div class="dt-label">Details of %s &middot; click a line to open it</div><div class="dt-rows">%s</div>' % (
        ui.esc(name), u"".join(fold(i, t, lines) for i, (t, lines) in enumerate(parts))))
    return u'<div class="dt-page">%s</div>' % u"".join(out)
