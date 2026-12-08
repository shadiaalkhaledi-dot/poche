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
__doc__ = ("Read-only survey of every print set, its sheets and the revisions they carry. "
           "Saves a snapshot for Claude to plan new names from.")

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
              key=lambda s: s.Name.lower())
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
        "id": key(s.Id), "name": s.Name, "order": order,
        "sheets": [key(sh.Id) for sh in sheets],
        "revisions": dict(__import__("collections").Counter(
            rid for sh in sheets for rid in sheet_revs.get(key(sh.Id), []))),
        "collections": dict(__import__("collections").Counter(
            c for c in (SH.collection_name(doc, sh) for sh in sheets) if c)),
        "other_views": [{"id": key(v.Id), "name": v.Name,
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
           % (toggle, chev, ui.glyph("inventory", accent, empty=is_empty), ui.esc(s.Name),
              ui.esc(u" · ".join(meta) or u"no views"), right))
    if sheets:
        row += (u'<div class="dt-sheets dt-fold" id="dt-s%d" style="display:%s">%s</div>'
                % (i, u"none" if START_COLLAPSED else u"block", u"".join(
                    u'<div class="dt-sheet"><span class="dt-sn">%s</span>%s</div>'
                    % (ui.esc(sh.SheetNumber), ui.esc(sh.Name)) for sh in sheets)))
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
                "id": key(sh.Id), "number": sh.SheetNumber, "name": sh.Name,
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
for r in reversed(revisions):
    rs = rev_sheets.get(key(r.Id), set())
    best, score = None, 0.0
    for sid, shs in set_sheets.items():
        if not shs or not rs:
            continue
        j = float(len(rs & shs)) / len(rs | shs)
        if j > score:
            best, score = sid, j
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
                    % (ui.esc(sh.SheetNumber), ui.esc(sh.Name)) for sh in loose)))

if snap_path:
    ask = (u"In this folder: %s\n"
           u"Read %s and follow it: organize this model's print sets "
           u"(snapshot %s). Show me the scheme first, then write the plan file."
           % (os.path.dirname(snap_path), os.path.basename(claude_path), os.path.basename(snap_path)))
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
