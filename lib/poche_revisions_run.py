# -*- coding: utf-8 -*-
"""Sheets > Revisions > Combine Clouds / Wrap Clouds: the shared flow.

Adds clouds only. Existing clouds and revisions are read, never deleted, moved or re-assigned.
Flow: pick the revisions to gather -> pick the target (an existing revision or a new one) -> whole
project or some sheets -> preview -> one transaction (one undo step).
  mode "combine": per view, one new cloud whose sketch is every gathered cloud's outline.
                  If Revit refuses the joined sketch, each outline is copied as its own cloud instead.
  mode "wrap":    per view, one new rectangular cloud around every gathered cloud, 5 mm clear on paper.
The new cloud takes the cloud type of the first gathered cloud and their Comments (joined).
If the target is issued, Revit won't take new clouds on it: it is un-issued for the change and issued
again straight after.

API, checked against Revit API 25.5 (dll2llm, 10 Dec 2026):
  Revision.GetAllRevisionIds, Revision.Create, Revision.Issued / Description ......... db-r.md
  RevisionCloud.Create(doc, view, revisionId, IList<Curve>), GetSketchCurves,
    GetSheetIds, RevisionId, OwnerViewId ("no requirement that the curves form closed loops") db-r.md
  View.RightDirection / UpDirection / ViewDirection / Scale ............................ db-u-v.md
  Curve.Tessellate, Line.CreateBound, Element.ChangeTypeId
"""
from pyrevit import revit, DB, script
from System.Collections.Generic import List
from poche_names import name_of
import poche_ui as ui
import poche_dialogs as D
import poche_revisions as R

SEC = "sheets"
EYE = u"Revisions"
NEW = u"__new__"
WHAT = {
    u"combine": (u"Combine Clouds", u"one cloud made of their outlines", u"Combine"),
    u"wrap": (u"Wrap Clouds", u"one rectangular cloud around them", u"Wrap"),
}


def k(eid):
    return eid.ToString()


def s_(n):
    return u"" if n == 1 else u"s"


def main(mode):
    doc = revit.doc
    tool, makes, verb = WHAT[mode]
    out = script.get_output()
    accent = ui.setup(out, u"Poché · " + tool, SEC)

    def note(title, msg, detail=None):
        D.notice(title, msg, detail=detail, eyebrow=EYE, section=SEC)

    # ---- read (no transaction) -------------------------------------------------------------------
    revs = [doc.GetElement(i) for i in DB.Revision.GetAllRevisionIds(doc)]
    rev_by = dict((k(r.Id), r) for r in revs)
    clouds, cloud_el = [], {}
    for c in DB.FilteredElementCollector(doc).OfClass(DB.RevisionCloud):
        owner = doc.GetElement(c.OwnerViewId)
        if owner is None or owner.ViewType == DB.ViewType.Legend:
            continue                                  # legend samples are not changes: left out
        clouds.append({u"id": k(c.Id), u"rev": k(c.RevisionId), u"view": k(c.OwnerViewId),
                       u"sheets": [k(s) for s in c.GetSheetIds()]})
        cloud_el[k(c.Id)] = c
    sheets = [s for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet) if not s.IsPlaceholder]
    sheet_by = dict((k(s.Id), s) for s in sheets)
    count = {}
    for c in clouds:
        count[c[u"rev"]] = count.get(c[u"rev"], 0) + 1

    def label(r):
        return u" · ".join([x for x in (r.RevisionDate, r.Description) if x]) or u"(no date or description)"

    def rv(rk):
        return u"Seq %d · %s" % (rev_by[rk].SequenceNumber, label(rev_by[rk]))

    def row(r):
        n = count.get(k(r.Id), 0)
        return (k(r.Id), u"Seq %d" % r.SequenceNumber, label(r),
                u"%d cloud%s%s" % (n, s_(n), u" · issued" if r.Issued else u""))

    with_clouds = [r for r in revs if count.get(k(r.Id))]
    if not with_clouds:
        note(u"No clouds", u"No revision in this model has clouds outside legends.")
        script.exit()

    # ---- 1. which revisions, 2. into which, 3. where ---------------------------------------------
    sources = D.pick([row(r) for r in with_clouds], u"Which revisions' clouds?", multiselect=True,
                     button=u"Next", noun=u"revisions", lead_width=80, eyebrow=EYE, section=SEC,
                     message=u"Their clouds are read, not changed. In each view, %s is added." % makes)
    if not sources:
        script.exit()
    trows = [(NEW, u"New", u"A new revision", u"Added at the end of the list; rename it after")]
    trows += [row(r) for r in revs if k(r.Id) not in set(sources)]
    target = D.pick(trows, u"Put the new clouds on which revision?", button=u"Next", noun=u"revisions",
                    lead_width=80, eyebrow=EYE, section=SEC,
                    message=u"Gathering: %s." % u"; ".join(rv(x) for x in sources))
    if not target:
        script.exit()
    scope = D.choose(u"Where?", [
        (u"all", u"Whole project", u"Every view and sheet with clouds of those revisions"),
        (u"some", u"Only some sheets", u"Views on the sheets you pick, and clouds drawn on those sheets"),
    ], eyebrow=EYE, section=SEC, width=520)
    if not scope:
        script.exit()
    picked = None
    if scope == u"some":
        src = set(sources)
        show = set(s for c in clouds if c[u"rev"] in src for s in c[u"sheets"])
        srows = [(sk, sheet_by[sk].SheetNumber, name_of(sheet_by[sk]), None)
                 for sk in sorted(show, key=lambda x: sheet_by[x].SheetNumber) if sk in sheet_by]
        if not srows:
            note(u"Nothing to do", u"No sheet shows clouds of those revisions.")
            script.exit()
        picked = D.pick(srows, u"Which sheets?", multiselect=True, button=u"Preview", noun=u"sheets",
                        lead_width=90, eyebrow=EYE, section=SEC,
                        message=u"Sheets that show clouds of the chosen revisions.")
        if not picked:
            script.exit()

    g = R.group(clouds, sources, picked)
    if not g[u"order"]:
        note(u"Nothing to do", u"No cloud matches that choice.")
        script.exit()

    # ---- geometry, read now so the preview can show sizes ---------------------------------------
    view_el = dict((v, doc.GetElement(cloud_el[g[u"views"][v][0]].OwnerViewId)) for v in g[u"order"])

    def scale_of(view):
        try:
            return view.Scale
        except Exception:
            return 1

    wraps = {}
    if mode == u"wrap":
        for v in g[u"order"]:
            view = view_el[v]
            rt, up, vd = view.RightDirection, view.UpDirection, view.ViewDirection
            pts, depth = [], None
            for cid in g[u"views"][v]:
                for crv in cloud_el[cid].GetSketchCurves():
                    for p in crv.Tessellate():
                        pts.append((p.DotProduct(rt), p.DotProduct(up)))
                        if depth is None:
                            depth = p.DotProduct(vd)
            b = R.box(pts, R.pad_ft(scale_of(view)))
            wraps[v] = (b, depth or 0.0, rt, up, vd)

    # ---- 4. preview -------------------------------------------------------------------------------
    def where(v):
        view = view_el[v]
        if isinstance(view, DB.ViewSheet):
            return u"%s  %s" % (view.SheetNumber, name_of(view)), u"drawn on the sheet"
        on = sorted(set(k(x) for cid in g[u"views"][v] for x in cloud_el[cid].GetSheetIds()))
        return name_of(view), (u"on " + u", ".join(sheet_by[s].SheetNumber for s in on if s in sheet_by)) if on \
            else u"on no sheet"

    rows = []
    for v in g[u"order"]:
        n = len(g[u"views"][v])
        title, meta = where(v)
        bits = [meta, u"%d cloud%s from %s" % (n, s_(n), u", ".join(u"Seq %d" % rev_by[r].SequenceNumber
                                                                    for r in g[u"revs"][v]))]
        if mode == u"wrap":
            w, h = R.paper_mm(wraps[v][0], scale_of(view_el[v]))
            bits.append(u"wrap %d × %d mm on paper" % (round(w), round(h)))
        rows.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main"><div class="dt-title">%s'
                    u'</div><div class="dt-meta">%s</div></div><div class="dt-right">%s</div></div>'
                    % (ui.glyph("revisions", accent), ui.esc(title), ui.esc(u" · ".join(bits)), ui.dot("ok")))
    into = u"a new revision" if target == NEW else rv(target)
    issued = target != NEW and rev_by[target].Issued
    n_src = sum(len(x) for x in g[u"views"].values())
    out.print_html(u'<div class="dt-page">%s%s<div class="dt-label">New clouds on %s</div><p class="dt-meta">From: %s. '
                   u'Existing clouds and revisions stay exactly as they are.</p><div class="dt-rows">%s</div>%s</div>' % (
        ui.header(u"Revisions", u"Check before anything changes", u"Nothing is changed until you confirm."),
        ui.stats([(len(g[u"order"]), u"New clouds", None), (n_src, u"Clouds read", None),
                  (len(g[u"per_sheet"]), u"Sheets", None), (1 if issued else 0, u"Issued", "attention" if issued else None)]),
        ui.esc(into), ui.esc(u"; ".join(rv(x) for x in sources)), u"".join(rows),
        ui.footer([u"RevisionCloud.Create", u"RevisionCloud.GetSketchCurves", u"Revision.Create" if target == NEW
                   else u"Revision.Issued"])))

    # ---- 5. confirm -------------------------------------------------------------------------------
    msg = (u"%s %d new cloud%s (%s), on %s. Nothing is deleted or moved: the %d existing cloud%s keep their "
           u"revisions." % (u"Adds", len(g[u"order"]), s_(len(g[u"order"])), makes + u" in each view", into, n_src, s_(n_src)))
    if issued:
        msg += u" %s is issued, so Revit won't take new clouds on it: Poché un-issues it for this and issues it " \
               u"again straight after." % rv(target)
    go = D.choose(u"%s %d cloud%s?" % (verb, n_src, s_(n_src)),
                  [(u"go", verb, u"One undo step")], message=msg, eyebrow=EYE, section=SEC, width=600)
    if go != u"go":
        script.exit()

    # ---- 6. one transaction -----------------------------------------------------------------------
    def comments(cids):
        vals = []
        for cid in cids:
            p = cloud_el[cid].get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
            t = p.AsString() if p is not None and p.HasValue else None
            if t and t not in vals:
                vals.append(t)
        return u"; ".join(vals)

    def finish(new, cids):
        try:
            tid0 = cloud_el[cids[0]].GetTypeId()
            if k(new.GetTypeId()) != k(tid0):
                new.ChangeTypeId(tid0)
        except Exception:
            pass
        c = comments(cids)
        p = new.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if c and p is not None and not p.IsReadOnly:
            p.Set(c)

    def curves(cids):
        lst = List[DB.Curve]()
        for cid in cids:
            for crv in cloud_el[cid].GetSketchCurves():
                lst.Add(crv)
        return lst

    def rect(v):
        b, depth, rt, up, vd = wraps[v]
        pts = [rt.Multiply(u).Add(up.Multiply(w)).Add(vd.Multiply(depth)) for u, w in R.corners(b)]
        lst = List[DB.Curve]()
        for i in range(4):
            lst.Add(DB.Line.CreateBound(pts[i], pts[(i + 1) % 4]))
        return lst

    made, split, failed = 0, [], []
    t = DB.Transaction(doc, u"Poché: " + tool.lower())
    t.Start()
    try:
        if target == NEW:
            rev = DB.Revision.Create(doc)
            rev.Description = u"Combined: " + u", ".join(u"Seq %d" % rev_by[x].SequenceNumber for x in sources)
        else:
            rev = rev_by[target]
            if issued:
                rev.Issued = False
        for v in g[u"order"]:
            cids = g[u"views"][v]
            view = view_el[v]
            try:
                new = DB.RevisionCloud.Create(doc, view, rev.Id, rect(v) if mode == u"wrap" else curves(cids))
                finish(new, cids)
                made += 1
            except Exception as e:
                if mode == u"wrap" or len(cids) == 1:
                    failed.append(u"%s: %s" % (where(v)[0], e))
                    continue
                split.append(where(v)[0])          # Revit refused the joined sketch: one copy per outline
                for cid in cids:
                    try:
                        finish(DB.RevisionCloud.Create(doc, view, rev.Id, curves([cid])), [cid])
                        made += 1
                    except Exception as e2:
                        failed.append(u"%s, cloud %s: %s" % (where(v)[0], cid, e2))
        if issued:
            rev.Issued = True
        if not made:
            raise Exception(u"; ".join(failed) or u"no cloud was made")
        t.Commit()
    except Exception as e:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        note(u"Nothing was changed", u"Revit didn't accept the new clouds.", detail=u"%s" % e)
        script.exit()

    detail = []
    if split:
        detail.append(u"Revit wouldn't join the outlines in %s, so each was copied as its own cloud there."
                      % u", ".join(split))
    if failed:
        detail.append(u"Skipped: " + u"; ".join(failed))
    note(u"Clouds added",
         u"%d new cloud%s on %s. The original clouds and revisions are untouched. Ctrl+Z undoes it all."
         % (made, s_(made), u"Seq %d (new)" % rev.SequenceNumber if target == NEW else rv(target)),
         detail=u"\n".join(detail) or None)
