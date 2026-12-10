# -*- coding: utf-8 -*-
"""Print Sets > Survey (read-only).

Lists every View/Sheet Set in the active model with the sheets in each
(collapsible), flags empty sets and sheets in no set, and saves a full
snapshot for Claude to read:  <exchange>\\printsets_<model>.json
(exchange folder: see poche_ui.exchange_dir)

The snapshot holds every set, every sheet, and each sheet's parameter values
(revision, issue, package fields...), so Claude can sort the sets into PCN,
SI, phase and package groups without guessing from names alone.

API used, checked against Revit API 25.5 (dll2llm, 8 Dec 2026):
  ViewSheetSet.Name / .Views / .IsAutomatic ......... db-u-v.md, db-g-i.md
  ViewSheet.SheetNumber / .IsPlaceholder ............ db-u-v.md
  Element.Parameters, Parameter.AsString/AsValueString  db-e.md, db-n-p.md
  FilteredElementCollector.OfClass .................. db-f.md
  Revision.GetAllRevisionIds(doc), ViewSheet.GetAllRevisionIds()  db-r.md, db-u-v.md
"""
__title__ = "Survey"
__doc__ = (u"Lists every print set, its sheets, revisions and sheet collections, and exports it all to Excel.\n\nUse when: before cleaning up print sets, or to see what is in a model.\nChanges in the model: nothing (read only).")

from poche_names import name_of
import io
import os
import json
import datetime

from pyrevit import revit, DB, script
import poche_ui as ui
import poche_sheets as SH
import poche_claude

# ---- settings -------------------------------------------------------------
START_COLLAPSED = True     # sets open closed; click a set to see its sheets
SAVE_SNAPSHOT = True       # write exchange\printsets_<model>.json
INCLUDE_SHEET_PARAMS = True  # sheet parameter values in the snapshot
SAVE_EXCEL = True          # write exchange\printsets_<model>_survey.xlsx (Print Sets, Sheets, Revisions, Collections)
OPEN_EXCEL = True          # open that workbook when Survey finishes
SHEET_COLUMNS = [u"Current Revision", u"Current Revision Description", u"Current Revision Date",
                 u"Sheet Issue Date", u"Series", u"Discipline", u"Drawing Type"]   # shown when the model has them
# ---------------------------------------------------------------------------

doc = revit.doc
try:
    import poche_schedule
    project_system = poche_schedule.current_system(doc)[0]
except Exception:
    project_system = None
out = script.get_output()
accent = ui.setup(out, u"Poché · Print Sets · Survey", "sheets")


def key(eid):
    return eid.ToString()


def param_values(el):
    vals = {}
    for p in el.Parameters:
        try:
            name = p.Definition.Name
            if p.StorageType == DB.StorageType.String:
                v = p.AsString()
            else:
                v = p.AsValueString()
            if v not in (None, u""):
                vals[name] = v
        except Exception:
            pass
    return vals


sets = sorted(DB.FilteredElementCollector(doc).OfClass(DB.ViewSheetSet),
              key=lambda s: name_of(s).lower())
all_sheets = sorted([s for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet)
                     if not s.IsPlaceholder], key=lambda v: v.SheetNumber)

# revisions, for cross-referencing sets <-> revisions
revisions = sorted([doc.GetElement(i) for i in DB.Revision.GetAllRevisionIds(doc)],
                   key=lambda r: r.SequenceNumber)
sheet_revs = dict((key(sh.Id), [key(x) for x in sh.GetAllRevisionIds()]) for sh in all_sheets)
rev_sheets = {}
for sid, rids in sheet_revs.items():
    for rid in rids:
        rev_sheets.setdefault(rid, set()).add(sid)


def rev_info(r):
    def g(attr):
        try:
            v = getattr(r, attr)
            return v if v not in (None, u"") else u""
        except Exception:
            return u""
    return {"id": key(r.Id), "sequence": r.SequenceNumber, "number": g("RevisionNumber"),
            "date": g("RevisionDate"), "description": g("Description"), "issued": bool(g("Issued")),
            "issued_to": g("IssuedTo"), "issued_by": g("IssuedBy")}


sheet_sets = {}      # sheet id -> [set ids]
snap_sets = []
rows = []
empty_count = 0

for i, s in enumerate(sets):
    views = list(s.Views)
    sheets = sorted([v for v in views if isinstance(v, DB.ViewSheet)],
                    key=lambda v: v.SheetNumber)
    others = [v for v in views if not isinstance(v, DB.ViewSheet)]
    for sh in sheets:
        sheet_sets.setdefault(key(sh.Id), []).append(key(s.Id))
    try:
        order = u"auto" if s.IsAutomatic else u"manual"
    except Exception:
        order = u""

    snap_sets.append({
        "id": key(s.Id), "name": name_of(s), "order": order,
        "sheets": [key(sh.Id) for sh in sheets],
        "revisions": dict(__import__("collections").Counter(
            rid for sh in sheets for rid in sheet_revs.get(key(sh.Id), []))),
        "collections": dict(__import__("collections").Counter(
            c for c in (SH.collection_name(doc, sh) for sh in sheets) if c)),
        "other_views": [{"id": key(v.Id), "name": name_of(v),
                         "type": str(v.ViewType)} for v in others],
    })

    meta = []
    if sheets:
        meta.append(u"%d sheet%s" % (len(sheets), u"" if len(sheets) == 1 else u"s"))
        meta.append(u"%s to %s" % (sheets[0].SheetNumber, sheets[-1].SheetNumber)
                    if len(sheets) > 1 else sheets[0].SheetNumber)
        cols = snap_sets[-1]["collections"]
        if cols:
            meta.append(u"collection " + u", ".join(sorted(cols, key=lambda c: -cols[c])[:2]))
    if others:
        meta.append(u"%d view%s" % (len(others), u"" if len(others) == 1 else u"s"))
    if order:
        meta.append(order + u" order")

    is_empty = not views
    if is_empty:
        empty_count += 1
    right = (ui.dot("attention") + u"Empty") if is_empty else out.linkify(s.Id)
    toggle = (u' onclick="var n=document.getElementById(\'dt-s%d\');'
              u'if(n){n.style.display=(n.style.display==\'none\')?\'block\':\'none\';}"'
              u' style="cursor:pointer"' % i) if sheets else u""
    chev = u'<span class="dt-chev">&#9656;</span>' if sheets else u'<span class="dt-chev"></span>'

    row = (u'<div class="dt-row"%s>%s<div class="dt-ico">%s</div><div class="dt-main">'
           u'<div class="dt-title">%s</div><div class="dt-meta">%s</div></div>'
           u'<div class="dt-right">%s</div></div>'
           % (toggle, chev, ui.glyph("inventory", accent, empty=is_empty), ui.esc(name_of(s)),
              ui.esc(u" · ".join(meta) or u"no views"), right))
    if sheets:
        row += (u'<div class="dt-sheets dt-fold" id="dt-s%d" style="display:%s">%s</div>'
                % (i, u"none" if START_COLLAPSED else u"block", u"".join(
                    u'<div class="dt-sheet"><span class="dt-sn">%s</span>%s</div>'
                    % (ui.esc(sh.SheetNumber), ui.esc(name_of(sh))) for sh in sheets)))
    rows.append(row)

loose = [sh for sh in all_sheets if key(sh.Id) not in sheet_sets]

# ---- snapshot for Claude ----------------------------------------------------
snap_path = None
if SAVE_SNAPSHOT:
    ex = ui.exchange_dir(__file__)
    if ex:
        safe = u"".join(c if (c.isalnum() or c in u"-_") else u"_" for c in doc.Title)
        snap_path = os.path.join(ex, u"printsets_%s.json" % safe)
        snap = {
            "tool": u"Poché Print Sets Survey", "format": 1,
            "exported": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "model": doc.Title,
            "revit": doc.Application.VersionNumber,
            "counts": {"sets": len(sets), "sheets": len(all_sheets),
                       "sheets_in_no_set": len(loose), "empty_sets": empty_count},
            "sets": snap_sets,
            "revisions": [rev_info(r) for r in revisions],
            "naming_system": project_system,
            "sheets": [{
                "id": key(sh.Id), "number": sh.SheetNumber, "name": name_of(sh),
                "in_sets": sheet_sets.get(key(sh.Id), []),
                "revisions": sheet_revs.get(key(sh.Id), []),
                "collection": SH.collection_name(doc, sh),
                "params": param_values(sh) if INCLUDE_SHEET_PARAMS else {},
            } for sh in all_sheets],
        }
        text = json.dumps(snap, indent=1, ensure_ascii=False)
        try:
            text = unicode(text)  # noqa: F821 (IronPython)
        except NameError:
            pass
        with io.open(snap_path, "w", encoding="utf-8") as f:
            f.write(text)
        claude_path = snap_path[:-5] + u"_FOR_CLAUDE.md"
        poche_claude.write(claude_path, doc.Title, os.path.basename(snap_path),
                           u"printsets_%s_plan.xlsx" % safe, project_system)

# ---- page -----------------------------------------------------------------
html = [u'<div class="dt-page">']
html.append(ui.header(u"Print Sets", u"Survey",
                      u"Every print set in this model, and the sheets inside each. Nothing is changed."))
html.append(ui.stats([
    (len(sets), u"Print sets", None),
    (len(all_sheets) - len(loose), u"Sheets in sets", None),
    (len(loose), u"In no set", "attention" if loose else None),
    (empty_count, u"Empty sets", "attention" if empty_count else None),
]))

if sets:
    html.append(u'<div class="dt-label" style="display:flex;align-items:center">'
                u'<span style="flex-grow:1">Sets · click a set to open it</span>'
                u'<a style="cursor:pointer;letter-spacing:.16em" onclick="var a=document.querySelectorAll(\'.dt-fold\');'
                u'var o=a.length&&a[0].style.display==\'none\';for(var i=0;i<a.length;i++){a[i].style.display=o?\'block\':\'none\';}">'
                u'OPEN / CLOSE ALL</a></div>')
    html.append(u'<div class="dt-rows">%s</div>' % u"".join(rows))
else:
    html.append(u'<p class="dt-sub">This model has no saved print sets.</p>')

# ---- revisions <-> print sets -------------------------------------------------
set_sheets = dict((ss["id"], set(ss["sheets"])) for ss in snap_sets)
set_name = dict((ss["id"], ss["name"]) for ss in snap_sets)
rrows, unmatched = [], 0
rev_best = {}
for r in reversed(revisions):
    rs = rev_sheets.get(key(r.Id), set())
    best, score = None, 0.0
    for sid, shs in set_sheets.items():
        if not shs or not rs:
            continue
        j = float(len(rs & shs)) / len(rs | shs)
        if j > score:
            best, score = sid, j
    rev_best[key(r.Id)] = (set_name.get(best, u"") if best else u"", score)
    if not rs:
        right = ui.dot("none") + u"no sheets"
    elif best and score >= 0.999:
        right = ui.dot("ok") + ui.esc(set_name[best])
    elif best and score >= 0.5:
        right = ui.dot("attention") + u"%s (%d%%)" % (ui.esc(set_name[best]), int(score * 100))
    else:
        right = ui.dot("attention") + u"no print set"
        unmatched += 1
    rrows.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main">'
                 u'<div class="dt-title">%s</div><div class="dt-meta">Rev %d · %s · %d sheet%s</div></div>'
                 u'<div class="dt-right">%s</div></div>'
                 % (ui.glyph("sheet", accent), ui.esc(r.Description or u"(no description)"),
                    r.SequenceNumber, ui.esc(r.RevisionDate or u"no date"), len(rs),
                    u"" if len(rs) == 1 else u"s", right))
if revisions:
    html.append(u'<div class="dt-label" style="cursor:pointer" onclick="var n=document.getElementById(\'dt-revs\');'
                u'n.style.display=(n.style.display==\'none\')?\'block\':\'none\';">'
                u'Revisions · %d · %d without a print set · click to open</div>'
                u'<div id="dt-revs" class="dt-rows" style="display:none">%s</div>'
                % (len(revisions), unmatched, u"".join(rrows)))

if loose:
    html.append(u'<div class="dt-label">Sheets in no set · %d</div><div class="dt-card"><div class="dt-sheets" '
                u'style="margin:0;border:none;background:none">%s</div></div>' % (len(loose), u"".join(
                    u'<div class="dt-sheet"><span class="dt-sn">%s</span>%s</div>'
                    % (ui.esc(sh.SheetNumber), ui.esc(name_of(sh))) for sh in loose)))

# ---- the survey as an Excel workbook ---------------------------------------------
xlsx_path = None
if SAVE_EXCEL and ui.exchange_dir(__file__):
    try:
        import collections as _c
        import poche_xlsx as X
        safe = u"".join(c if (c.isalnum() or c in u"-_") else u"_" for c in doc.Title)
        xlsx_path = os.path.join(ui.exchange_dir(__file__), u"printsets_%s_survey.xlsx" % safe)
        stage_param = (project_system or {}).get(u"stage_parameter", u"Stage")
        by_id = dict((key(sh.Id), sh) for sh in all_sheets)
        rev_by_id = dict((key(r.Id), r) for r in revisions)
        pvals = dict((key(sh.Id), param_values(sh)) for sh in all_sheets)
        colname = dict((key(sh.Id), SH.collection_name(doc, sh) or u"") for sh in all_sheets)
        extra = [c for c in SHEET_COLUMNS if any(c in v for v in pvals.values())]

        def tally(values, top=4):
            cnt = _c.Counter(v for v in values if v)
            return u"; ".join(u"%s (%d)" % kv for kv in cnt.most_common(top))

        set_rows = []
        for ss in snap_sets:
            shs = [by_id[x] for x in ss["sheets"] if x in by_id]
            set_rows.append([ss["id"], ss["name"], len(shs),
                             shs[0].SheetNumber if shs else u"", shs[-1].SheetNumber if shs else u"",
                             tally(colname[key(x.Id)] for x in shs),
                             tally(pvals[key(x.Id)].get(stage_param) for x in shs),
                             tally(((rev_by_id[r].Description or u"(no description)")
                                    for x in shs for r in sheet_revs.get(key(x.Id), []) if r in rev_by_id), 3),
                             ss["order"], len(ss["other_views"]), u"yes" if not shs and not ss["other_views"] else u""])
        sheet_rows = []
        for sh in all_sheets:
            k = key(sh.Id)
            in_sets = [set_name.get(x, u"") for x in sheet_sets.get(k, [])]
            revs = [rev_by_id[r] for r in sheet_revs.get(k, []) if r in rev_by_id]
            sheet_rows.append([k, sh.SheetNumber, name_of(sh), colname[k], pvals[k].get(stage_param, u""),
                               len(in_sets), u"; ".join(sorted(in_sets)),
                               u"; ".join(u"%d %s" % (r.SequenceNumber, r.Description or u"") for r in revs)]
                              + [pvals[k].get(c, u"") for c in extra])
        rev_rows = []
        for r in revisions:
            rs = rev_sheets.get(key(r.Id), set())
            bn, sc = rev_best.get(key(r.Id), (u"", 0.0))
            rev_rows.append([key(r.Id), r.SequenceNumber, rev_info(r)["number"], r.RevisionDate or u"",
                             r.Description or u"", u"yes" if rev_info(r)["issued"] else u"no", len(rs),
                             tally(colname.get(x) for x in rs), bn, (u"%d%%" % int(sc * 100)) if bn else u""])
        col_rows = []
        groups = _c.defaultdict(list)
        for sh in all_sheets:
            groups[colname[key(sh.Id)] or u"(no collection)"].append(sh)
        for name in sorted(groups, key=lambda n: (n == u"(no collection)", n.lower())):
            shs = groups[name]
            col_rows.append([name, len(shs), u"%s to %s" % (shs[0].SheetNumber, shs[-1].SheetNumber),
                             tally(pvals[key(x.Id)].get(stage_param) for x in shs),
                             tally((set_name.get(y, u"") for x in shs for y in sheet_sets.get(key(x.Id), [])), 6)])
        X.write_tables(xlsx_path, [
            {"name": u"Print Sets", "rows": set_rows, "widths": {0: 9, 1: 46, 2: 8, 3: 11, 4: 11, 5: 34, 6: 30, 7: 50},
             "headers": [u"id", u"print set", u"sheets", u"first", u"last", u"sheet collections", stage_param,
                         u"revisions on its sheets", u"order", u"other views", u"empty"]},
            {"name": u"Sheets", "rows": sheet_rows, "widths": {0: 9, 1: 12, 2: 44, 3: 30, 4: 26, 5: 7, 6: 60, 7: 60},
             "headers": [u"id", u"number", u"name", u"sheet collection", stage_param, u"sets", u"in print sets",
                         u"revisions"] + extra},
            {"name": u"Revisions", "rows": rev_rows, "widths": {0: 9, 1: 6, 2: 8, 3: 12, 4: 44, 5: 7, 6: 7, 7: 34, 8: 44, 9: 8},
             "headers": [u"id", u"seq", u"number", u"date", u"description", u"issued", u"sheets",
                         u"sheet collections", u"closest print set", u"match"]},
            {"name": u"Collections", "rows": col_rows, "widths": {0: 36, 1: 7, 2: 22, 3: 34, 4: 80},
             "headers": [u"sheet collection", u"sheets", u"range", stage_param, u"print sets holding them"]},
        ])
        if OPEN_EXCEL:
            try:
                from System.Diagnostics import Process, ProcessStartInfo
                psi = ProcessStartInfo(xlsx_path)
                psi.UseShellExecute = True
                Process.Start(psi)
            except Exception:
                pass
    except Exception as e:
        html.append(u'<div class="dt-label">Excel</div><div class="dt-card"><div class="dt-pre">'
                    u'The workbook was not written: %s</div></div>' % ui.esc(u"%s" % e))
        xlsx_path = None
if xlsx_path:
    html.append(u'<div class="dt-label">Excel</div><div class="dt-card"><div class="dt-pre">%s\n'
                u'Tabs: Print Sets · Sheets · Revisions · Collections</div></div>' % ui.esc(xlsx_path))

if snap_path:
    ask = (u"In this folder: %s\n"
           u"Read %s and follow it: organize this model's print sets "
           u"(snapshot %s%s). Show me the scheme first, then write the plan file."
           % (os.path.dirname(snap_path), os.path.basename(claude_path), os.path.basename(snap_path),
              (u", survey workbook " + os.path.basename(xlsx_path)) if xlsx_path else u""))
    copied = False
    try:
        script.clipboard_copy(ask)
        copied = True
    except Exception:
        pass
    html.append(u'<div class="dt-label">For Claude</div><div class="dt-card"><div class="dt-pre">%s'
                u'</div></div>' % ui.esc(ask))
    html.append(u'<div class="dt-foot">%s</div>' % (
        u"This request is on your clipboard. Paste it into Claude (with the exchange folder connected)."
        if copied else u"Copy the request above into Claude (with the exchange folder connected)."))
html.append(ui.footer([u"ViewSheetSet", u"ViewSheet", u"Parameter", u"FilteredElementCollector"]))
html.append(u'</div>')

out.print_html(u"".join(html))
