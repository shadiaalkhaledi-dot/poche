# -*- coding: utf-8 -*-
"""Sheets > Rename Views.

Renames every view placed on a sheet to  <prefix> - <current name>, with one prefix per
sheet collection, typed in a table. Before renaming, the view's current name goes into
Title on Sheet if Title on Sheet is empty, so the sheets print exactly as before. A Title
on Sheet that is already filled in is never overwritten.

Skipped: legends (one legend sits on many sheets, in many collections), schedules (not
viewports), views whose name already starts with their prefix, and collections left
without a prefix. Prefixes are remembered per model, and a rerun with a new prefix
replaces the old one instead of stacking them.

API used, checked against Revit API 25.5 (dll2llm, 9 Dec 2026):
  ViewSheet.GetAllViewports(), Viewport.ViewId ............. db-u-v.md
  ViewSheet.SheetCollectionId, SheetCollection ............. db-u-v.md, db-s.md
  BuiltInParameter.VIEW_DESCRIPTION (Title on Sheet) ....... db-b-c.md
  View.Name (set), View.ViewType, ViewType.Legend .......... db-u-v.md
"""
__title__ = "Rename\nViews"
__doc__ = (u"Renames the views on your sheets so each collection's views carry its package tag, in the form the "
           u"project already uses (CD_TP2_<name> or TP2 - <name>), with one tag per sheet collection typed in a table. Each view's current name is copied into Title on Sheet first "
           u"(only where Title on Sheet is empty), so the sheets print exactly as before.\n\n"
           u"Use when: tidying the Project Browser so views sort by package, before an issue or a handover.\n"
           u"Changes in the model: view names, and Title on Sheet where it was empty. One undo step, after a preview.")

from poche_names import name_of
import json

from pyrevit import revit, DB, script
import poche_ui as ui
import poche_dialogs as D
import poche_sheets as SH
import poche_viewnames as VN

SEC = "sheets"
doc = revit.doc
out = script.get_output()
accent = ui.setup(out, u"Poché · Rename Views", SEC)


def note(title, msg, detail=None):
    D.notice(title, msg, detail=detail, eyebrow=u"Rename Views", section=SEC)


def title_param(view):
    return view.get_Parameter(DB.BuiltInParameter.VIEW_DESCRIPTION)


# ---- 1. views on sheets, by sheet collection ----------------------------------------------
items, seen, legends = [], set(), 0
sheet_count = {}
for sh in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
    if sh.IsPlaceholder:
        continue
    col = SH.collection_name(doc, sh) or VN.NO_COLLECTION
    sheet_count[col] = sheet_count.get(col, 0) + 1
    for vp_id in sh.GetAllViewports():
        vp = doc.GetElement(vp_id)
        v = doc.GetElement(vp.ViewId) if vp is not None else None
        if v is None or v.Id.ToString() in seen:
            continue
        if v.ViewType == DB.ViewType.Legend:
            legends += 1
            continue
        seen.add(v.Id.ToString())
        tp = title_param(v)
        items.append({u"id": v.Id, u"name": name_of(v), u"collection": col,
                      u"title": (tp.AsString() or u"") if tp is not None else u"", u"sheet": sh.SheetNumber})
if not items:
    note(u"No views on sheets", u"This model has no views placed on sheets (legends and schedules aside).")
    script.exit()

cols = sorted(set(it[u"collection"] for it in items), key=lambda c: (c == VN.NO_COLLECTION, c.upper()))
per_col = dict((c, [it for it in items if it[u"collection"] == c]) for c in cols)

# ---- 2. prefixes: remembered for this model, else the naming system's code ------------------
cfg = script.get_config()
model_key = doc.Title
try:
    memory = json.loads(cfg.get_option("rename_views_prefixes", "{}"))
except Exception:
    memory = {}
remembered = memory.get(model_key, {})
try:
    import poche_schedule
    import poche_naming as N
    system = poche_schedule.current_system(doc)[0]
except Exception:
    system, N = None, None


# the project's own naming form, read from every view on its sheets; each collection keeps its own when it has one
project_style = VN.detect_style([it[u"name"] for it in items])
styles = dict((c, VN.pick_style([it[u"name"] for it in per_col[c]], project_style)) for c in cols)


def suggest(col):
    """Pre-filled only when there's a reason: last time's prefix, the tag the views already carry, or the
    naming system's code. Otherwise empty, and an empty box leaves the collection alone."""
    if remembered.get(col):
        return remembered[col]
    seen = VN.detect_prefix([it[u"name"] for it in per_col[col]])
    if seen:
        return seen
    if system and N and col != VN.NO_COLLECTION:
        c, why = N.resolve_code(system, u"", {}, {col: 1})
        if c and why.startswith(u"sheet collection"):
            return c.get(u"code") or u""
    return u""


def sample(col, prefix):
    """A view this prefix would actually change, else the first one."""
    p, _bad = VN.clean_prefix(prefix)
    for it in per_col[col]:
        if p and VN.compose(styles[col], p, it[u"name"]).upper() != it[u"name"].strip().upper():
            return it[u"name"]
    return per_col[col][0][u"name"]


def live(col, typed):
    """The grey line under each box: what this prefix will do to this collection."""
    names = [it[u"name"] for it in per_col[col]]
    p, _bad = VN.clean_prefix(typed)
    if not p:
        return u"Skipped: left as it is"
    todo, have = VN.tally(names, p, styles[col])
    form = VN.style_text(styles[col]).replace(u"<package>", p)
    if not todo:
        return u"%s · all %d already in this form" % (form, have)
    return u"%s · %d to rename%s · e.g. %s" % (form, todo, (u", %d already right" % have) if have else u"",
                                            VN.compose(styles[col], p, sample(col, typed)))


rows = [(c, c, u"%d sheet%s · %d view%s" % (sheet_count.get(c, 0), u"" if sheet_count.get(c, 0) == 1 else u"s",
                                          len(per_col[c]), u"" if len(per_col[c]) == 1 else u"s"), suggest(c))
        for c in cols]
got = D.fill_in(rows, u"Prefix for each sheet collection",
                message=u"Names follow the form this project already uses (%s on %d of %d views); a collection with "
                        u"its own clear form keeps it. Empty = skip that collection. Each current name goes into "
                        u"Title on Sheet first (where it's empty), so the sheets don't change."
                        % (VN.style_text(project_style), project_style[u"count"], project_style[u"of"]),
                button=u"Preview", column=u"Prefix",
                example=live,
                eyebrow=u"Rename Views", section=SEC)
if got is None:
    script.exit()
prefixes, removed = {}, set()
for c, t in got.items():
    p, bad = VN.clean_prefix(t)
    prefixes[c] = p
    removed |= set(bad)
if not any(prefixes.values()):
    note(u"Nothing to rename", u"Every prefix was left empty.")
    script.exit()

# ---- 3. plan ----------------------------------------------------------------------------------
ids = set(it[u"id"].ToString() for it in items)
others = [name_of(v) for v in DB.FilteredElementCollector(doc).OfClass(DB.View) if v.Id.ToString() not in ids]
old = dict((c, [remembered[c]]) for c in remembered if remembered.get(c))
plan = VN.plan(items, prefixes, old, others, style=styles)
ren = [r for r in plan if r[u"status"] == u"rename"]
titles = [r for r in ren if r[u"set_title"]]


def render(head, sub, done=False):
    try:
        out.clear()
        ui.setup(out, u"Poché · Rename Views", SEC)
    except Exception:
        pass
    blocks = []
    for c in cols:
        rs = [r for r in plan if r[u"collection"] == c]
        lines = []
        for r in rs:
            st = r.get(u"result") or r[u"status"]
            dot = {u"rename": "ok", u"renamed": "ok", u"already": "none", u"skip": "none",
                   u"failed": "blocked"}.get(st, "none")
            if r[u"new"]:
                main = u"%s  →  %s" % (r[u"name"], r[u"new"])
                ttl = (u"Title on Sheet: “%s”" % r[u"set_title"]) if r[u"set_title"] else \
                    (u"Title on Sheet kept: “%s”" % r[u"title"])
            else:
                main, ttl = r[u"name"], r[u"note"]
            meta = u" · ".join(x for x in (u"on " + r[u"sheet"], ttl, r[u"note"] if r[u"new"] else u"") if x)
            lines.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main">'
                         u'<div class="dt-title">%s</div><div class="dt-meta">%s</div></div>'
                         u'<div class="dt-right">%s</div></div>'
                         % (ui.glyph("rename", accent), ui.esc(main), ui.esc(meta), ui.dot(dot)))
        p = prefixes.get(c) or u"no prefix"
        blocks.append(u'<div class="dt-label">%s · %s</div><div class="dt-rows">%s</div>'
                      % (ui.esc(c), ui.esc(p), u"".join(lines)))
    out.print_html(u'<div class="dt-page">%s%s%s%s</div>'
                   % (ui.header(u"Sheets", head, sub),
                      ui.stats([(len([r for r in ren if r.get(u"result") == u"renamed"]) if done else len(ren),
                                 u"Renamed" if done else u"To rename", None),
                                (len(titles), u"Titles filled in", None),
                                (len(plan) - len(ren), u"Left alone", None)]),
                      u"".join(blocks),
                      ui.footer([u"ViewSheet.GetAllViewports", u"VIEW_DESCRIPTION", u"View.Name"])))


render(u"Check before anything changes", u"Nothing is renamed until you confirm.")
if not ren:
    note(u"Nothing to rename", u"Every view already starts with its prefix, or its collection has no prefix.")
    script.exit()
msg = u"%d get their current name as Title on Sheet first; %d keep the Title on Sheet they have." % (
    len(titles), len(ren) - len(titles))
if removed:
    msg += u" Removed from prefixes (Revit refuses them in names): %s" % u" ".join(sorted(removed))
if legends:
    msg += u" Legends are left alone."
if not D.confirm(u"Rename %d view%s?" % (len(ren), u"" if len(ren) == 1 else u"s"), msg,
                 yes=u"Rename them", eyebrow=u"Rename Views", section=SEC, width=540):
    script.exit()

# ---- 4. title first, then the name ------------------------------------------------------------
fails = []
t = DB.Transaction(doc, u"Poché: rename views")
t.Start()
try:
    for r in ren:
        v = doc.GetElement(r[u"id"])
        try:
            if r[u"set_title"]:
                tp = title_param(v)
                if tp is None or tp.IsReadOnly:
                    # no title to hold the old name: renaming would change the sheet, so leave it
                    r[u"result"] = u"failed"
                    fails.append(u"%s: Title on Sheet can't be set, left as it is" % r[u"name"])
                    continue
                if not (tp.AsString() or u"").strip():
                    tp.Set(r[u"set_title"])
            v.Name = r[u"new"]
            r[u"result"] = u"renamed"
        except Exception as e:
            r[u"result"] = u"failed"
            fails.append(u"%s: %s" % (r[u"name"], e))
    t.Commit()
except Exception as e:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    note(u"Nothing was changed", u"Revit did not accept the new names.", detail=u"%s" % e)
    script.exit()

# remember this model's prefixes for next time
memory[model_key] = dict((c, p) for c, p in prefixes.items() if p)
try:
    cfg.set_option("rename_views_prefixes", json.dumps(memory))
    script.save_config()
except Exception:
    pass

done = len([r for r in ren if r.get(u"result") == u"renamed"])
render(u"Views renamed", u"%d renamed. Ctrl+Z undoes all of them." % done, done=True)
D.notice(u"%d view%s renamed" % (done, u"" if done == 1 else u"s"),
         u"Titles on sheets are unchanged. Ctrl+Z undoes it all." if not fails else
         u"%d could not be renamed; see below." % len(fails),
         detail=u"\n".join(fails)[:900] if fails else None, eyebrow=u"Rename Views", section=SEC)
