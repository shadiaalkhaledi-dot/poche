# -*- coding: utf-8 -*-
"""Families > Wall and Ceiling > Survey Types.  READ ONLY: never opens a transaction.

Reads every wall, ceiling, floor and roof type with its layers, materials, parameters and how often it is placed
(lib/poche_types_revit.py lists the API calls), shows them, and saves exchange\\types\\Types <model> <time>.json."""
__title__ = "Survey\nTypes"
__doc__ = (u"Lists every wall, ceiling, floor and roof type in this model: layers, materials, rating, marks, and how often "
           u"each one is used. Saves it all in one file.\n\nUse when: you want to learn a project's types, or bring them "
           u"to another project later.\nChanges in the model: nothing (read only).")

import io
import json
import os
import time

from pyrevit import revit, script
import poche_dialogs as D
import poche_types as T
import poche_types_revit as R
import poche_ui as ui

doc = revit.doc
KW = {"eyebrow": u"Wall and Ceiling", "section": "families", "ok": u"Close"}
if doc is None or doc.IsFamilyDocument:
    D.notice(u"Open a project first", u"Wall and ceiling types live in a project, not in a family. Open the project, then "
             u"click Survey Types there.", **KW)
    script.exit()

data = R.read(doc)
folder = os.path.join(ui.exchange_dir(__file__), "types")
if not os.path.isdir(folder):
    os.makedirs(folder)
path = os.path.join(folder, T.file_name(data["model"], time.strftime("%Y-%m-%d %H%M%S")))
with io.open(path, "w", encoding="utf-8") as f:
    f.write(u"" + json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False))   # its ASCII form breaks on accents in IronPython

# ---- the page ----
out = script.get_output()
accent = ui.setup(out, u"Poch\u00e9 \u00b7 Survey Types", "families")
FOLD = (u' onclick="var n=document.getElementById(\'%s\');if(n){n.style.display=(n.style.display==\'none\')?'
        u'\'block\':\'none\';}" style="cursor:pointer"')


def row(i, t):
    inside = T.inside(t)
    fold = u"t%d" % i
    html = (u'<div class="dt-row"%s><div class="dt-chev">%s</div><div class="dt-main"><div class="dt-title" '
            u'style="text-transform:none;letter-spacing:.02em">%s</div><div class="dt-meta">%s</div></div>'
            u'<div class="dt-right">%s%s</div></div>'
            % (FOLD % fold if inside else u"", u"&#9656;" if inside else u"", ui.esc(t["name"]), ui.esc(T.meta(t)),
               ui.dot("attention" if t["problems"] else "ok" if T.count(t) else "none"), ui.esc(T.used_words(t))))
    if inside:
        html += u'<div class="dt-sheets" id="%s" style="display:none">%s</div>' % (
            fold, u"".join(
                u'<div class="dt-sheet"><span style="display:inline-block;width:190px;color:#8A8E95">%s</span>%s</div>'
                % (ui.esc(k), ui.esc(x)) for k, x in inside))
    return html


def label(text):
    return u'<div class="dt-label">%s</div>' % ui.esc(text)


sums, wrong = T.totals(data), T.problems(data) + data["problems"]
html = [u'<div class="dt-page">', ui.header(u"Wall and Ceiling", u"Survey Types",
                                           u"Every type in this model, the used ones first. Nothing is changed.")]
html.append(ui.stats([(n, g, None) for g, n, _ in sums]))
html.append(label(u"Your file") + u'<div class="dt-card"><div class="dt-pre">%s</div></div>' % ui.esc(path))
i = 0
for g, n, used in sums:
    html.append(label(u"%s \u00b7 %d of %d used \u00b7 click one to see its layers and settings" % (g, used, n)))
    mine = T.ordered(data["types"], g)
    rows = []
    for t in mine:
        rows.append(row(i, t))
        i += 1
    html.append(u'<div class="dt-rows">%s</div>' % u"".join(rows))
elsewhere = [x for x in data["links"] if x.get(u"Walls") or x.get(u"Ceilings")]
if elsewhere:
    html.append(label(u"Links with walls or ceilings of their own") + u'<div class="dt-card dt-pre">%s</div>' % ui.esc(
        u"\n".join(u"%s: %d walls, %d ceilings" % (x["name"], x[u"Walls"], x[u"Ceilings"]) for x in elsewhere)
        + u"\nOpen that model and run Survey Types there to read its types."))
if wrong:
    html.append(label(u"Not read \u00b7 %d" % len(wrong)) + u'<div class="dt-card dt-pre">%s</div>'
                % ui.esc(u"\n".join(wrong[:40] + ([u"and %d more, all in the file" % (len(wrong) - 40)]
                                               if len(wrong) > 40 else []))))
html.append(ui.footer([u"WallType", u"CompoundStructure", u"CompoundStructureLayer", u"Parameter"]) + u'</div>')
out.print_html(u"".join(html))

try:                                                   # a help only: the path is on the page either way
    from System.Diagnostics import Process
    Process.Start("explorer.exe", u'/select,"%s"' % path)
except Exception:
    pass
