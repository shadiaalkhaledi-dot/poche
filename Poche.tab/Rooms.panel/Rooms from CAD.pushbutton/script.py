# -*- coding: utf-8 -*-
"""Rooms > Rooms from CAD.

Places Revit rooms where a CAD drawing has its room numbers. The CAD side is
Poché for AutoCAD: POCHEROOMS writes a rooms file (number, name, X, Y, plus two
grid intersections). Here Poché finds the same two grid intersections in Revit
by name, works out the shift, rotation and units, and places each room at its
number's spot: named, numbered, one undo step. Optional room list (Excel/CSV)
picks which rooms and their names; numbers the CAD doesn't have can be picked
by clicking in a plan view.

API used, checked against Revit API 25.5 (dll2llm, 8 Dec 2026):
  Document.Create.NewRoom(Level, UV) .................. creation.md
  Document.GetRoomAtPoint(XYZ) ......................... db-d.md
  SpatialElement.Number / Name / Area .................. db-s.md
  Grid.Curve, Line, Arc ................................ db-g-i.md, db-b-c.md
  Selection.PickPoint(string) .......................... ui-selection.md
  FailureHandlingOptions.SetFailuresPreprocessor, FailuresAccessor.DeleteWarning  db-f.md, db-t.md
"""
__title__ = "Rooms\nfrom CAD"
__doc__ = (u"Places rooms where a CAD drawing has its room numbers, named and numbered. Needs the rooms file from Poché for AutoCAD (POCHEROOMS).\n\nUse when: filling a model with rooms from airport or consultant CAD.\nChanges in the model: adds rooms (after a preview). One undo step; spots that already have a room are skipped.")

import glob
import math
import os

from pyrevit import revit, DB, script, forms
import poche_ui as ui
import poche_dialogs as D
import poche_rooms as R

SEC = "views"   # Blueprint
doc = revit.doc
uidoc = revit.uidoc
out = script.get_output()
accent = ui.setup(out, u"Poché · Rooms from CAD", SEC)
ex = ui.exchange_dir(__file__)


def note(title, msg, detail=None):
    D.notice(title, msg, detail=detail, eyebrow=u"Rooms", section=SEC, ok=u"Close")


def norm(n):
    return (n or u"").replace(u" ", u"").upper()


# ---- 1. the rooms file -----------------------------------------------------------
files = sorted(glob.glob(os.path.join(ex, u"*_poche_rooms.csv")), key=os.path.getmtime, reverse=True) if ex else []
opts = [(f, os.path.basename(f), u"In the exchange folder") for f in files[:4]]
opts.append((u"__pick", u"Pick a rooms file", u"The .csv that POCHEROOMS saved in AutoCAD"))
src = D.choose(u"Rooms from CAD", opts, eyebrow=u"Rooms", section=SEC, width=560,
               message=u"Pick the rooms file from Poché for AutoCAD (command POCHEROOMS).")
if not src:
    script.exit()
if src == u"__pick":
    src = forms.pick_file(files_filter=u"Poché rooms (*.csv)|*.csv", init_dir=ex or u"")
    if not src:
        script.exit()
meta, cad_rows = R.read_rooms_file(src)
if not cad_rows:
    note(u"No rooms in that file", u"It has no room rows.", detail=src)
    script.exit()
# ---- 2. level -----------------------------------------------------------------------
levels = sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level), key=lambda l: l.Elevation)
by_name = dict((l.Name.strip().upper(), l) for l in levels)
level = by_name.get((meta[u"level"] or u"").strip().upper())
if level is None:
    lid = D.pick([(l.Id.ToString(), None, l.Name, None) for l in levels], u"Which level?",
                 message=u"Rooms from %s" % (meta[u"source"] or os.path.basename(src)),
                 eyebrow=u"Rooms", section=SEC, button=u"Use this level", noun=u"levels")
    if not lid:
        script.exit()
    level = [l for l in levels if l.Id.ToString() == lid][0]

# ---- 3. which rooms ---------------------------------------------------------------------
cad_by_num = {}
for r in cad_rows:
    cad_by_num.setdefault(norm(r[u"number"]), r)
how = D.choose(u"Which rooms?", [
    (u"list", u"Load a room list", u"Excel or CSV with number and name (and level): place exactly those"),
    (u"pick", u"Pick from the CAD rooms", u"%d room numbers found in %s" % (len(cad_by_num), meta[u"source"] or u"the file")),
], eyebrow=u"Rooms", section=SEC, width=560,
    message=u"Level: %s" % level.Name)
if not how:
    script.exit()
wanted = []    # (number, name)
if how == u"list":
    lp = forms.pick_file(files_filter=u"Room list (*.xlsx;*.csv)|*.xlsx;*.csv", init_dir=ex or u"")
    if not lp:
        script.exit()
    for num, name, lvl in R.read_room_list(lp):
        if not lvl or lvl.strip().upper() == level.Name.strip().upper() or norm(lvl) in norm(level.Name):
            wanted.append((num, name))
else:
    keys = D.pick([(k, None, r[u"number"], r[u"name"] or None) for k, r in sorted(cad_by_num.items())],
                  u"Which rooms?", multiselect=True, button=u"Use these rooms", noun=u"rooms",
                  eyebrow=u"Rooms", section=SEC)
    if not keys:
        script.exit()
    wanted = [(cad_by_num[k][u"number"], cad_by_num[k][u"name"]) for k in keys]
if not wanted:
    note(u"No rooms for this level", u"The list has no rooms on %s." % level.Name)
    script.exit()

# ---- 4. line up CAD with Revit ------------------------------------------------------
#   a) two named grid intersections from POCHEROOMS (shift + rotation + units), or
#   b) a linked DWG: its placement in Revit (ImportInstance.GetTotalTransform) + drawing units
grids = dict((g.Name.strip().upper(), g) for g in DB.FilteredElementCollector(doc).OfClass(DB.Grid))


def grid_geom(g):
    c = g.Curve
    mid = c.Evaluate(0.5, True)
    if isinstance(c, DB.Arc):
        return ("arc", (c.Center.X, c.Center.Y), c.Radius), (mid.X, mid.Y)
    p0, p1 = c.GetEndPoint(0), c.GetEndPoint(1)
    return ("line", (p0.X, p0.Y), (p1.X - p0.X, p1.Y - p0.Y)), (mid.X, mid.Y)


def find_grid(name):
    g = grids.get(name.strip().upper())
    if g is None:
        picked = D.pick(sorted(grids.keys()), u"Which Revit grid is “%s”?" % name, eyebrow=u"Rooms",
                        section=SEC, button=u"Use this grid", noun=u"grids",
                        message=u"The CAD calls a grid “%s”; this model has no grid by that name." % name)
        g = grids.get(picked) if picked else None
    return g


class LinkFit(object):
    """CAD point -> Revit point through a linked DWG's placement."""
    def __init__(self, inst, feet_per_unit):
        self.t, self.k = inst.GetTotalTransform(), feet_per_unit
        bx = self.t.BasisX
        self.rotation_deg = math.degrees(math.atan2(bx.Y, bx.X))

    def apply(self, x, y):
        p = self.t.OfPoint(DB.XYZ(x * self.k, y * self.k, 0))
        return p.X, p.Y


sim, scale_msg = None, u""
if len(meta[u"refs"]) >= 2:
    pairs = []
    for label, cx, cy in meta[u"refs"][:2]:
        names = R.split_grid_names(label)
        if not names:
            note(u"Grid names not understood", u"Write them like A/86 in POCHEROOMS.", detail=label)
            script.exit()
        g1, g2 = find_grid(names[0]), find_grid(names[1])
        if g1 is None or g2 is None:
            script.exit()
        (geo1, mid1), (geo2, mid2) = grid_geom(g1), grid_geom(g2)
        near = mid1 if geo1[0] == "line" else mid2
        p = R.grid_point(geo1, geo2, near=near)
        if p is None:
            note(u"Those grids do not cross", u"Grids %s and %s never meet in Revit." % names)
            script.exit()
        pairs.append(((cx, cy), p))
    sim = R.fit(pairs)
    ok, scale_msg = R.check_scale(sim, meta[u"units"])
    if not ok and not D.confirm(u"The scale looks wrong", scale_msg, yes=u"Place anyway", eyebrow=u"Rooms",
                                section=SEC):
        script.exit()
else:
    ways = [(u"rooms", u"Click 3 room numbers on the CAD", u"Most reliable: works with any link position, rotation or mirroring"),
            (u"link", u"Click the linked CAD in this view", u"Its position in Revit lines everything up, rotation included"),
            (u"origin", u"Click where the CAD's 0,0 is", u"In this plan view; then the CAD's rotation (usually 0)")]
    way = D.choose(u"Line up the CAD with Revit", ways, eyebrow=u"Rooms", section=SEC, width=540,
                   message=u"Link the DWG in this view first (Insert > Link CAD, units Millimeter) and line it up "
                           u"with your plan. Then click it.")
    if not way:
        script.exit()
    k = R.UNIT_FT.get(meta[u"units"], 1.0 / 304.8)
    if way == u"rooms":
        cand = [(r[u"number"], r[u"x"], r[u"y"]) for r in (cad_by_num.get(norm(n)) for n, _ in wanted) if r]
        if len(cand) < 3:
            cand = [(r[u"number"], r[u"x"], r[u"y"]) for r in cad_rows]
        three = R.spread_three(cand)
        pairs = []
        for n, (num, cx, cy) in enumerate(three, 1):
            go_ = D.choose(u"Click %s on the CAD" % num,
                           [(u"click", u"Click on the room number %s" % num, u"Right on the text, in the linked CAD")],
                           message=u"Point %d of 3. Poch\u00e9 lines up the CAD from three room numbers far apart." % n,
                           eyebrow=u"Rooms", section=SEC, width=460)
            if go_ != u"click":
                script.exit()
            try:
                q = uidoc.Selection.PickPoint(u"Click on the room number %s (%d of 3) \u00b7 Esc cancels" % (num, n))
            except Exception:
                script.exit()
            pairs.append(((cx, cy), (q.X, q.Y)))
        try:
            sim = R.fit_affine(pairs)
        except ValueError as e:
            note(u"Pick rooms spread apart", u"%s" % e)
            script.exit()
        err = abs(sim.scale - k) / k
        scale_msg = u"Lined up from 3 room numbers: rotation %.2f\u00b0%s, scale off by %.1f%%." % (
            sim.rotation_deg, u", mirrored" if sim.mirrored else u"", err * 100)
        if err > 0.05 and not D.confirm(u"The clicks don't fit", scale_msg + u" A click may have landed on the "
                                        u"wrong number.", yes=u"Place anyway", eyebrow=u"Rooms", section=SEC):
            script.exit()
    elif way == u"origin":
        try:
            o = uidoc.Selection.PickPoint(u"Click where the CAD drawing's 0,0 is (Esc cancels)")
        except Exception:
            script.exit()
        ang = D.ask_text(u"CAD rotation", u"Angle of the CAD's X axis in this view, degrees (counter-clockwise)",
                         default=u"0", button=u"Use this angle", eyebrow=u"Rooms", section=SEC)
        if ang is None:
            script.exit()
        try:
            a_rad = math.radians(float(ang))
        except ValueError:
            note(u"Not a number", u"Type the angle in degrees, e.g. 0 or 12.5.", detail=ang)
            script.exit()
        sim = R.Similarity(complex(math.cos(a_rad), math.sin(a_rad)) * k, complex(o.X, o.Y))
        scale_msg = u"Lined up from the clicked 0,0 at %.3f\u00b0 (%s)." % (
            float(ang), R.UNIT_NAME.get(meta[u"units"], u"mm"))
    else:
        from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType

        class CadOnly(ISelectionFilter):
            def AllowElement(self, e):
                return isinstance(e, DB.ImportInstance)

            def AllowReference(self, ref, pos):
                return False
        try:
            ref = uidoc.Selection.PickObject(ObjectType.Element, CadOnly(),
                                             u"Click the linked CAD drawing (Esc cancels)")
        except Exception:
            script.exit()
        inst = doc.GetElement(ref.ElementId)
        sim = LinkFit(inst, k)
        bb = inst.get_BoundingBox(doc.ActiveView) or inst.get_BoundingBox(None)
        inside = 0
        for r in cad_rows:
            x, y = sim.apply(r[u"x"], r[u"y"])
            if bb is not None and bb.Min.X - 1 <= x <= bb.Max.X + 1 and bb.Min.Y - 1 <= y <= bb.Max.Y + 1:
                inside += 1
        scale_msg = u"Lined up through the link %s (%s): %d of %d room numbers fall inside it." % (
            inst.Category.Name, R.UNIT_NAME.get(meta[u"units"], u"mm"), inside, len(cad_rows))
        if inside < 0.8 * len(cad_rows) and not D.confirm(
                u"The positions don't fit the link", scale_msg + u" The file may belong to another drawing, "
                u"or its units differ.", yes=u"Place anyway", eyebrow=u"Rooms", section=SEC):
            script.exit()

# ---- 5. positions: from CAD, or picked ----------------------------------------------------
items = []
for num, name in wanted:
    r = cad_by_num.get(norm(num))
    it = {u"number": num, u"name": name or (r[u"name"] if r else u""), u"xy": None, u"how": u""}
    if r:
        it[u"xy"] = sim.apply(r[u"x"], r[u"y"])
        it[u"how"] = u"CAD"
    items.append(it)
missing = [it for it in items if it[u"xy"] is None]
if missing:
    av = doc.ActiveView
    on_level = isinstance(av, DB.ViewPlan) and av.GenLevel is not None and av.GenLevel.Id == level.Id
    msg = u"Not in the CAD: %s." % u", ".join(it[u"number"] for it in missing)
    choice = D.choose(u"%d room%s to place by hand" % (len(missing), u"" if len(missing) == 1 else u"s"),
                      ([(u"pick", u"Click their spots now", u"One click inside each room, in this plan view")]
                       if on_level else []) + [(u"skip", u"Skip them", u"Place only the rooms the CAD has")],
                      message=msg + (u"" if on_level else u" Open a %s floor plan to click spots." % level.Name),
                      eyebrow=u"Rooms", section=SEC, width=540)
    if not choice:
        script.exit()
    if choice == u"pick":
        for n, it in enumerate(missing, 1):
            label = u"%s \u00b7 %s" % (it[u"number"], it[u"name"] or u"room")
            nxt = D.choose(u"Next: %s" % label, [(u"click", u"Click inside it", u"In the plan view, one click"),
                                                (u"skip", u"Skip this one", None)],
                           message=u"Room %d of %d to place by hand." % (n, len(missing)),
                           eyebrow=u"Rooms", section=SEC, width=460)
            if nxt is None:
                break
            if nxt == u"skip":
                it[u"how"] = u"skipped"
                continue
            try:
                p = uidoc.Selection.PickPoint(u"Click inside %s (%d of %d) \u00b7 Esc skips it" % (label, n, len(missing)))
                it[u"xy"], it[u"how"] = (p.X, p.Y), u"picked"
            except Exception:
                it[u"how"] = u"skipped"

# ---- 5b. boundaries from the CAD (optional) ------------------------------------------------
import poche_bounds as B
BOUND_RADIUS_FT = 20.0      # CAD wall lines within ~6 m of each room
bound_segs, n_bridges = [], 0
placeable = [it for it in items if it[u"xy"] is not None]
if placeable:
    want_b = D.choose(u"Room boundaries from the CAD?", [
        (u"yes", u"Add separation lines from the CAD walls", u"Around these rooms only, so they enclose even where the "
                                                              u"model has no walls. Rooms > Remove Boundaries takes them out."),
        (u"no", u"No, use the model's walls", None)],
        eyebrow=u"Rooms", section=SEC, width=540, message=u"Lines are traced from the linked CAD and marked as Poch\u00e9's.")
    if want_b is None:
        script.exit()
    if want_b == u"yes":
        cad_inst = globals().get("inst") if globals().get("way") == u"link" else None
        if cad_inst is None:
            from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType

            class CadOnly2(ISelectionFilter):
                def AllowElement(self, e):
                    return isinstance(e, DB.ImportInstance)

                def AllowReference(self, ref, pos):
                    return False
            try:
                ref2 = uidoc.Selection.PickObject(ObjectType.Element, CadOnly2(),
                                                  u"Click the linked CAD to trace walls from (Esc skips boundaries)")
                cad_inst = doc.GetElement(ref2.ElementId)
            except Exception:
                cad_inst = None
        if cad_inst is not None:
            curves = B.cad_curves(doc, cad_inst, doc.ActiveView)
            pts = [it[u"xy"] for it in placeable]
            local = [(lay, g) for lay, g in curves if B.near([(lay, g)], pts, BOUND_RADIUS_FT)]
            counts = B.layer_counts(local)
            if counts:
                pre = [lay for lay, n in counts if u"WALL" in lay.upper()]
                layers = D.pick([(lay, None, lay, u"%d lines" % n) for lay, n in counts],
                                u"Which CAD layers are walls?", multiselect=True, preselect=pre,
                                message=u"Layers with lines near these rooms. Wall layers are ticked.",
                                button=u"Trace these layers", noun=u"layers", eyebrow=u"Rooms", section=SEC)
                if layers:
                    keep = set(layers)
                    bound_segs = B.near([(lay, g) for lay, g in local if lay in keep], pts, BOUND_RADIUS_FT)
                    # close door openings and small breaks so rooms don't leak into corridors
                    bound_segs, n_bridges = B.with_bridges(bound_segs, max_gap_ft=6.0)

# ---- 6. preview -------------------------------------------------------------------------
z = level.Elevation + 1.0
for it in items:
    if it[u"xy"] is None:
        it[u"status"] = u"skip"
        continue
    ex_room = doc.GetRoomAtPoint(DB.XYZ(it[u"xy"][0], it[u"xy"][1], z))
    if ex_room is not None:
        it[u"status"], it[u"existing"] = u"exists", u"%s %s" % (ex_room.Number, ex_room.get_Parameter(
            DB.BuiltInParameter.ROOM_NAME).AsString() or u"")
    else:
        it[u"status"] = u"new"
new = [it for it in items if it[u"status"] == u"new"]
# rooms from an earlier run with the same number that are not enclosed (or not placed) get replaced
by_number = {}
for r_ in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
    by_number.setdefault(norm(r_.Number), []).append(r_)
for it in new:
    it[u"old"] = [r_ for r_ in by_number.get(norm(it[u"number"]), []) if r_.Location is None or r_.Area <= 0]
replaced = sum(len(it[u"old"]) for it in new)
exists = [it for it in items if it[u"status"] == u"exists"]


def render(title, sub):
    try:
        out.clear()
        ui.setup(out, u"Poché · Rooms from CAD", SEC)
    except Exception:
        pass
    rows = []
    for it in items:
        st = it.get(u"result") or it[u"status"]
        dot = {u"new": "ok", u"placed": "ok", u"exists": "attention", u"not enclosed": "attention",
               u"skip": "none", u"failed": "blocked"}.get(st, "none")
        word = {u"new": u"Will be placed", u"exists": u"Has a room: " + it.get(u"existing", u""),
                u"skip": u"No position"}.get(st, st.capitalize())
        meta_ = [it[u"how"] or u"no position"]
        if it[u"xy"]:
            meta_.append(u"X %.2f  Y %.2f ft" % it[u"xy"])
        rows.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main">'
                    u'<div class="dt-title">%s</div><div class="dt-meta">%s</div></div>'
                    u'<div class="dt-right">%s%s</div></div>'
                    % (ui.glyph("sheet", accent), ui.esc(u"%s  %s" % (it[u"number"], it[u"name"])),
                       ui.esc(u" · ".join(meta_)), ui.dot(dot), ui.esc(word)))
    out.print_html(u'<div class="dt-page">%s%s<div class="dt-label">Rooms on %s</div><div class="dt-rows">%s</div>'
                   u'<div class="dt-card"><div class="dt-pre">%s\nRotation %.3f° · file %s</div></div>%s</div>'
                   % (ui.header(u"Rooms", title, sub),
                      ui.stats([(len(new), u"To place", None), (len(exists), u"Already a room", None),
                                (len(items) - len(new) - len(exists), u"No position", None)]),
                      ui.esc(level.Name), u"".join(rows), ui.esc(scale_msg), sim.rotation_deg, ui.esc(src),
                      ui.footer([u"NewRoom", u"GetRoomAtPoint", u"Grid.Curve"])))


render(u"Check before anything changes", u"Nothing is placed until you confirm.")
if not new:
    note(u"Nothing to place", u"Every room already has a room at its spot, or has no position.")
    script.exit()
go = D.choose(u"Place %d room%s on %s?" % (len(new), u"" if len(new) == 1 else u"s", level.Name), [
    (u"go", u"Place them", u"Named and numbered. One undo step."),
], message=u"%d already have a room at their spot and are skipped.%s The full list is in the Poché window."
           % (len(exists), (u" %d unenclosed room%s from an earlier run with the same number will be replaced."
                            % (replaced, u"" if replaced == 1 else u"s")) if replaced else u""),
           eyebrow=u"Rooms", section=SEC, width=520)
if go != u"go":
    script.exit()


# ---- 7. place -------------------------------------------------------------------------------
class QuietWarnings(DB.IFailuresPreprocessor):
    """Revit's room warnings (not enclosed, same number) go to Poché's report, not pop-ups."""
    def __init__(self):
        self.seen = []

    def PreprocessFailures(self, fa):
        for f in fa.GetFailureMessages():
            if f.GetSeverity() == DB.FailureSeverity.Warning:
                self.seen.append(f.GetDescriptionText())
                fa.DeleteWarning(f)
        return DB.FailureProcessingResult.Continue


quiet = QuietWarnings()
t = DB.Transaction(doc, u"Poché: rooms from CAD")
opts_ = t.GetFailureHandlingOptions()
opts_.SetFailuresPreprocessor(quiet)
t.SetFailureHandlingOptions(opts_)
t.Start()
try:
    from System.Collections.Generic import List
    olds = List[DB.ElementId]()
    for it in new:
        for r_ in it[u"old"]:
            olds.Add(r_.Id)
    if olds.Count:
        doc.Delete(olds)
    n_bounds = B.make_lines(doc, doc.ActiveView, level, bound_segs) if bound_segs else 0
    if bound_segs:
        doc.Regenerate()
    for it in new:
        room = doc.Create.NewRoom(level, DB.UV(it[u"xy"][0], it[u"xy"][1]))
        if room is None:
            it[u"result"] = u"failed"
            continue
        room.Number = it[u"number"]
        if it[u"name"]:
            room.Name = it[u"name"]
        it[u"room"] = room
    doc.Regenerate()
    for it in new:
        if it.get(u"room") is not None:
            it[u"result"] = u"placed" if it[u"room"].Area > 0 else u"not enclosed"
    if t.Commit() != DB.TransactionStatus.Committed:
        raise Exception(u"Revit did not commit the rooms")
except Exception as e:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    note(u"Nothing was changed", u"Revit did not accept the rooms.", detail=u"%s" % e)
    script.exit()

placed = len([it for it in new if it.get(u"result") == u"placed"])
loose = [it[u"number"] for it in new if it.get(u"result") == u"not enclosed"]
made = placed + len(loose)
render(u"Rooms placed", u"%d placed on %s (%d enclosed)%s. Ctrl+Z undoes all of them." % (
    made, level.Name, placed, u", %d boundary lines from the CAD (%d closing door openings and gaps)" % (n_bounds, n_bridges)
    if n_bounds else u""))
D.notice(u"%d room%s placed%s" % (made, u"" if made == 1 else u"s",
                                  u", %d not enclosed yet" % len(loose) if loose else u""),
         (u"Not enclosed (no walls or separation lines around them yet): %s. Run Rooms > Check Rooms to see why."
          % u", ".join(loose)) if loose else u"Every room is enclosed. Ctrl+Z undoes them all.",
         detail=u"\n".join(sorted(set(quiet.seen)))[:900] if quiet.seen else None,
         eyebrow=u"Rooms", section=SEC, ok=u"Done")

# ---- 8. tags (optional) ---------------------------------------------------------------------
av = doc.ActiveView
done_rooms = [it[u"room"] for it in new if it.get(u"room") is not None]
if done_rooms and isinstance(av, DB.ViewPlan) and av.GenLevel is not None and av.GenLevel.Id == level.Id:
    import poche_tags as TG
    if D.choose(u"Tag them in this view?", [(u"tag", u"Tag the %d new rooms" % len(done_rooms),
                                               u"Default room tag, at each room's point. One undo step.")],
                message=u"In %s. For another tag type, use Rooms > Tag Rooms." % av.Name,
                eyebrow=u"Rooms", section=SEC, width=480) == u"tag":
        t2 = DB.Transaction(doc, u"Poch\u00e9: tag rooms")
        t2.Start()
        try:
            made, skipped = TG.tag(doc, av, done_rooms, TG.default_tag_type(doc))
            t2.Commit()
        except Exception as e:
            if t2.HasStarted() and not t2.HasEnded():
                t2.RollBack()
            note(u"Tags were not added", u"Revit did not accept the tags.", detail=u"%s" % e)
