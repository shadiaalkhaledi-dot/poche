# -*- coding: utf-8 -*-
"""About Poché: where the knowledge came from."""
__title__ = "About"
__doc__ = (u"Where Poché's knowledge comes from: every reference its tools were checked against, with version and date, and which tool uses which.\n\nChanges in the model: nothing.")

from pyrevit import script
import poche_ui as ui

# ---- settings: the source register (update when a source is pulled) -------
SOURCES = [
    # (title, detail, status)  status: ok | attention
    (u"Revit API reference", u"dll2llm · RevitAPI.dll 25.5 · 2,306 types · 8 Dec 2026", "ok"),
    (u"Revit API UI reference", u"from RevitAPIUI.xml · 201 types · no parameter types · 8 Dec 2026", "ok"),
    (u"Revit SDK samples", u"RevitSdkSamples mirror · 2025 SDK · 1,307 C# files · 8 Dec 2026", "ok"),
    (u"pyRevit docs + source", u"pyrevitlabs/pyRevit @ 8546418 · docs, output, forms · 8 Dec 2026", "ok"),
    (u"Dynamo Primer", u"DynamoDS/DynamoPrimerNew @ cda51b2 · 180 pages · 8 Dec 2026", "ok"),
    (u"Revit API Developer's Guide + online reference", u"help.autodesk.com, Revit 2025 · live via the Autodesk Help connector · read per lookup", "ok"),
]
TOOLS = [
    (u"Print Sets · Survey", u"ViewSheetSet, ViewSheet, Parameter, FilteredElementCollector", u"db-u-v.md, db-g-i.md, db-e.md, db-f.md"),
    (u"Print Sets · Apply Plan (next)", u"ViewSheetSetting.Rename, PrintManager.PrintRange = Select", u"db-u-v.md, db-n-p.md, SDK ViewPrinter/PrintMgr.cs, help: PrintManager Class example"),
]
# ---------------------------------------------------------------------------

out = script.get_output()
accent = ui.setup(out, "Poché · About", "help")

html = [u'<div class="dt-page">']
html.append(ui.header(u"Help", u"Where this came from",
                      u"Every Poché tool is written with Claude and checked against the sources below."))
rows = []
for title, detail, st in SOURCES:
    rows.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main">'
                u'<div class="dt-title">%s</div><div class="dt-meta">%s</div></div>'
                u'<div class="dt-right">%s%s</div></div>'
                % (ui.glyph("sources", accent), ui.esc(title), ui.esc(detail),
                   ui.dot(st), u"Pulled" if st == "ok" else u"Pending"))
html.append(u'<div class="dt-label">Sources</div><div class="dt-rows">%s</div>' % u"".join(rows))

trace = u"".join(u'<div class="dt-sheet"><span class="dt-sn" style="width:180px">%s</span>%s'
                 u'<div class="dt-meta">→ %s</div></div>' % (ui.esc(t), ui.esc(a), ui.esc(f))
                 for t, a, f in TOOLS)
html.append(u'<div class="dt-label">Tool trace</div><div class="dt-card"><div class="dt-sheets" '
            u'style="margin:0;border:none;background:none">%s</div></div>' % trace)
html.append(u'<div class="dt-foot">While a source shows a brass dot, any tool that relies on it is still a draft.</div>')
html.append(u'</div>')
out.print_html(u"".join(html))
