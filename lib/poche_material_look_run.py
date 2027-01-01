# -*- coding: utf-8 -*-
"""Material Look, step by step: the questions, the preview, one undo step, and the report."""
import io
import os
import time
import traceback

from pyrevit import DB, revit, script
from poche_names import name_of
import poche_dialogs as D
import poche_material_look as L
import poche_ui as ui

EYE, SEC = u"Materials", "families"
COPY, ALIKE, NAME, PICK, KEEP = u"copy", u"alike", u"name", u"pick", u"keep"
CLICK, LIST, CLEAR = u"click", u"list", u"clear"
RENDERED = (u"The linked material takes its shading colour from its rendered look. Poch\u00e9 copies the colour Revit gives for it: "
            u"check it in a shaded view.")


def say(title, message, detail=None):
    D.notice(title, message, detail=detail, eyebrow=EYE, section=SEC, ok=u"Close")


def run(script_file):
    home, state = os.path.join(ui.exchange_dir(script_file), "materials"), {"in": False}
    try:
        _run(revit.doc, home, state)
    except Exception as ex:
        trace = traceback.format_exc()
        trace = trace if isinstance(trace, type(u"")) else trace.decode("utf-8", "replace")
        what = u"The new look is in, but Poch\u00e9 couldn't read it back." if state["in"] else u"Nothing was changed."
        path = save(home, u"MATERIAL LOOK\nresult     STOPPED. %s\n\n%s" % (what, trace))
        say(u"Poch\u00e9 stopped", u"Something went wrong. %s Send the report back." % what,
            u"%s%s" % (ex, u"\n\nReport: %s" % path if path else u""))


def save(home, text):
    """the report's path, or None when it can't be written."""
    path = os.path.join(home, u"Material look %s.txt" % time.strftime("%Y-%m-%d %H%M%S"))
    try:
        if not os.path.isdir(home):
            os.makedirs(home)
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path
    except (IOError, OSError):
        return None


# ---- the questions ---------------------------------------------------------------------------
def pick_link(doc):
    there, away = L.links(doc)
    gone = u"Not loaded: %s" % u", ".join(away) if away else None
    if not there:
        say(u"No linked model is loaded", u"Load the link in Manage Links, then click Material Look again." if away else
            u"This model has no links to copy a material from.", gone)
        return None
    if len(there) == 1 and not away:
        return there[0]
    key = D.pick([(i, None, x[0], None) for i, x in enumerate(there)], u"Which linked model has the material?", button=u"Next",
                 noun=u"links", message=gone, eyebrow=EYE, section=SEC)
    return there[key] if key is not None else None


def click_link():
    """(name, document, element) of what the person clicks in a linked model, or None."""
    from Autodesk.Revit.Exceptions import OperationCanceledException
    from Autodesk.Revit.UI.Selection import ObjectType
    try:
        picked = revit.uidoc.Selection.PickObject(ObjectType.LinkedElement, u"Click the wall that looks right, in the linked model")
    except OperationCanceledException:
        return None
    other = revit.doc.GetElement(picked.ElementId).GetLinkDocument()
    return other.Title, other, other.GetElement(picked.LinkedElementId)


def pick_source(doc):
    """((name, document), material) in a linked model, or None."""
    there, away = L.links(doc)
    how = D.choose(u"Where is the look you want?", [
        (CLICK, u"Click it in the model", u"Poch\u00e9 lists the materials that are on that wall, and their hatches"),
        (LIST, u"Pick it from a list", u"Every material in the linked model")], eyebrow=EYE, section=SEC) if there else LIST
    if how is None:
        return None
    if how == CLICK:
        hit = click_link()
        if hit is None:
            return None
        link, e = hit[:2], hit[2]
        some, paint = L.materials_on(link[1], e)
        if some:
            plain = not any(L.hatch(link[1], m) for m in some)
            m = pick_material(link[1], u"Which of its materials?", (
                u"None of these has a surface hatch. Lines you see there come from the view, such as a filter, not from a material."
                if plain else u"The hatch each one shows is on the right."), u"Next", some, paint)
            return (link, m) if m is not None else None
        say(u"No material on that", u"Revit gives no material for it. Pick it from the list instead.")
    else:
        link = pick_link(doc)
        if link is None:
            return None
    m = pick_material(link[1], u"Which material has the look?", u"These are the materials in %s. Nothing changes there." % link[0],
                      u"Next", L.materials(link[1]))
    return (link, m) if m is not None else None


def pick_material(doc, title, message, button, some, paint=()):
    rows = []
    for i, m in enumerate(some):
        said = L.hatch(doc, m) or u"no hatch"
        rows.append((i, None, name_of(m), said + (u", painted" if m.Id.ToString() in paint else u"")))
    key = D.pick(rows, title, message=message, button=button, noun=u"materials", eyebrow=EYE, section=SEC)
    return some[key] if key is not None else None


def choose_keynote(note, now, here, order):
    """(the code to set or None to leave it, go on?)"""
    if note.state in (u"same", u"unread"):
        return note.code, True
    options = []
    if note.state == u"none":
        title, message = u"The linked material has no keynote", u"Its keynote field is empty."
    elif note.state == u"name":
        title = u"Use %s as the keynote?" % note.code
        message = u"The linked material's keynote field is empty, but its name starts with %s." % note.code
        options.append((NAME, u"Use %s" % note.code, u"Here it says: %s" % note.here))
    else:
        title = (u"%s isn't in this project's keynotes" if note.state == u"missing" else
                 u"%s says something else here") % note.code
        message = u"In the linked model %s says: %s" % (note.code, note.there or u"nothing Poch\u00e9 can read")
        if note.alike:
            options.append((ALIKE, u"Use %s" % note.alike, u"It says the same in this project"))
        options.append((COPY, u"Copy %s anyway" % note.code, u"Here it says: %s" % note.here if note.here else
                        u"A tag will have no text until the code is in your keynote file"))
    if order:
        options.append((PICK, u"Pick another keynote", u"From this project's own list"))
    options.append((KEEP, u"Leave my keynote as it is", u"Now: %s" % (now or u"empty")))
    answer = D.choose(title, options, message=message, eyebrow=EYE, section=SEC, foot=u"Poch\u00e9 never writes to the keynote file.")
    if answer == PICK:
        code = D.pick([(c, c, here[c], None) for c in order if c], u"Which keynote?", noun=u"keynotes", lead_width=90, width=760,
                      eyebrow=EYE, section=SEC)
        return code, code is not None
    return {COPY: note.code, NAME: note.code, ALIKE: note.alike}.get(answer), answer is not None


def choose_patterns(look, mine):
    """({slot: where its pattern comes from}, {slot: the open model's Pattern or None}, [in words]), or None when closed."""
    plan, used, said, asked = {}, {}, [], {}
    for slot, title in L.SLOTS:
        p = look.patterns[slot]
        if p is None:
            continue
        state, here = mine.match(p)
        key = (p.name.lower(), p.model)
        if state == L.CLASH:
            if key not in asked:
                new = mine.free_name(p.name)
                asked[key] = D.choose(u"Two patterns are called %s" % p.name, [
                    (new, u"Bring the linked one in", u"As %s. Yours stays as it is" % new),
                    (KEEP, u"Use this project's own", u"The lines will differ from the linked model")],
                    message=u"The linked model's has other lines than yours.", eyebrow=EYE, section=SEC)
            if asked[key] is None:
                return None
            if asked[key] != KEEP:
                here, new = None, asked[key]
                said.append(u"%s: %s is added as %s. Your own stays as it is." % (title, p.name, new))
            else:
                said.append(u"%s: this project's own %s is used. Its lines differ from the linked one's." % (title, p.name))
        elif state == L.MISSING:
            new = p.name
            said.append(u"%s: %s isn't in this project, so it is added." % (title, p.name))
        elif state == L.RENAMED:
            said.append(u"%s: %s is called %s here. The lines are the same." % (title, p.name, here.name))
        plan[slot], used[slot] = (here.id if here is not None else (p, new)), here
    return plan, used, said


def keep_mine(look, now, plan, used):
    """where the linked material has no pattern and yours has one, asks which it should be. Kept ones join the look as they are.
    False when closed."""
    mine = [(s, t) for s, t in L.SLOTS if look.patterns[s] is None and now.patterns[s] is not None]
    if not mine:
        return True
    words = u", ".join(u"%s %s" % (t.lower(), now.patterns[s].words()) for s, t in mine)
    answer = D.choose(u"The linked material has no %s" % u" and no ".join(t.lower() for s, t in mine), [
        (KEEP, u"Keep mine", words), (CLEAR, u"Take mine away", u"As in the linked model")],
        message=u"Yours has one.", eyebrow=EYE, section=SEC)
    if answer == KEEP:
        for s, t in mine:
            look.patterns[s] = used[s] = now.patterns[s]
            look.colors[s], plan[s] = now.colors[s], now.patterns[s].id
    return answer is not None


# ---- the preview --------------------------------------------------------------------------------
def told(color):
    return u"RGB %d, %d, %d" % color if color else u"no colour"


def rows_of(now, then, note_now, note_then, shown=None):
    """[(title, picture before, words before, picture after, words after)]. shown: {slot: Pattern} what the after one will use."""
    def shade(x):
        return u"%s%s" % (told(x.color), u", from its rendered look" if x.rendered else u"")
    after = then.color or now.color
    out = [(u"Shading colour", L.picture(None, None, now.color or (255, 255, 255)), shade(now),
            L.picture(None, None, after or (255, 255, 255)), told(after)),
           (u"Transparency", u"", u"%d%%" % now.clear, u"", u"%d%%" % then.clear)]
    for slot, title in L.SLOTS:
        cells = [title]
        for x in (now, then):
            p = x.patterns[slot]
            if p is not None and x is then and shown is not None:
                p = shown.get(slot) or p
            color = x.colors[slot] or now.colors[slot]
            cells += [L.picture(p, color), u"%s, %s" % (p.words(), told(color)) if p is not None else u"None"]
        out.append(tuple(cells))
    return out + [(u"Keynote", u"", note_now, u"", note_then)]


def render(out, title, sub, rows, more, changed):
    try:
        out.clear()
    except Exception:
        pass
    ui.setup(out, u"Poch\u00e9 \u00b7 Material Look", SEC)
    cell = u'<td style="padding:10px 14px 10px 0;border-top:1px solid #e6e0d7;vertical-align:top;font-size:13px;width:%d%%">%s</td>'
    lines = [u"<tr>%s</tr>" % u"".join(cell % (w, u'<span class="dt-label">%s</span>' % h)
                                       for w, h in ((24, u""), (38, u"Before"), (38, u"After")))]
    for name, pic_a, a, pic_b, b in rows:
        lines.append(u"<tr>%s%s%s</tr>" % (
            cell % (24, ui.dot("attention" if name in changed else "none") + ui.esc(name)),
            cell % (38, u"%s<div>%s</div>" % (pic_a, ui.esc(a))), cell % (38, u"%s<div>%s</div>" % (pic_b, ui.esc(b)))))
    extra = u'<div class="dt-label">Good to know</div><div class="dt-card dt-pre">%s</div>' % ui.esc(u"\n".join(more)) if more else u""
    out.print_html(u'<div class="dt-page">%s<table style="width:100%%;border-collapse:collapse;margin-bottom:28px">%s</table>%s%s</div>'
                   % (ui.header(EYE, title, sub), u"".join(lines), extra,
                      ui.footer([u"Material", u"FillPatternElement", u"KeynoteTable"])))


def report(result, link, source, target, rows, more, read, back=None):
    """rows: before and planned. read: {title: words} of the linked material. back: {title: words} read back after."""
    lines = [u"MATERIAL LOOK", u"when       %s" % time.strftime("%Y-%m-%d %H:%M"), u"result     %s" % result,
             u"from       %s, in %s" % (source, link), u"to         %s" % target, u"", u"BEFORE AND AFTER"]
    for name, pic_a, a, pic_b, b in rows:
        lines.append(u"%s: %s  ->  %s" % (name, a, b))
    lines += [u"", u"PATTERNS"]
    for name, pic_a, a, pic_b, b in rows:
        if name in read:
            lines.append(u"%s: linked %s | to set %s | reads back %s" % (name, read[name], b, (back or {}).get(name, u"nothing, not set")))
    return u"\n".join(lines + ([u"", u"NOTES"] + more if more else [])) + u"\n"


# ---- the work -------------------------------------------------------------------------------------
def worded(code, notes):
    return (u"%s, %s" % (code, notes[code]) if notes.get(code) else u"%s, not in this project's keynotes" % code) if code else u"Empty"


def _run(doc, home, state):
    if doc is None or doc.IsFamilyDocument:
        return say(u"Open the project first", u"Material Look works in a project, not in a family.")
    if doc.IsReadOnly:
        return say(u"This model is read only", u"Open a model you can change, then click Material Look again.")
    found = pick_source(doc)
    if found is None:
        return
    link, source = found
    look = L.Look(link[1], source)
    read = dict((t, u"%s, %s" % (look.patterns[s].words(), told(look.colors[s])) if look.patterns[s] is not None else u"None")
                for s, t in L.SLOTS)
    target = pick_material(doc, u"Which of your materials gets it?",
                           u"It gets the look of %s and keeps its own name." % look.name, u"Next", L.materials(doc))
    if target is None:
        return
    why = L.held(doc, target)
    if why:
        return say(u"This material can't be changed now", why + u" Nothing was changed.", name_of(target))

    now, (here, order) = L.Look(doc, target), L.notes_of(doc)
    note = L.Note(look, L.notes_of(link[1])[0], here)
    code, on = choose_keynote(note, now.keynote, here, order)
    if not on:
        return
    chosen = choose_patterns(look, L.Patterns(doc))
    if chosen is None:
        return
    plan, used, more = chosen
    if look.patterns[L.SLOTS[0][0]] is None:
        more.append(u"The linked material has no surface hatch. Lines you see on that wall come from another material or from the view. "
                    u"To find out, start again and click the wall.")
    if not keep_mine(look, now, plan, used):
        return
    changed = L.differences(now, look, used)
    if code is not None and code != now.keynote:
        changed.append(u"Keynote")
    if not changed:
        return say(u"Nothing to change", u"%s already has this look and this keynote." % now.name)

    if look.rendered:
        more.append(RENDERED)
    if look.color is None:
        more.append(u"The linked material has no valid shading colour, so yours stays.")
    if now.rendered:
        more.append(u"Your material took its shading colour from its rendered look. That is switched off, or the new colour won't show.")
    try:
        types, placed = L.users(doc, target)
        more.append(u"%d wall, floor, ceiling and roof types have this material in a layer, %d placed. They all change look. "
                    u"Family parts and painted faces aren't counted." % (types, placed))
    except Exception as ex:
        more.append(u"Poch\u00e9 couldn't count where this material is used. Everything that has it changes look. (%s)" % ex)
    more.append(u"The rendered look (Realistic views and renderings) stays as it is.")
    rows = rows_of(now, look, worded(now.keynote, here), worded(now.keynote if code is None else code, here), used)
    out = script.get_output()
    render(out, now.name, u"Nothing changes until you confirm. The look comes from %s." % look.name, rows, more, changed)
    if not D.confirm(u"Give %s this look?" % now.name, u"Only this material changes, and it keeps its name. One undo takes it back.",
                     yes=u"Do it", detail=u"\n".join([u"%s: %s" % (r[0], r[4]) for r in rows if r[0] in changed] + [u""] + more),
                     eyebrow=EYE, section=SEC, width=620):
        return

    error = None
    change = DB.Transaction(doc, u"Poch\u00e9: material look")
    change.Start()
    try:
        said = L.put(doc, target, look, plan, code)
        if change.Commit() != DB.TransactionStatus.Committed:
            error = u"Revit did not keep the change."
        state["in"] = error is None
    except Exception as ex:
        error = u"%s" % ex
    finally:
        if change.HasStarted() and not change.HasEnded():
            change.RollBack()
    if error:
        path = save(home, report(u"NOTHING CHANGED: %s" % error, link[0], look.name, now.name, rows, more, read))
        return say(u"Nothing was changed", u"Revit did not accept the new look. Everything was undone.",
                   error + (u"\n\nReport: %s" % path if path else u""))

    # read it back. The change is in: from here on nothing may look like a failure
    after, more = L.Look(doc, target), more + said
    want = dict((s, L.Pattern(doc.GetElement(p)) if not isinstance(p, tuple) else p[0]) for s, p in plan.items())
    left = [t for t in L.differences(after, look) if not any(
        t == title and want.get(s) is not None and after.patterns[s] is not None and after.patterns[s].draws_like(want[s])
        and look.colors[s] in (None, after.colors[s]) for s, title in L.SLOTS)]
    if code is not None and after.keynote != code:
        left.append(u"Keynote")
    planned, rows = rows, rows_of(now, after, worded(now.keynote, here), worded(after.keynote, here))
    result = u"DONE" if not left else u"NOT SET: %s" % u", ".join(left)
    path = save(home, report(result, link[0], look.name, now.name, planned, more, read, dict((x[0], x[4]) for x in rows)))
    render(out, now.name, u"Done. One undo takes it back." if not left else u"Some of it did not go. See below.", rows,
           more + ([u"Not set: %s" % u", ".join(left)] if left else []), left)
    say(u"%s has the new look" % now.name if not left else u"Some of it was not set",
        u"Look at it in a view. One undo takes it back." if not left else u"Not set: %s." % u", ".join(left),
        u"\n".join(said + ([u"Report: %s" % path] if path else [u"The report could not be saved."])))
