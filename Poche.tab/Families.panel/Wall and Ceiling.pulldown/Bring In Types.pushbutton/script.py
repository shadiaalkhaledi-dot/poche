# -*- coding: utf-8 -*-
"""Families > Wall and Ceiling > Bring In Types.

Brings wall and ceiling types into this project, from another open project (lib/poche_types_bring.py) or from a list
file (lib/poche_types_library.py reads it, lib/poche_types_make.py makes the types). The words are in lib/poche_types.py.
From a project it asks for the phase first, and offers only what is built in it. Doors are families, and a script never loads
one: lib/poche_types_doors.py saves them in a folder, to load by hand."""
__title__ = "Bring In\nTypes"
__doc__ = (u"Brings wall, ceiling and door types into this project: from another project that is open, only the ones built in "
           u"the phase you pick, or walls and ceilings from your own list file. Door families are saved in a folder, and you "
           u"load them yourself.\n\nUse when: a project needs types that you already have.\nChanges in the model: adds the "
           u"wall and ceiling types you pick. From another project their materials come along; from a list only this "
           u"project's own materials are used. A type that is already here is never changed. One undo step, after a preview.")

import io
import json
import os
import time

from pyrevit import DB, revit, script
from poche_names import name_of
import poche_dialogs as D
import poche_types as T
import poche_types_bring as B
import poche_types_doors as DR
import poche_types_library as L
import poche_types_make as K
import poche_types_revit as R
import poche_ui as ui

doc = revit.doc
KW = {"eyebrow": u"Wall and Ceiling", "section": "families"}
folder = os.path.join(ui.exchange_dir(__file__), "types")
downloads = os.path.join(os.path.expanduser("~"), "Downloads")
NOTHING = u"(leave it without a material)"
ANY, DOORS = u"any phase", u"Doors"
phase = None                                           # (id, name), when one is picked
doors, door_folder, saved, unsaved = [], None, [], []


def stop(title, message, detail=None):
    D.notice(title, message, detail=detail, ok=u"Close", **KW)
    script.exit()


def some(n, word):
    if n != 1:
        word = word[:-1] + u"ies" if word.endswith(u"y") else word + u"s"
    return u"%d %s" % (n, word)


# ---- 1. this project, and the one that has the types ----
if doc is None or doc.IsFamilyDocument:
    stop(u"Open a project first", u"Wall and ceiling types live in a project, not in a family.")
if doc.IsReadOnly:
    stop(u"This model is read only", u"Open a model you can change, then click Bring In Types again.")
places = [(d, name, u"link" if link else u"open project") for d, name, link in B.sources(doc)]
wanted = L.newest([folder, downloads])
if wanted:
    places.insert(0, (None, u"%s" % (wanted.get("name") or u"Your list"), u"list, version %s" % wanted.get("version")))
if not places:
    stop(u"Nothing to bring from", u"Open the project that has the types, in this same Revit. Or save your list file in "
         u"Downloads. Then click Bring In Types again.")
i = 0
if len(places) > 1:
    i = D.pick([(i, None, name, what) for i, (_, name, what) in enumerate(places)], u"Where are the types?",
               button=u"Next", noun=u"places", **KW)
    if i is None:
        script.exit()
source, source_name = places[i][0], places[i][1]

# ---- 2. what is new, the same, or different here ----
ours, _ = B.read(doc)
if source is None:
    wrong = L.faults(wanted)
    if wrong:
        stop(u"The list has mistakes", u"Nothing was changed. Send this back to whoever made the list.", u"\n".join(wrong[:20]))
    new, notes = [], []
    for t in [L.as_type(x) for x in wanted["types"]]:
        mine = L.already(t, ours)
        if mine is None:
            new.append(t)
        else:
            notes.append(u"%s: already here%s." % (t["name"], u"" if mine["name"] == t["name"] else u", as %s" % mine["name"]))
    notes += [u"%s: %s" % (x["name"], x["why"]) for x in wanted.get("held") or []]
else:
    theirs, left = B.read(source)
    B.used(source, theirs + left)
    all_doors, missed = DR.read(source)
    here = DR.names(doc)

    # ---- which phase: only what is built in it counts as new ----
    lines = []
    for p in reversed(list(source.Phases)):
        key = p.Id.ToString()
        n = [(len(B.of_phase([t for t in theirs + left if t["group"] == g], key)), w)
             for g, w in ((u"Walls", u"wall type"), (u"Ceilings", u"ceiling type"))]
        n.append((len([d for d in all_doors.values() if key in d["doors"]]), u"door family"))
        if [x for x, _ in n if x] or B.of_phase(theirs, key):
            lines.append(((key, name_of(p)), None, name_of(p), u" \u00b7 ".join(some(x, w) for x, w in n)))
    if lines:
        phase = D.pick(lines + [(ANY, None, u"Any phase", u"also what is not placed")], u"New in which phase?",
                       message=u"Only what is built in that phase of %s is offered." % source_name, button=u"Next",
                       noun=u"phases", **KW)
        if phase is None:
            script.exit()
        if phase == ANY:
            phase = None
    if phase:
        theirs, left = B.of_phase(theirs, phase[0]), B.of_phase(left, phase[0])
        source_name = u"%s, %s" % (source_name, phase[1])
    doors, not_doors = DR.offered(all_doors, phase and phase[0], here)
    rows = T.compare(theirs, ours)
    new = [dict(t, set=t["group"]) for t, state, _ in rows if state == u"new"]
    notes = [u"%s: already here, with different %s. This project's own stays." % (t["name"], u", ".join(diff))
             for t, state, diff in rows if state == u"different"] + [u"%s: %s. Bring it by hand." % (x["name"], x["why"]) for x in left]
    notes += [u"%s: %s." % x for x in not_doors]
    if missed:
        notes.insert(0, u"%s could not be read, so a door family may be missing here." % some(missed, u"placed door"))
if not new and not doors:
    stop(u"Nothing new to bring", u"This project already has every type that %s can give." % source_name,
         u"\n".join(notes[:20]) or None)

groups = []
for g in T.GROUPS if source else [t["set"] for t in new]:
    if g not in [x for x, _ in groups] and [t for t in new if t["set"] == g]:
        groups.append((g, len([t for t in new if t["set"] == g])))
if doors:
    groups.append((DOORS, len(doors)))
chosen_groups = [groups[0][0]]
if len(groups) > 1:
    chosen_groups = D.pick([(g, None, g, u"%d new here" % n) for g, n in groups], u"What do you want to bring?",
                           message=u"From %s." % source_name, button=u"Next", noun=u"groups", multiselect=source is not None,
                           preselect=[u"Walls", u"Ceilings", DOORS], **KW)
    if chosen_groups is None:
        script.exit()
    if source is None:
        chosen_groups = [chosen_groups]


def beside(t):
    parts = (T.meta(t), T.used_words(t) if source else u"", u"to check" if t.get("check") else u"",
             u"no ULC number" if T.no_listing(t) else u"")
    return u" \u00b7 ".join(x for x in parts if x)


picked = []
for group in chosen_groups:                            # one window for each, so nothing is hidden in a long list
    if group == DOORS:
        continue
    offer = [t for t in new if t["set"] == group]
    if source:
        offer = T.ordered(offer, group)
    keys = D.pick([(t["id"], None, t["name"], beside(t)) for t in offer],
                  u"Which %s?" % group.lower(), message=u"These are new here."
                  + (u" The ones %s uses come first." % source_name if source and not phase else u""),
                  multiselect=True, preselect=[t["id"] for t in offer] if phase else None, button=u"Next", noun=u"types",
                  width=820, **KW)
    if not keys:
        script.exit()
    picked += [t for t in offer if t["id"] in keys]
if DOORS in chosen_groups:
    keys = D.pick([(d["id"], None, d["name"], DR.words(d)) for d in doors], u"Which doors?",
                  message=u"These families are new here. They are saved in a folder, and you load them.", multiselect=True,
                  preselect=[d["id"] for d in doors] if phase else None, button=u"Next", noun=u"families", width=820, **KW)
    if not keys:
        script.exit()
    doors = [d for d in doors if d["id"] in keys]
else:
    doors = []

# ---- 3. materials, then the preview ----
have = set(name_of(m) for m in DB.FilteredElementCollector(doc).OfClass(DB.Material))
fresh, without = [], []
if source is None:
    chosen = {}
    for name, (mine, close) in sorted(L.materials(picked, wanted, have).items()):
        if mine is None:
            rest = sorted((m for m in have if m not in close), key=T.natural)
            mine = D.pick([(m, None, m, None) for m in close] + [(NOTHING, None, NOTHING, None)] + [(m, None, m, None) for m in rest],
                          u"What stands in for %s?" % name, message=u"This project has no material with that name.",
                          button=u"Use this one", noun=u"materials", width=720, **KW)
            if mine is None:
                script.exit()
            if mine == NOTHING:
                without.append(name)
                mine = None
        chosen[name] = mine
    picked = [L.with_materials(t, chosen) for t in picked]
else:
    fresh = [m for m in T.materials_of(picked) if m not in have]
start = K.base(doc, picked[0]["group"]) if source is None else None        # one heading is picked, so one group
checks = [u"%s: %s" % (t["name"], t["check"]) for t in picked if t.get("check")]


def upto(rows):
    return rows[:12] + ([u"and %d more" % (len(rows) - 12)] if len(rows) > 12 else [])


detail = upto([u"%s   %s" % (t["name"], u" + ".join(T.layer_words(x) for x in t["layers"])) if source is None else t["name"]
               for t in picked])
for title, rows in ((u"Door families to save:", [d["name"] for d in doors]), (u"New materials:", fresh), (u"Left without a material:", without), (u"To check:", checks)):
    if rows:
        detail += [u"", title] + upto(rows)
if start is not None:
    detail += [u"", u"Cost and other numbers that the list doesn't give start as they are in %s." % name_of(start)]
words = (u"%s come%s along." % (some(len(fresh), u"new material"), u"s" if len(fresh) == 1 else u"") if source
         else u"Only this project's own materials are used.")
ask = u"Bring %s into this project?" % some(len(picked), u"type")
words += u" Nothing that is already here changes. One undo takes it all back."
if doors:
    more = u"The door families are saved in a folder for you to load. That changes neither project."
    words = u"%s %s" % (words, more) if picked else more
    ask = (u"Bring in %s, and save %s?" % (some(len(picked), u"type"), some(len(doors), u"door family")) if picked
           else u"Save %s?" % some(len(doors), u"door family"))
if not D.confirm(ask, words, yes=u"Bring them in" if picked else u"Save them", detail=u"\n".join(detail), width=560 if source else 820, **KW):
    script.exit()

# ---- 4. make or copy, then read it back ----
error = None
if picked:
    error = B.bring(source, doc, picked) if source else K.make(doc, picked)
if error:
    stop(u"Nothing was changed", u"The types were not brought in. Everything was undone.", error)
# from here on never script.exit(): pyRevit would answer Cancelled, and Revit would take the types out again
if doors:
    door_folder = os.path.join(ui.exchange_dir(__file__), "families", "from projects",
                               T.file_name(source_name, time.strftime("%Y-%m-%d %H%M%S"))[len(u"Types "):-len(u".json")])
    try:
        saved, unsaved = DR.save(source, doors, door_folder)
    except Exception as ex:
        unsaved = [(u"The door families", u"%s" % ex)]


def look():
    """read the types again, save the report and show the page"""
    global notes
    after = T.checked(picked, B.read(doc)[0])
    notes = [u"%s: rated by its name, but no ULC number on the type. Add it by hand." % t["name"]
             for t in picked if T.no_listing(t)] + checks + notes
    if without:
        notes.insert(0, u"No material on the layers that asked for: %s" % u", ".join(without))
    extra = sorted((set(name_of(m) for m in DB.FilteredElementCollector(doc).OfClass(DB.Material)) - have) - set(fresh))
    if extra:
        notes.insert(0, u"New materials that were not expected: %s" % u", ".join(extra))
    wrong = [r for r in after if r[1]] + unsaved

    path = os.path.join(folder, T.file_name(u"brought into " + R.model_name(doc), time.strftime("%Y-%m-%d %H%M%S")))
    try:
        if not os.path.isdir(folder):
            os.makedirs(folder)
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps({"format": u"poche-types-brought", "version": 1, "from": source_name,
                                      "types": [{"name": n, "wrong": w} for n, w in after], "new_materials": fresh,
                                      "phase": phase[1] if phase else None, "doors_saved": saved,
                                      "doors_not_saved": [{"name": n, "why": w} for n, w in unsaved],
                                      "notes": notes}, indent=1, sort_keys=True, ensure_ascii=False))
    except (IOError, OSError) as ex:
        notes.append(u"The report could not be saved: %s" % ex)
        path = None

    out = script.get_output()
    accent = ui.setup(out, u"Poch\u00e9 \u00b7 Bring In Types", "families")
    by_name = dict((t["name"], t) for t in picked)
    lines = u"".join(
        u'<div class="dt-row"><div class="dt-main"><div class="dt-title" style="text-transform:none;letter-spacing:.02em">%s'
        u'</div><div class="dt-meta">%s</div></div><div class="dt-right">%s%s</div></div>'
        % (ui.esc(n), ui.esc(u"; ".join(w) or T.meta(by_name[n])), ui.dot("attention" if w else "ok"),
           u"look at this one" if w else u"same as the other project" if source else u"as in the list") for n, w in after)
    lines += u"".join(
        u'<div class="dt-row"><div class="dt-main"><div class="dt-title" style="text-transform:none;letter-spacing:.02em">%s'
        u'</div><div class="dt-meta">%s</div></div><div class="dt-right">%s%s</div></div>'
        % (ui.esc(n), ui.esc(w), ui.dot(s), said) for n, w, s, said in
        [(n, u"door family", "ok", u"saved, now load it") for n in saved] + [(n, w, "attention", u"look at this one") for n, w in unsaved])
    load = (u"In this project: Insert > Load Family, open this folder, select every file, then Open.\nIf Revit asks about "
            u"a part that is already here, keep this project's version. If it says that a file you are loading already exists, it "
            u"came along with another door, so either answer is fine.\n%s" % door_folder) if saved else u""
    more = u"".join(u'<div class="dt-label">%s</div><div class="dt-card dt-pre">%s</div>' % (t, ui.esc(x)) for t, x in (
        (u"Load the doors yourself", load), (u"New materials", u"\n".join(fresh)), (u"Notes", u"\n".join(notes)), (u"Report", path)) if x)
    out.print_html(u'<div class="dt-page">%s%s<div class="dt-rows">%s</div>%s%s</div>' % (
        ui.header(u"Wall and Ceiling", u"Bring In Types", u"From %s.%s" % (
            source_name, u" One undo takes the types back." if picked else u"")),
        ui.stats([(len(after), u"Brought in", None)] + ([(len(saved), u"Doors to load", None)] if doors else [])
                 + [(len(fresh), u"New materials", None),
                  (len(wrong), u"To look at", "attention" if wrong else None)]),
        lines, more, ui.footer([u"ElementTransformUtils.CopyElements" if source else u"ElementType.Duplicate", u"CompoundStructure"])))


try:
    look()
except Exception as ex:                                # the types are in by now, so say it whatever happens here
    said = [u"%s" % ex, u""] + upto([t["name"] for t in picked]) + ([u"", u"Doors saved in %s" % door_folder] if saved else [])
    D.notice(u"The types are in, but not checked" if picked else u"The doors are saved", u"%s came in. Then the check stopped, "
             u"so look at them yourself. One undo takes them back." % some(len(picked), u"type").capitalize() if picked
             else u"The page about them could not be made.", detail=u"\n".join(said), ok=u"Close", **KW)
