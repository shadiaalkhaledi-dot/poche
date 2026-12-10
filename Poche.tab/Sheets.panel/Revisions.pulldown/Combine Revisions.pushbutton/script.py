# -*- coding: utf-8 -*-
"""Sheets > Revisions > Combine Revisions.

Several revisions into one: every revision cloud of the chosen revisions is pointed at the target
revision (RevisionCloud.RevisionId), and sheets that list a source revision by hand (Revisions on
Sheet) list the target instead. Nothing is copied or redrawn: each cloud keeps its sketch, type,
comments and revision tags. Whole project, or only some sheets. Issued revisions are un-issued for
the change and issued again straight after (Revit refuses to touch clouds on an issued revision).
Optionally deletes source revisions left with nothing on them. Preview first, one undo step.

Replaces the Dynamo "Combine Revision Clouds" graph, which drew new clouds on the target and left
the originals on their old revisions (so nothing was really combined, and tags stayed behind).

API, checked against Revit API 25.5 (dll2llm, 10 Dec 2026):
  Revision.GetAllRevisionIds, Revision.Issued / SequenceNumber / RevisionDate / Description ... db-r.md
  RevisionCloud.RevisionId { get; set; }, RevisionCloud.GetSheetIds, OwnerViewId .......... db-r.md
  ViewSheet.GetAdditionalRevisionIds / SetAdditionalRevisionIds ........................... db-u-v.md
  (Revision.CombineWithNext / CombineWithPrevious do the same for neighbouring revisions only.)
"""
__title__ = "Combine\nRevisions"
__doc__ = (u"Combines several revisions into one: their revision clouds move to the revision you pick (same "
           u"clouds, tags and comments, nothing redrawn), and sheets that list them by hand list that revision "
           u"instead. Whole project or only some sheets.\n\n"
           u"Use when: a set of revisions should read as one issue (e.g. several working revisions before an addendum).\n"
           u"Changes in the model: the revision of the moved clouds, sheets' Revisions on Sheet lists, and "
           u"optionally deletes revisions left empty. Issued revisions are re-issued straight after. One undo step.")

from pyrevit import revit, DB, script
from System.Collections.Generic import List
from poche_names import name_of
import poche_ui as ui
import poche_dialogs as D
import poche_revisions as R

SEC = "sheets"
EYE = u"Revisions"
doc = revit.doc
out = script.get_output()
accent = ui.setup(out, u"Poché · Combine Revisions", SEC)


def note(title, msg, detail=None):
    D.notice(title, msg, detail=detail, eyebrow=EYE, section=SEC)


def k(eid):
    return eid.ToString()


# ---- read (no transaction) ---------------------------------------------------------------------
revs = [doc.GetElement(i) for i in DB.Revision.GetAllRevisionIds(doc)]
if len(revs) < 2:
    note(u"Nothing to combine", u"This model has %d revision%s." % (len(revs), u"" if len(revs) == 1 else u"s"))
    script.exit()
rev_by = dict((k(r.Id), r) for r in revs)


def number(r):
    try:
        return r.RevisionNumber or u""
    except Exception:          # per-sheet numbering: there is no project-wide number
        return u""


def label(r):
    parts = [x for x in (r.RevisionDate, r.Description) if x]
    return u" · ".join(parts) or u"(no date or description)"


clouds, cloud_el, held = [], {}, set()
for c in DB.FilteredElementCollector(doc).OfClass(DB.RevisionCloud):
    owner = doc.GetElement(c.OwnerViewId)
    if owner is not None and owner.ViewType == DB.ViewType.Legend:
        held.add(k(c.RevisionId))                 # a legend sample: left alone, and its revision is never "empty"
        continue
    clouds.append({u"id": k(c.Id), u"rev": k(c.RevisionId), u"sheets": [k(s) for s in c.GetSheetIds()]})
    cloud_el[k(c.Id)] = c
sheets = [s for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet) if not s.IsPlaceholder]
sheet_by = dict((k(s.Id), s) for s in sheets)
extra = dict((k(s.Id), [k(i) for i in s.GetAdditionalRevisionIds()]) for s in sheets)
count = {}
for c in clouds:
    count[c[u"rev"]] = count.get(c[u"rev"], 0) + 1
on_lists = {}
for s, rs in extra.items():
    for r in rs:
        on_lists[r] = on_lists.get(r, 0) + 1


def trail(r):
    bits = [u"%d cloud%s" % (count.get(k(r.Id), 0), u"" if count.get(k(r.Id), 0) == 1 else u"s")]
    if on_lists.get(k(r.Id)):
        bits.append(u"on %d sheet list%s" % (on_lists[k(r.Id)], u"" if on_lists[k(r.Id)] == 1 else u"s"))
    if r.Issued:
        bits.append(u"issued")
    return u" · ".join(bits)


def row(r):
    lead = u"Seq %d" % r.SequenceNumber + ((u" · Rev " + number(r)) if number(r) else u"")
    return (k(r.Id), lead, label(r), trail(r))


# ---- 1. target, 2. sources, 3. scope -----------------------------------------------------------
target = D.pick([row(r) for r in revs], u"Combine into which revision?", button=u"Next", noun=u"revisions",
                lead_width=110, eyebrow=EYE, section=SEC,
                message=u"The revision that stays. The clouds of the revisions you pick next move onto it.")
if not target:
    script.exit()
choices = [row(r) for r in revs if k(r.Id) != target and (count.get(k(r.Id)) or on_lists.get(k(r.Id)))]
if not choices:
    note(u"Nothing to combine", u"No other revision has clouds or appears on a sheet.")
    script.exit()
sources = D.pick(choices, u"Which revisions go into it?", multiselect=True, button=u"Next", noun=u"revisions",
                 lead_width=110, eyebrow=EYE, section=SEC,
                 message=u"Into: Seq %d · %s. Only revisions with clouds or on a sheet list are shown."
                         % (rev_by[target].SequenceNumber, label(rev_by[target])))
if not sources:
    script.exit()
scope = D.choose(u"Where?", [
    (u"all", u"Whole project", u"Every cloud of these revisions, on every sheet and view"),
    (u"some", u"Only some sheets", u"Clouds that appear on the sheets you pick"),
], eyebrow=EYE, section=SEC, width=520)
if not scope:
    script.exit()
picked = None
if scope == u"some":
    src = set(sources)
    show = set(s for c in clouds if c[u"rev"] in src for s in c[u"sheets"])
    show |= set(s for s, rs in extra.items() if src & set(rs))
    srows = [(sk, sheet_by[sk].SheetNumber, name_of(sheet_by[sk]), None)
             for sk in sorted(show, key=lambda x: sheet_by[x].SheetNumber) if sk in sheet_by]
    if not srows:
        note(u"Nothing to combine", u"No sheet shows clouds of those revisions.")
        script.exit()
    picked = D.pick(srows, u"Which sheets?", multiselect=True, button=u"Preview", noun=u"sheets",
                    lead_width=90, eyebrow=EYE, section=SEC,
                    message=u"Sheets that show clouds of the chosen revisions, or list them by hand.")
    if not picked:
        script.exit()

p = R.plan(dict((kk, {u"issued": r.Issued}) for kk, r in rev_by.items()), clouds, extra, sources, target, picked,
           held=held)
if not p[u"clouds"] and not p[u"extra"]:
    note(u"Nothing to combine", u"No cloud or sheet list matches that choice.")
    script.exit()


# ---- 4. preview ----------------------------------------------------------------------------------
def rv(rk):
    r = rev_by[rk]
    return u"Seq %d · %s" % (r.SequenceNumber, label(r))


rows = []
for sk in sorted(set(p[u"per_sheet"]) | set(p[u"extra"]), key=lambda x: sheet_by[x].SheetNumber if x in sheet_by else x):
    if sk not in sheet_by:
        continue
    bits = []
    if p[u"per_sheet"].get(sk):
        bits.append(u"%d cloud%s move" % (p[u"per_sheet"][sk], u"" if p[u"per_sheet"][sk] == 1 else u"s"))
    if sk in p[u"extra"]:
        bits.append(u"Revisions on Sheet list updated")
    if picked is not None and sk not in picked:
        bits.append(u"not picked, but shares a view with a picked sheet")
    rows.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main"><div class="dt-title">%s  %s'
                u'</div><div class="dt-meta">%s</div></div><div class="dt-right">%s</div></div>'
                % (ui.glyph("revisions", accent), ui.esc(sheet_by[sk].SheetNumber), ui.esc(name_of(sheet_by[sk])),
                   ui.esc(u" · ".join(bits)), ui.dot("attention" if picked is not None and sk not in picked else "ok")))
unplaced = len([c for c in p[u"clouds"] if not cloud_el[c].GetSheetIds()])
out.print_html(u'<div class="dt-page">%s%s<div class="dt-label">Into %s</div><p class="dt-meta">From: %s</p>'
               u'<div class="dt-rows">%s</div><p class="dt-meta">%s</p>%s</div>' % (
    ui.header(u"Revisions", u"Check before anything changes", u"Nothing is changed until you confirm."),
    ui.stats([(len(p[u"clouds"]), u"Clouds move", None), (len(p[u"per_sheet"]), u"Sheets", None),
              (len(p[u"extra"]), u"Sheet lists", None), (len(p[u"unissue"]), u"Issued", "attention" if p[u"unissue"] else None)]),
    ui.esc(rv(target)), ui.esc(u"; ".join(rv(s) for s in sources if s != target)), u"".join(rows),
    ui.esc((u"%d cloud%s in views on no sheet move too." % (unplaced, u"" if unplaced == 1 else u"s")) if unplaced else u""),
    ui.footer([u"RevisionCloud.RevisionId", u"ViewSheet.SetAdditionalRevisionIds", u"Revision.Issued"])))

# ---- 5. confirm ---------------------------------------------------------------------------------
msg = u"%d cloud%s move to Seq %d. Tags, comments and shapes stay with them." % (
    len(p[u"clouds"]), u"" if len(p[u"clouds"]) == 1 else u"s", rev_by[target].SequenceNumber)
if p[u"unissue"]:
    msg += (u" Issued, so Revit won't change their clouds until they're opened: %s. Poché un-issues them for this "
            u"change and issues them again straight after." % u"; ".join(rv(r) for r in p[u"unissue"]))
if p[u"elsewhere"]:
    msg += u" %d cloud%s also show on sheets you didn't pick (they sit in shared views): they move there too." % (
        len(p[u"elsewhere"]), u"" if len(p[u"elsewhere"]) == 1 else u"s")
deletable = [r for r in p[u"emptied"] if not rev_by[r].Issued]
opts = [(u"go", u"Combine", u"Keep the source revisions in the list (now empty)")]
if deletable:
    opts.append((u"go_del", u"Combine and delete the emptied revisions",
                 u"Deletes %s. Later revisions move up in sequence." % u"; ".join(rv(r) for r in deletable)))
go = D.choose(u"Combine %d revision%s into Seq %d?" % (len(sources), u"" if len(sources) == 1 else u"s",
                                                      rev_by[target].SequenceNumber),
              opts, message=msg, eyebrow=EYE, section=SEC, width=600)
if go not in (u"go", u"go_del"):
    script.exit()

# ---- 6. one transaction -------------------------------------------------------------------------
tid = rev_by[target].Id
t = DB.Transaction(doc, u"Poché: combine revisions")
t.Start()
try:
    for r in p[u"unissue"]:
        rev_by[r].Issued = False
    for c in p[u"clouds"]:
        cloud_el[c].RevisionId = tid
    for sk, new in p[u"extra"].items():
        sheet_by[sk].SetAdditionalRevisionIds(List[DB.ElementId]([rev_by[r].Id for r in new]))
    deleted = []
    if go == u"go_del" and deletable:
        doc.Delete(List[DB.ElementId]([rev_by[r].Id for r in deletable]))
        deleted = deletable
    for r in p[u"unissue"]:
        if r not in deleted:
            rev_by[r].Issued = True
    t.Commit()
except Exception as e:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    note(u"Nothing was changed", u"Revit didn't accept the combine.", detail=u"%s" % e)
    script.exit()

note(u"Revisions combined",
     u"%d cloud%s now on Seq %d%s%s. Ctrl+Z undoes it all." % (
         len(p[u"clouds"]), u"" if len(p[u"clouds"]) == 1 else u"s", rev_by[target].SequenceNumber,
         (u"; %d sheet list%s updated" % (len(p[u"extra"]), u"" if len(p[u"extra"]) == 1 else u"s")) if p[u"extra"] else u"",
         (u"; %d empty revision%s deleted" % (len(deleted), u"" if len(deleted) == 1 else u"s")) if deleted else u""))
