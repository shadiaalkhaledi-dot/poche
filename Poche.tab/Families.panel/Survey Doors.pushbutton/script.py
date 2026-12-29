# -*- coding: utf-8 -*-
"""Families > Survey Doors.  READ ONLY: never opens a transaction, never loads or opens a family.

Reads every door family and how each placed door is put together (lib/poche_doortypes_revit.py lists the API calls),
shows it, and saves exchange\\doors\\Doors <model> <time>.json."""
__title__ = "Survey\nDoors"
__doc__ = (u"Lists every door in this model by how it is made: the family, the leaf and frame picked in it, sizes, materials, "
           u"ratings and the wall it sits in. Saves it all in one file.\n\nUse when: you want to learn a project's doors, "
           u"or choose which ones to keep in our library.\nChanges in the model: nothing (read only).")

import io
import json
import os
import time

from pyrevit import revit, script
import poche_dialogs as D
import poche_doortypes as T
import poche_doortypes_revit as R
import poche_ui as ui

doc = revit.doc
if doc is None or doc.IsFamilyDocument:
    D.notice(u"Open a project first", u"This reads the doors placed in a project, not in a family. Open the project, then "
             u"click Survey Doors there.", eyebrow=u"Doors", section="families", ok=u"Close")
    script.exit()

data = R.read(doc)
path, unsaved = None, None
try:
    folder = os.path.join(ui.exchange_dir(__file__), "doors")
    if not os.path.isdir(folder):
        os.makedirs(folder)
    path = os.path.join(folder, T.file_name(data["model"], time.strftime("%Y-%m-%d %H%M%S")))
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False))
except Exception as ex:                                # the page still shows what was read
    unsaved = u"The file couldn't be saved: %s" % ex

# ---- the page ----
out = script.get_output()
ui.setup(out, u"Poch\u00e9 \u00b7 Survey Doors", "families")
FOLD = (u' onclick="var n=document.getElementById(\'%s\');if(n){n.style.display=(n.style.display==\'none\')?'
        u'\'block\':\'none\';}" style="cursor:pointer"')


def row(fold, title, meta, right, status, inside):
    html = (u'<div class="dt-row"%s><div class="dt-chev">%s</div><div class="dt-main"><div class="dt-title" '
            u'style="text-transform:none;letter-spacing:.02em">%s</div><div class="dt-meta">%s</div></div>'
            u'<div class="dt-right">%s%s</div></div>'
            % (FOLD % fold if inside else u"", u"&#9656;" if inside else u"", ui.esc(title), ui.esc(meta),
               ui.dot(status), ui.esc(right)))
    if inside:
        html += u'<div class="dt-sheets" id="%s" style="display:none">%s</div>' % (fold, u"".join(
            u'<div class="dt-sheet"><span style="display:inline-block;width:190px;color:#8A8E95">%s</span>%s</div>'
            % (ui.esc(k), ui.esc(x)) for k, x in inside))
    return html


def label(text):
    return u'<div class="dt-label">%s</div>' % ui.esc(text)


makes, wrong = T.makeups(data["doors"]), T.problems(data)
html = [u'<div class="dt-page">', ui.header(u"Doors", u"Survey Doors",
                                           u"How the doors in this model are put together. Nothing is changed.")]
html.append(ui.stats([(len(data["doors"]), u"Doors placed", None), (len(makes), u"Ways they are made", None),
                      (len(data["families"]), u"Door families and parts", None)]))
html.append(label(u"Your file") + u'<div class="dt-card"><div class="dt-pre">%s</div></div>' % ui.esc(unsaved or path))
if data["not_read"]:
    html.append(u'<div class="dt-card dt-pre">%s</div>' % ui.esc(
        u"%d door%s couldn't be read, so the numbers here are short by that many. The reasons are at the end."
        % (data["not_read"], u"" if data["not_read"] == 1 else u"s")))
if makes:
    html.append(label(u"How they are made \u00b7 most used first \u00b7 click one to see its sizes and settings"))
    html.append(u'<div class="dt-rows">%s</div>' % u"".join(
        row(u"m%d" % i, m["name"], T.made_of(m), u"%d placed" % len(m["doors"]), "ok", T.values(m)) for i, m in enumerate(makes)))
if data["families"]:
    html.append(label(u"Door families and their parts"))
    html.append(u'<div class="dt-rows">%s</div>' % u"".join(
        row(u"f%d" % i, f["name"], u"%d type%s" % (len(f["types"]), u"" if len(f["types"]) == 1 else u"s"), T.family_words(f),
            "attention" if f["problems"] else "ok" if any(T.used(f)) else "none",
            [(t["name"], u"%d placed, %d inside doors" % (t["count"], t["inside"])) for t in f["types"]])
        for i, f in enumerate(T.families(data))))
elsewhere = [x for x in data["links"] if x["doors"]]
if elsewhere:
    html.append(label(u"Links with doors of their own") + u'<div class="dt-card dt-pre">%s</div>' % ui.esc(
        u"\n".join(u"%s: %d doors and door parts" % (x["name"], x["doors"]) for x in elsewhere)
        + u"\nOpen that model and run Survey Doors there to read them."))
if wrong:
    html.append(label(u"Not read \u00b7 %d" % len(wrong)) + u'<div class="dt-card dt-pre">%s</div>'
                % ui.esc(u"\n".join(wrong[:40])))
html.append(ui.footer([u"Family", u"FamilyInstance", u"Parameter", u"ViewSchedule"]) + u'</div>')
out.print_html(u"".join(html))

try:                                                   # a help only: the path is on the page either way
    from System.Diagnostics import Process
    if not unsaved:
        Process.Start("explorer.exe", u'/select,"%s"' % path)
except Exception:
    pass
