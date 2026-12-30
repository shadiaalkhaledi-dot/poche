# -*- coding: utf-8 -*-
"""Families > Study Schedule.  In a project it is READ ONLY: no transaction. In a family it adds the fields that a studied schedule needs
(lib/poche_fields_family.py): one transaction, after a yes.

Reads one schedule (lib/poche_fields_revit.py lists the API calls), shows where every field comes from and why a family
is or isn't in it, and saves exchange\\schedules\\Schedule <name> <time>.json."""
__title__ = "Study\nSchedule"
__doc__ = (u"Reads one schedule: which fields are shared, project or built-in parameters, with their ids, the filters and the "
           u"sorting. Then it checks every placed family and says which fields it lacks and what keeps it out. "
           u"In an open family, it adds the shared fields that the studied schedule needs, and the codes they print.\n\n"
           u"Use when: something you placed doesn't show in a schedule, or a new family has to fit one.\n"
           u"Changes in the model: nothing in a project (read only). In a family: adds the fields after your yes, in one undo step.")

import io
import json
import os
import time

from pyrevit import DB, HOST_APP, forms, revit, script
import poche_dialogs as D
import poche_fields as F
import poche_fields_revit as R
import poche_ui as ui

doc = revit.doc
if doc is None:
    D.notice(u"Open a project first", u"Open the project with the schedule, then click Study Schedule there.", eyebrow=u"Schedule",
             section="families", ok=u"Close")
    script.exit()


def add_to_family():
    """an open family: add the shared fields that a studied schedule needs. Never script.exit() after the change is kept."""
    import poche_fields_family as A

    def say(title, message, detail=None):
        D.notice(title, message, detail=detail, eyebrow=u"Schedule", section="families", ok=u"Close")
    folder = os.path.join(ui.exchange_dir(__file__), "schedules")
    have = A.studies(folder)
    if not have:
        return say(u"Study the schedule first", u"In a project, open the schedule and click Study Schedule. Then come back to this family.")
    which = 0
    if len(have) > 1:
        which = D.pick([(i, None, d["schedule"], u"%s \u00b7 %s" % (d["model"], d["read"])) for i, (_, d) in enumerate(have)],
                       u"For which schedule?", button=u"Next", noun=u"schedules", eyebrow=u"Schedule", section="families")
        if which is None:
            return None
    study, category = have[which][1], A.category_of(doc)
    if category != study["category"]:
        return say(u"This family doesn't fit that schedule", u"%s lists %s. This family is in %s." % (study["schedule"], study["category"], category))
    missing, has, taken = A.compare(doc, study)
    clash = u"Not added, because another parameter has the same name: %s." % u", ".join(taken) if taken else u""
    picking = [f for f in has if A.picks_a_part(f)]
    if not missing and not picking:
        return say(u"Nothing to add", clash or u"This family has every field that %s needs from it." % study["schedule"])
    notes, memory = os.path.join(folder, "last choices.json"), {}
    try:
        with io.open(notes, encoding="utf-8") as f:
            memory = json.load(f)
    except Exception:                                  # no choices yet, or a damaged file
        pass
    before = memory.get("skipped") or []
    rows = [(f["name"], None, f["name"], f["kind"]) for f in missing] + [(f["name"], None, f["name"], u"here already, change its code") for f in picking]
    ticked = D.pick(rows, u"Which fields?", message=u"%s needs these from the family. Untick what this one shouldn't have." % study["schedule"],
                    multiselect=True, button=u"Next", noun=u"fields", preselect=[r[0] for r in rows if r[0] not in before],
                    eyebrow=u"Schedule", section="families")
    if not ticked:
        return None
    memory["skipped"] = [r[0] for r in rows if r[0] not in ticked]
    fields, codes = [f for f in missing if f["name"] in ticked], []
    picking = [f for f in fields + picking if A.picks_a_part(f) and f["name"] in ticked]
    if picking:
        old = memory.get("codes") or {}
        typed = D.fill_in([(f["name"], f["name"], u"Leave it blank for an empty column", old.get(f["name"], A.shown(doc, f)) or u"") for f in picking],
                          u"What should the schedule print?", message=u"Type the short code for each one, as your office writes it.", column=u"Code",
                          first=u"Field", eyebrow=u"Schedule", section="families")
        if typed is None:
            return None
        bad = [t for t in typed.values() if [c for c in t if c in A.BAD]]
        if bad:
            return say(u"That code can't be a family's name", u"Leave out these signs: %s" % A.BAD, u"\n".join(bad))
        codes = [(f, typed[f["name"]]) for f in picking]
        memory["codes"] = dict(old, **typed)
    try:
        with io.open(notes, "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps(memory, indent=1, sort_keys=True, ensure_ascii=False))
    except Exception:                                  # only a memory: next time it asks again
        pass
    dash = u""
    try:
        blank = [f for f, code in codes if not code]
        if blank and not A.takes_empty(doc, fields, blank[0]):
            codes = [(f, code or A.DASH) for f, code in codes]
            dash = u"Revit doesn't leave such a field empty, so a dash is used."
        absent = sorted(set(code for _, code in codes if code and A.code_type(doc, code) is None))
        if absent:
            home = os.path.join(ui.exchange_dir(__file__), "families")
            made = [A.make_code(HOST_APP.app, find_template(home, A.TEMPLATE), category, code, os.path.join(home, "codes")) for code in absent]
            show_file(made[0])
            return say(u"Load %s, then click again" % u" and ".join(absent), u"Poch\u00e9 made %s: empty, with only the code as its name. Use Insert > "
                       u"Load Family to load %s into this family. Then click Study Schedule again. Your choices are kept, and nothing is added yet. %s"
                       % (F.plural(len(made), u"small family", u"small families"), u"it" if len(made) == 1 else u"them", dash), u"\n".join(made))
    except Exception as ex:
        return say(u"It didn't work", u"Nothing was added. If this family looks changed, close it without saving. Send this to Claude.", u"%s" % ex)
    ask = u"For %s. The family isn't saved, and one Ctrl+Z takes it back. %s" % (study["schedule"], dash)
    if A.is_shared(doc):
        ask += u" This family is Shared, so it is probably a part of another one. With these fields it can get a row of its own."
    code_of = dict((f["name"], code) for f, code in codes)
    lines = [u"%s \u00b7 %s%s" % (f["name"], u"new, " if f in fields else u"", (code_of[f["name"]] or u"empty") if f["name"] in code_of else f["kind"])
             for f in fields + [f for f, _ in codes if f not in fields]] + ([clash] if clash else [])
    title = u"Add %s to %s?" % (F.plural(len(fields), u"field"), doc.Title) if fields else u"Change the codes in %s?" % doc.Title
    if not D.confirm(title, ask, yes=u"Add" if fields else u"Change", detail=u"\n".join(lines), eyebrow=u"Schedule", section="families"):
        return None
    done = A.add(doc, fields, codes)
    done.update(family=doc.Title, schedule=study["schedule"], had=[f["name"] for f in has], same_name=taken, asked=lines)
    path = os.path.join(folder, u"Fields added %s %s.txt" % (doc.Title.replace(u".rfa", u""), time.strftime("%Y-%m-%d %H%M%S")))
    try:
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps(done, indent=1, sort_keys=True, ensure_ascii=False))
    except Exception as ex:
        path = u"The report couldn't be saved: %s" % ex
    detail = [u"%s%s" % (a["name"], u" \u00b7 %s" % a["shows"] if a["shows"] else u"") for a in done["added"]]
    detail += [x for x in (clash, done["file"], path) if x]
    if done["broke"]:
        said = (u"Everything was undone, so the family is as it was." if done["undone"] else
                u"Press Ctrl+Z once." if done["kept"] else u"Close this family without saving.")
        return say(u"It didn't work", u"%s %s" % (said, u"Send the report to Claude."),
                   u"\n".join([u"%s%s" % (done["at"] + u": " if done["at"] else u"", done["broke"])] + detail))
    say(u"The fields are in", u"Save the family, load it into the project and look at the schedule.", u"\n".join(detail))


def find_template(home, name):
    """the family template that Build Family remembers, or the one a person picks now."""
    path, known = os.path.join(home, "templates.json"), {}
    try:
        with io.open(path, encoding="utf-8") as f:
            known = json.load(f)
    except Exception:                                  # none picked yet, or a damaged file
        pass
    if not os.path.isfile(known.get(name) or u""):
        D.notice(u"Pick the template once", u"Pick %s in the next window, the same one you use for File > New > Family. Poch\u00e9 remembers it." % name,
                 eyebrow=u"Schedule", section="families", ok=u"Pick it")
        known[name] = forms.pick_file(files_filter=u"Family template (*.rft)|*.rft", init_dir=HOST_APP.app.FamilyTemplatePath)
        if not known[name]:
            raise IOError(u"No template was picked.")
        if not os.path.isdir(home):
            os.makedirs(home)
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps(known, indent=1, sort_keys=True, ensure_ascii=False))
    return known[name]


def show_file(path):
    try:                                               # a help only: the path is on the page either way
        from System.Diagnostics import Process
        Process.Start("explorer.exe", u'/select,"%s"' % path)
    except Exception:
        pass


def study_project():
    schedule = doc.ActiveView
    if not isinstance(schedule, DB.ViewSchedule) or schedule.IsTemplate:
        have = R.schedules(doc)
        if not have:
            D.notice(u"No schedule here", u"This project has no schedule to read.", eyebrow=u"Schedule", section="families", ok=u"Close")
            script.exit()
        uid = D.pick([(u, None, n, c) for u, n, c in have], u"Which schedule?", message=u"Nothing in the project is changed.",
                     button=u"Study it", noun=u"schedules", eyebrow=u"Schedule", section="families")
        if not uid:
            script.exit()
        schedule = doc.GetElement(uid)

    data = R.read(doc, schedule)
    path, unsaved = None, None
    try:
        folder = os.path.join(ui.exchange_dir(__file__), "schedules")
        if not os.path.isdir(folder):
            os.makedirs(folder)
        path = os.path.join(folder, F.file_name(data["schedule"], time.strftime("%Y-%m-%d %H%M%S")))
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False))
    except Exception as ex:                                # the page still shows what was read
        unsaved = u"The file couldn't be saved: %s" % ex

    # ---- the page ----
    out = script.get_output()
    ui.setup(out, u"Poch\u00e9 \u00b7 Study Schedule", "families")
    FOLD = (u' onclick="var n=document.getElementById(\'%s\');if(n){n.style.display=(n.style.display==\'none\')?'
            u'\'block\':\'none\';}" style="cursor:pointer"')


    def row(fold, title, meta, right, status, inside, is_open=False):
        lines = u"".join(u'<div class="dt-meta">%s</div>' % ui.esc(m) for m in meta)
        html = (u'<div class="dt-row"%s><div class="dt-chev">%s</div><div class="dt-main"><div class="dt-title" '
                u'style="text-transform:none;letter-spacing:.02em">%s</div>%s</div><div class="dt-right">%s%s</div></div>'
                % (FOLD % fold if inside else u"", u"&#9656;" if inside else u"", ui.esc(title), lines, ui.dot(status), ui.esc(right)))
        if inside:
            html += u'<div class="dt-sheets" id="%s" style="display:%s">%s</div>' % (fold, u"block" if is_open else u"none", u"".join(
                u'<div class="dt-sheet"><span style="display:inline-block;width:190px;color:#8A8E95">%s</span>%s</div>'
                % (ui.esc(k), ui.esc(x)) for k, x in inside))
        return html


    def label(text):
        return u'<div class="dt-label">%s</div>' % ui.esc(text)


    def card(text):
        return u'<div class="dt-card dt-pre">%s</div>' % ui.esc(text)


    fields, families, category = data["fields"], data["families"], data["category"]
    html = [u'<div class="dt-page">', ui.header(u"Schedule", data["schedule"],
                                               u"What this schedule asks for, and what each family gives it. Nothing is changed.")]
    html.append(ui.stats([(len(fields), u"Fields", None), (len([f for f in fields if f["source"] == "shared"]), u"Shared", None),
                          (u"%d of %d" % (sum(g["shown"] for g in families), sum(g["placed"] for g in families)),
                           u"Placed ones listed", None)]))
    html.append(label(u"Your file") + card(unsaved or path))
    if data["not_read"]:
        html.append(card(u"%s couldn't be read, so the numbers here are short by that many. The reasons are at the end."
                         % F.plural(data["not_read"], u"placed element")))
    if data["disagree"]:
        html.append(card(u"Revit lists %s that this page says a filter keeps out. Trust Revit there."
                         % F.plural(data["disagree"], u"element")))
    if families:
        html.append(label(u"%s in this project \u00b7 click one to see every field" % category))
        rows = []
        for i, g in enumerate(families):
            lacks = [f["name"] for f, _ in F.missing(data, g)]
            meta = F.why(data, g) + ([u"Doesn't have: %s." % u", ".join(lacks)] if lacks else [])
            status = "none" if g["inside"] else "ok" if g["shown"] == g["placed"] else "attention"
            rows.append(row(u"g%d" % i, F.family_name(g), meta, u"%d of %d listed" % (g["shown"], g["placed"]), status,
                            [(f["name"], F.field_words(f, g["fields"][f["key"]])) for f in fields if f["key"] in g["fields"]]))
        html.append(u'<div class="dt-rows">%s</div>' % u"".join(rows))
    elif not data["settings"]["key_schedule"]:
        html.append(card(u"None of the schedule's category is placed in this project, so there is nothing to compare."))
    if data["filters"]:
        html.append(label(u"Filters \u00b7 all of them must be true") + card(u"\n".join(F.filter_words(f) for f in data["filters"])))
    html.append(label(u"Fields \u00b7 click one to see its id and kind"))
    rows = []
    for f in fields:
        used = [w for w, on in ((u"hidden", f["hidden"]), (u"used by a filter", f["filtered"]), (u"used to sort", f["sorted"])) if on]
        inside = [(k, v) for k, v in ((u"Column heading", f["heading"]), (u"Kind", f["kind"]), (u"Shared id (GUID)", f["guid"]),
                                      (u"Revit's own name", f["built_in"]), (u"Listed under", f["group"]),
                                      (u"The project adds it to", f["bound_to"] and u"each %s" % f["bound_to"]), (u"Read from", f["of"]),
                                      (u"Made of", u", ".join(p["name"] for p in f["parts"]))) if v]
        rows.append(row(u"f%d" % f["order"], f["name"], [F.source_words(f, category)], u", ".join(used),
                        "attention" if f["source"] == "shared" and category not in f["bound"] else "none", inside))
    html.append(u'<div class="dt-rows">%s</div>' % u"".join(rows))
    said = [u"Phase: %s" % (data["phase"] or u"none"), u"Phase filter: %s" % (data["phase_filter"] or u"none")]
    said += [u"Sort by %s, %s%s" % (s["field"], s["order"].lower(), u", with a header" if s["header"] else u"") for s in data["sorting"]]
    said.append(u"One row for every placed one" if data["settings"]["every_instance"] else u"Rows with the same values are put together")
    if data["settings"]["linked_files"]:
        said.append(u"Also lists linked models, which this page doesn't read")
    if data["settings"]["by_sheet"]:
        said.append(u"Filters by sheet: on a sheet it lists only what that sheet shows")
    html.append(label(u"Phase and sorting") + card(u"\n".join(said)))
    if data["problems"]:
        html.append(label(u"Not read \u00b7 %d" % len(data["problems"])) + card(u"\n".join(data["problems"][:40])))
    html.append(ui.footer([u"ScheduleDefinition", u"SharedParameterElement", u"ParameterBindings", u"Parameter"]) + u'</div>')
    out.print_html(u"".join(html))

    if not unsaved:
        show_file(path)


if doc.IsFamilyDocument:
    add_to_family()
else:
    study_project()
