# -*- coding: utf-8 -*-
"""Families > Wall and Ceiling > Bring In Types.

Brings wall and ceiling types into this project, from another open project (lib/poche_types_bring.py) or from a list
file (lib/poche_types_library.py reads it, lib/poche_types_make.py makes the types). The words are in lib/poche_types.py."""
__title__ = "Bring In\nTypes"
__doc__ = (u"Brings wall and ceiling types into this project: from another project that is open, or from your own list "
           u"file.\n\nUse when: a project needs types that you already have.\nChanges in the model: adds the types you "
           u"pick. From another project their materials come along; from a list only this project's own materials are "
           u"used. A type that is already here is never changed. One undo step, after a preview.")

import io
import json
import os
import time

from pyrevit import DB, revit, script
from poche_names import name_of
import poche_dialogs as D
import poche_types as T
import poche_types_bring as B
import poche_types_library as L
import poche_types_make as K
import poche_types_revit as R
import poche_ui as ui

doc = revit.doc
KW = {"eyebrow": u"Wall and Ceiling", "section": "families"}
folder = os.path.join(ui.exchange_dir(__file__), "types")
downloads = os.path.join(os.path.expanduser("~"), "Downloads")
NOTHING = u"(leave it without a material)"


def stop(title, message, detail=None):
    D.notice(title, message, detail=detail, ok=u"Close", **KW)
    script.exit()


def some(n, word):
    return u"%d %s%s" % (n, word, u"" if n == 1 else u"s")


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
    B.used(source, theirs)
    rows = T.compare(theirs, ours)
    new = [dict(t, set=t["group"]) for t, state, _ in rows if state == u"new"]
    notes = [u"%s: already here, with different %s. This project's own stays." % (t["name"], u", ".join(diff))
             for t, state, diff in rows if state == u"different"] + [u"%s: %s. Bring it by hand." % x for x in left]
if not new:
    stop(u"Nothing new to bring", u"This project already has every type that %s can give." % source_name,
         u"\n".join(notes[:20]) or None)

groups = []
for g in T.GROUPS if source else [t["set"] for t in new]:
    if g not in [x for x, _ in groups] and [t for t in new if t["set"] == g]:
        groups.append((g, len([t for t in new if t["set"] == g])))
group = groups[0][0]
if len(groups) > 1:
    group = D.pick([(g, None, g, u"%d new here" % n) for g, n in groups], u"What do you want to bring?",
                   message=u"From %s." % source_name, button=u"Next", noun=u"groups", **KW)
    if group is None:
        script.exit()
offer = [t for t in new if t["set"] == group]
if source:
    offer = T.ordered(offer, group)


def beside(t):
    parts = (T.meta(t), T.used_words(t) if source else u"", u"to check" if t.get("check") else u"",
             u"no ULC number" if T.no_listing(t) else u"")
    return u" \u00b7 ".join(x for x in parts if x)


keys = D.pick([(t["id"], None, t["name"], beside(t)) for t in offer],
              u"Which %s?" % group.lower(), message=u"These are new here."
              + (u" The ones %s uses come first." % source_name if source else u""),
              multiselect=True, button=u"Next", noun=u"types", width=820, **KW)
if not keys:
    script.exit()
picked = [t for t in offer if t["id"] in keys]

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
for title, rows in ((u"New materials:", fresh), (u"Left without a material:", without), (u"To check:", checks)):
    if rows:
        detail += [u"", title] + upto(rows)
if start is not None:
    detail += [u"", u"Cost and other numbers that the list doesn't give start as they are in %s." % name_of(start)]
words = (u"%s come%s along." % (some(len(fresh), u"new material"), u"s" if len(fresh) == 1 else u"") if source
         else u"Only this project's own materials are used.")
if not D.confirm(u"Bring %s into this project?" % some(len(picked), u"type"),
                 u"%s Nothing that is already here changes. One undo takes it all back." % words,
                 yes=u"Bring them in", detail=u"\n".join(detail), width=560 if source else 820, **KW):
    script.exit()

# ---- 4. make or copy, then read it back ----
error = B.bring(source, doc, picked) if source else K.make(doc, picked)
if error:
    stop(u"Nothing was changed", u"The types were not brought in. Everything was undone.", error)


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
    wrong = [r for r in after if r[1]]

    path = os.path.join(folder, T.file_name(u"brought into " + R.model_name(doc), time.strftime("%Y-%m-%d %H%M%S")))
    try:
        if not os.path.isdir(folder):
            os.makedirs(folder)
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps({"format": u"poche-types-brought", "version": 1, "from": source_name,
                                      "types": [{"name": n, "wrong": w} for n, w in after], "new_materials": fresh,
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
    more = u"".join(u'<div class="dt-label">%s</div><div class="dt-card dt-pre">%s</div>' % (t, ui.esc(x)) for t, x in (
        (u"New materials", u"\n".join(fresh)), (u"Notes", u"\n".join(notes)), (u"Report", path)) if x)
    out.print_html(u'<div class="dt-page">%s%s<div class="dt-rows">%s</div>%s%s</div>' % (
        ui.header(u"Wall and Ceiling", u"Bring In Types", u"From %s. One undo takes it all back." % source_name),
        ui.stats([(len(after), u"Brought in", None), (len(fresh), u"New materials", None),
                  (len(wrong), u"To look at", "attention" if wrong else None)]),
        lines, more, ui.footer([u"ElementTransformUtils.CopyElements" if source else u"ElementType.Duplicate", u"CompoundStructure"])))


try:
    look()
except Exception as ex:                                # the types are in by now, so say it whatever happens here
    stop(u"The types are in, but not checked", u"%s came in. Then the check stopped, so look at them yourself. One undo "
         u"takes them back." % some(len(picked), u"type").capitalize(), u"%s\n\n%s" % (
             ex, u"\n".join(upto([t["name"] for t in picked]))))
