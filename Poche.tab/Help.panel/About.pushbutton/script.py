# -*- coding: utf-8 -*-
"""About Poché: where the knowledge came from."""
__title__ = "About"
__doc__ = (u"Where Poché's knowledge comes from: every reference its tools were checked against, with version and date, "
           u"which tool uses which, and the build rules every tool follows (docs/BUILD_RULES.md).\n\n"
           u"Changes in the model: nothing.")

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
    (u"Detail Keynotes", u"IndependentTag, FamilyInstance.GetSubComponentIds, Instance.GetTransform, KeynoteTable", u"db-g-i.md, db-f.md, db-j-l.md, db-t.md"),
    (u"Detail Starter", u"ViewDrafting, Viewport, FamilyInstance.GetSubComponentIds, IndependentTag, ViewSchedule.CreateKeynoteLegend, ScheduleSheetInstance", u"db-u-v.md, db-f.md, db-g-i.md, db-s.md, db-b-c.md"),
    (u"Issue Check", u"Revision, RevisionCloud.GetSheetIds, IndependentTag.GetTaggedLocalElementIds, ViewSheet.GetAllViewports, Viewport", u"RevitAPI.xml 2025.4, 29 Dec 2026"),
    (u"Keynotes", u"KeynoteTable, KeyBasedTreeEntryTable.Reload and LoadFrom, ExternalFileReference, IndependentTag, Material, Viewport, UIDocument.ShowElements", u"db-j-l.md, db-e.md, db-m.md, db-b-c.md, db-g-i.md, db-u-v.md"),
    (u"Material Look", u"Material, FillPatternElement, FillPattern, FillGrid, KeynoteTable, WorksharingUtils, CompoundStructure", u"RevitAPI.xml 2025.4"),
    (u"Door Check", u"ViewSchedule, ScheduleDefinition, ScheduleField, FamilyInstance, PhaseFilter, Parameter, UIDocument.ShowElements", u"RevitAPI.xml and RevitAPIUI.xml, 2025.4"),
]
# The build rules every tool follows (full list: docs/BUILD_RULES.md). "tested" = tests/test_scripts.py
# fails any tool that breaks it. New trap found: add it here, in BUILD_RULES.md and in the tests.
RULES = [
    (u"Element names through name_of()", u"IronPython can raise 'AttributeError: Name' on .Name, element types above all "
     u"(broke Sheet Clash on link types, 10 Dec 2026). Every tool reads names with lib/poche_names.name_of.", u"tested"),
    (u"No GetValue on the Name property", u"Fails in IronPython ('getset_descriptor' has no GetValue): broke Check Rooms.", u"tested"),
    (u"Print range before ViewSheetSetting", u"Set PrintRange = Select before reading ViewSheetSetting, or Revit throws.",
     u"tested"),
    (u"Python 2 only", u"No f-strings, nonlocal or type hints; u\"\" text; io.open with utf-8 for files.", u"review"),
    (u"Accents in json.dumps", u"IronPython stops at the first accent (\u00e9) without ensure_ascii=False. Found in Door Check, before Revit.", u"review"),
    (u"One transaction after a preview", u"Model changes: preview first, one undo step, roll back on any error. "
     u"Read-only tools open no transaction.", u"review"),
    (u"Poché dialogs only", u"choose, pick, ask_text, fill_in, confirm, notice. No stock Revit or pyRevit pop-ups.",
     u"review"),
    (u"Knowledge, not people", u"No client names, user names or credentials in tools, files or samples.", u"review"),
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
rules = u"".join(u'<div class="dt-row"><div class="dt-main"><div class="dt-title">%s</div><div class="dt-meta">%s</div>'
                 u'</div><div class="dt-right">%s%s</div></div>'
                 % (ui.esc(t), ui.esc(d), ui.dot("ok" if how == u"tested" else "none"),
                    u"Tested" if how == u"tested" else u"Review") for t, d, how in RULES)
html.append(u'<div class="dt-label">Rules every tool follows</div><div class="dt-rows">%s</div>' % rules)
html.append(u'<div class="dt-foot">While a source shows a brass dot, any tool that relies on it is still a draft.</div>')
html.append(u'</div>')
out.print_html(u"".join(html))
