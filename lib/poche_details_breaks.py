# -*- coding: utf-8 -*-
"""Break lines at the cut ends of the details on a sheet. The ends come from the detail file (poche_details.breaks).

The family is the project's own: the one that a person placed on one of these ends, or else picked. How it works is learned in the model: one is placed, each of its
lengths is changed in turn, and the lines and the box that Revit gives show what each length does. Then that one is taken back.
What is placed is sized from that, measured, and turned so that it hides outwards. A length that sits on the type is set on a
type of our own, never on one that others use. When a family can't be sized right, Poché draws the line itself: detail lines on
a masking region. A break line that is there and hides the whole end is left alone, and so is a masking or filled region. One
that is too short, or ends too soon, is sized, turned and moved: no second one is put beside it.
Revit may give no lines for a detail item. Then its box alone tells how far it runs and hides, and how high its zigzag is.

API (Revit API 25.5):
  Family.FamilyPlacementType, ItemFactoryBase.NewFamilyInstance(XYZ or Line, FamilySymbol, View), NewDetailCurve ... db-f.md, db-i.md
  Element.Geometry(Options with View), GeometryInstance.GetInstanceGeometry, Element.BoundingBox(View) ............. db-e.md, db-g-i.md
  Parameter.StorageType / IsReadOnly / Set, Definition.GetDataType, SpecTypeId.Length, ElementType.Duplicate ........ db-p.md, db-d.md
  ElementTransformUtils.MoveElement / RotateElement, DetailElementOrderUtils.BringToFront ........................... db-e.md, db-d.md
  FilledRegion.CreateMaskingRegion(doc, view, loops) / GetValidLineStyleIdsForFilledRegion / SetLineStyleId / GetBoundaries . db-f.md
  Category.GetCategory / GetGraphicsStyle, CurveLoop.Append, Document.EditFamily / Close(false) .................... db-b-c.md, db-d.md
"""
import math

from System.Collections.Generic import List
from pyrevit import DB

import poche_details as P
import poche_details_revit as R

MM = R.MM
DRAWN = u"drawn"
JAG = 5.0                                                            # paper mm: how high the zigzag is, in every detail
JAG_FROM, JAG_TO = 2.5, 9.0                                          # and what still looks right when a family can't change it
MOST = 14                                                            # lengths to try, at most


class NoFit(Exception):
    """this family can't be sized for this end. Its text says why."""


# ---- what a break line looks like: numbers only -------------------------------------------------
class Shape(object):
    """from its lines [(x1, y1, x2, y2)] and its box (left, right, bottom, top), in mm from where it was placed: a and b, how far it
    runs to both sides of its zigzag; jw and jh, the zigzag's width and height; up and down, how far its box goes from the line."""
    def __init__(self, lines, box):
        if not lines:                                                # what sticks out on the side without the mask is half the zigzag
            half = max(0.0, min(-box[2], box[3]))
            self.left, self.right, self.base, self.middle = box[0], box[1], 0.0, 0.0
            self.jw, self.jh, self.a, self.b = 0.0, 2 * half, -box[0], box[1]
            self.up, self.down = max(0.0, box[3]), max(0.0, -box[2])
            return
        xs = [x for s in lines for x in (s[0], s[2])]
        self.left, self.right = min(xs), max(xs)
        wide = max(self.right - self.left, 0.001)

        def edge(s):                                                 # the outline of a mask: a whole side of it
            flat, upright = abs(s[1] - s[3]) < 0.01, abs(s[0] - s[2]) < 0.01
            return flat and abs(s[0] - s[2]) > 0.95 * wide or \
                upright and min(abs(s[0] - self.left), abs(s[0] - self.right)) < 0.01
        kept = [s for s in lines if not edge(s)] or lines
        flats = [s for s in kept if abs(s[1] - s[3]) < 0.01]
        self.base = min(flats, key=lambda s: min(s[0], s[2]))[1] if flats else kept[0][1]
        jag = [s for s in kept if max(abs(s[1] - self.base), abs(s[3] - self.base)) > 0.05]
        jx = [x for s in jag for x in (s[0], s[2])] or [(self.left + self.right) / 2.0]
        ys = [y for s in jag for y in (s[1], s[3])] or [self.base]
        self.jw, self.jh, self.middle = max(jx) - min(jx), max(ys) - min(ys), (max(jx) + min(jx)) / 2.0
        self.a, self.b = self.middle - self.left, self.right - self.middle
        self.up, self.down = max(0.0, box[3] - self.base), max(0.0, self.base - box[2])

    def values(self, up):
        """[zigzag height, zigzag width, one side, the other side, how deep it hides]"""
        return [self.jh, self.jw, self.a, self.b, self.up if up else self.down]


def solve(now, want, moves, start):
    """the lengths that bring a shape from now to want: {length: value}. moves: {length: what each of the values does when it grows
    by 1}. start: {length: value}. Every length is used for one thing, and the whole width is put right last."""
    now, out, used = list(now), {}, set()

    def turn(name, by):
        value = out.get(name, start[name]) + by
        if value <= 0:
            return False
        out[name] = value
        for i, m in enumerate(moves[name]):
            now[i] += m * by
        return True
    for i, to in enumerate(want):
        names = [n for n in sorted(moves) if n not in used and abs(moves[n][i]) > 0.05]
        if to is None or abs(now[i] - to) < 0.05 or not names:
            continue
        name = max(names, key=lambda n: abs(moves[n][i]) - sum(abs(m) for k, m in enumerate(moves[n]) if k != i) / 10.0)
        if turn(name, (to - now[i]) / moves[name][i]):
            used.add(name)
    off, whole = want[2] + want[3] - now[2] - now[3], lambda n: moves[n][2] + moves[n][3]
    names = [n for n in sorted(moves) if abs(whole(n)) > 0.05 and abs(moves[n][0]) < 0.05]
    if abs(off) > 0.05 and names:
        name = max(names, key=lambda n: abs(whole(n)))
        turn(name, off / whole(name))
    return out


def zigzag(b, s):
    """the points of a break line that Poché draws, in the family's mm, along the cut. b: a poche_details.Break. s: the scale."""
    w, h, j = b.wide / 2.0, JAG * s / 2, JAG * s * 0.3
    a = math.radians(b.turn)
    return [(b.at[0] + x * math.cos(a) - y * math.sin(a), b.at[1] + x * math.sin(a) + y * math.cos(a)) for x, y in (
        (-w, 0), (-j, 0), (-j / 3, h), (j / 3, -h), (j, 0), (w, 0), (w, b.deep), (-w, b.deep))]


# ---- reading -----------------------------------------------------------------------------------
def _flat(view, p, q):
    """a point as mm in the view, from p."""
    d = DB.XYZ(q.X - p.X, q.Y - p.Y, q.Z - p.Z)
    return d.DotProduct(view.RightDirection) * MM, d.DotProduct(view.UpDirection) * MM


def _box(e, view, p):
    b = e.get_BoundingBox(view)
    if b is None:
        return None
    (x0, y0), (x1, y1) = _flat(view, p, b.Min), _flat(view, p, b.Max)
    return min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)


def _curves(things):
    for g in things or []:
        if isinstance(g, DB.GeometryInstance):
            for c in _curves(g.GetInstanceGeometry()):
                yield c
        elif isinstance(g, DB.PolyLine):
            points = list(g.GetCoordinates())
            for pair in zip(points, points[1:]):
                yield pair
        elif isinstance(g, DB.Curve) and g.IsBound:
            yield g.GetEndPoint(0), g.GetEndPoint(1)


def _shape(e, view, p):
    o = DB.Options()
    o.View = view
    lines = [_flat(view, p, a) + _flat(view, p, b) for a, b in _curves(e.get_Geometry(o))]
    box = _box(e, view, p)
    if box is None:
        raise NoFit(u"Revit gives no size for it")
    return Shape(lines, box)


def _lengths(e, own):
    """{(on the type?, name): Parameter} of the lengths that can be changed."""
    out = {}
    for p in e.Parameters:
        if p.StorageType == DB.StorageType.Double and not p.IsReadOnly and p.Definition.GetDataType() == DB.SpecTypeId.Length:
            out[(own, p.Definition.Name)] = p
    return out


def side(doc, family, said):
    """which side its mask is on, read in a copy of the family that is closed unsaved: True above its line, False below, None without one."""
    try:
        fam = doc.EditFamily(family)
        try:
            regions = [_ends(c) for e in DB.FilteredElementCollector(fam).OfClass(DB.FilledRegion) for loop in e.GetBoundaries() for c in loop]
            lines = [_ends(e.GeometryCurve) for e in DB.FilteredElementCollector(fam).OfClass(DB.CurveElement) if e.GeometryCurve.IsBound]
        finally:
            fam.Close(False)
        ys, line = [y for r in regions for y in r], [y for r in lines for y in r]
        if not ys:
            return None
        middle = sum(line) / len(line) if line else 0.0
        return max(ys) - middle > middle - min(ys)
    except Exception as ex:
        said.append(u"The break line's family couldn't be opened to see its mask: %s" % ex)
        return None


def _ends(c):
    return c.GetEndPoint(0).Y, c.GetEndPoint(1).Y


def there(doc, view, place, b):
    """(is there something at this end already, the break line that is there but doesn't hide all of it or None)."""
    left, right, low, top = b.hides()
    found = [e for e in DB.FilteredElementCollector(doc, view.Id).OfCategory(DB.BuiltInCategory.OST_DetailComponents).WhereElementIsNotElementType()
             if isinstance(e, DB.FamilyInstance) and e.SuperComponent is None and R.is_break(R.name_of(e.Symbol.Family))]
    on, short = False, None
    for e in found + list(DB.FilteredElementCollector(doc, view.Id).OfClass(DB.FilledRegion)):
        box = e.get_BoundingBox(view)
        if box is None:
            continue
        (x0, y0), (x1, y1) = place.back(box.Min), place.back(box.Max)
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        if b.done_by((x0, x1, y0, y1), float(view.Scale)):
            return True, None
        wide, high = min(x1, right) - max(x0, left), min(y1, top) - max(y0, low)
        if wide > 0 and high > 0 and wide * high > 0.25 * (right - left) * (top - low):          # not one of the side round the corner
            on = True
            if isinstance(e, DB.FamilyInstance) and not R._theirs(doc, e):
                short = e
    return on, short


def ends(doc, views, s):
    """[(Spot, its place, Break, the break line to put right or None)] of the cut ends that aren't hidden yet, in these [Spot]."""
    out, known = [], dict((v[u"family"], v) for v in s[u"views"])
    for x in views:
        v, place = known.get(x.family), R.On(x.detail)
        if v is not None and place.upright(x.view):
            for b in P.breaks(dict(v, scale=x.view.Scale)):
                on, short = there(doc, x.view, place, b)
                if not on or short is not None:
                    out.append((x, place, b, short))
    return out


def placed(doc, views):
    """the type of the first break line that is in these views already: that is the one a person wants. None without."""
    for x in views:
        for e in DB.FilteredElementCollector(doc, x.view.Id).OfCategory(DB.BuiltInCategory.OST_DetailComponents).WhereElementIsNotElementType():
            if isinstance(e, DB.FamilyInstance) and e.SuperComponent is None and R.is_break(R.name_of(e.Symbol.Family)):
                return e.Symbol
    return None


# ---- placing ------------------------------------------------------------------------------------
def _put(doc, view, symbol, p, wide):
    """one of the family at p, level. One that is drawn as a line gets this length."""
    way = symbol.Family.FamilyPlacementType
    if way == DB.FamilyPlacementType.CurveBasedDetail:
        r, h = view.RightDirection, wide / 2.0 / MM
        a, b = [DB.XYZ(p.X + k * h * r.X, p.Y + k * h * r.Y, p.Z + k * h * r.Z) for k in (-1, 1)]
        e = doc.Create.NewFamilyInstance(DB.Line.CreateBound(a, b), R._ready(symbol), view)
    elif way == DB.FamilyPlacementType.ViewBased:
        e = doc.Create.NewFamilyInstance(p, R._ready(symbol), view)
    else:
        raise NoFit(u"it is placed in a way that Poch\u00e9 doesn't know, %s" % way)
    doc.Regenerate()
    return e


class Learned(object):
    """what the lengths of a family do. up: the side its mask is on. moves and start: see solve()."""
    def __init__(self, doc, view, symbol, p, wide, up, said):
        self.moves, self.start = {}, {}
        s = DB.SubTransaction(doc)
        s.Start()
        try:
            own = symbol.Duplicate(u"Poch\u00e9 trial")
            e = _put(doc, view, own, p, wide)
            first = _shape(e, view, p)
            self.up = up if up is not None else first.up >= first.down
            self.mask = up is not None or max(first.up, first.down) > first.jh / 2 + 1.0
            lengths = _lengths(e, False)
            lengths.update(_lengths(own, True))
            now = first.values(self.up)
            for key in sorted(lengths)[:MOST]:
                q = lengths[key]
                was = q.AsDouble()
                try:
                    more = was * 0.4 if was > 0.001 else 50 / MM
                    q.Set(was + more)
                    doc.Regenerate()
                    then = _shape(e, view, p).values(self.up)
                    self.moves[key] = [(t - n) / (more * MM) for t, n in zip(then, now)]
                    self.start[key] = was * MM
                except Exception as ex:
                    said.append(u"  %s doesn't change: %s" % (key[1], ex))
                q.Set(was)
                doc.Regenerate()
            said.append(u"Break line %s, %s: placed by %s, mask %s. As it comes: zigzag %.1f high and %.1f wide, sides %.1f and %.1f, hides %.1f." % (
                (R.name_of(symbol.Family), R.name_of(symbol), u"a point" if symbol.Family.FamilyPlacementType == DB.FamilyPlacementType.ViewBased else u"a line",
                 (u"above" if self.up else u"below") if self.mask else u"not found") + tuple(now)))
            for key in sorted(self.moves):
                said.append(u"  %s, on the %s, %.1f mm: when it grows by 1, those change by %s." % (
                    key[1], u"type" if key[0] else u"instance", self.start[key], u", ".join(u"%.2f" % m for m in self.moves[key])))
        finally:
            R._back(s)


def _own_type(doc, symbol, name):
    """a type of our own beside the family's."""
    for i in symbol.Family.GetFamilySymbolIds():
        if R.name_of(doc.GetElement(i)) == name:
            return doc.GetElement(i)
    return symbol.Duplicate(name)


def _region(doc, view, place, points):
    """a masking region without a visible edge."""
    at = [place.at(*q) for q in points]
    loop = DB.CurveLoop()
    for a, b in zip(at, at[1:] + at[:1]):
        loop.Append(DB.Line.CreateBound(a, b))
    region = DB.FilledRegion.CreateMaskingRegion(doc, view.Id, List[DB.CurveLoop]([loop]))
    hidden = DB.Category.GetCategory(doc, DB.BuiltInCategory.OST_InvisibleLines).GetGraphicsStyle(DB.GraphicsStyleType.Projection).Id
    if hidden in list(DB.FilledRegion.GetValidLineStyleIdsForFilledRegion(doc)):
        region.SetLineStyleId(hidden)
    return region


def _front(doc, view, elements):
    doc.Regenerate()
    for e in elements:
        DB.DetailElementOrderUtils.BringToFront(doc, view, e.Id)


def draw(doc, view, place, b):
    """the break line that Poché draws itself: a masking region with the zigzag on it."""
    points = zigzag(b, float(view.Scale))
    out = [_region(doc, view, place, points)]
    at = [place.at(*q) for q in points[:6]]
    out += [doc.Create.NewDetailCurve(view, DB.Line.CreateBound(a, c)) for a, c in zip(at, at[1:])]
    _front(doc, view, out)
    return u"drawn, %d mm long, zigzag %.1f mm on paper" % (b.wide, JAG)


def _turn(doc, view, e, p, degrees):
    if degrees % 360:
        n = view.RightDirection.CrossProduct(view.UpDirection)
        axis = DB.Line.CreateBound(p, DB.XYZ(p.X + n.X, p.Y + n.Y, p.Z + n.Z))
        DB.ElementTransformUtils.RotateElement(doc, e.Id, axis, math.radians(degrees))


def _level(doc, view, e, p):
    """the one that is there, moved to p and turned level, as if it had just been placed."""
    way, r, u = e.GetTransform(), view.RightDirection, view.UpDirection
    x, y = way.BasisX, way.BasisY
    if x.DotProduct(r) * y.DotProduct(u) - x.DotProduct(u) * y.DotProduct(r) < 0:
        raise NoFit(u"it is mirrored")
    at = e.Location.Point
    DB.ElementTransformUtils.MoveElement(doc, e.Id, DB.XYZ(p.X - at.X, p.Y - at.Y, p.Z - at.Z))
    _turn(doc, view, e, p, -math.degrees(math.atan2(x.DotProduct(u), x.DotProduct(r))))
    doc.Regenerate()
    return e


def fit(doc, view, place, b, symbol, known, short=None):
    """the family's own break line on this end. known: Learned. short: the one that is there, to put right. Returns what came of it,
    in words. Raises NoFit."""
    s, p, line = float(view.Scale), place.at(*b.at), symbol.Family.FamilyPlacementType == DB.FamilyPlacementType.CurveBasedDetail
    if short is not None and line:
        doc.Delete(short.Id)                                         # its length is its line: one in its place is the same
        short = None
    now = _put(doc, view, symbol, p, b.wide) if short is None else _level(doc, view, short, p)
    shape = _shape(now, view, p)
    high = JAG * s
    want = [high, shape.jw * high / shape.jh if shape.jh > 0.1 and shape.jw > 0.1 else None, b.wide / 2.0, b.wide / 2.0, b.deep if known.mask else None]
    start = dict((k, q.AsDouble() * MM) for own in (False, True) for k, q in _lengths(now.Symbol if own else now, own).items() if k in known.moves)
    to = solve(shape.values(known.up), want, dict((k, m) for k, m in known.moves.items() if k in start), start)
    if shape.jh > 0.1 and any(abs(known.moves[k][0]) > 0.05 for k in to):    # what shows in nothing, such as its width, goes along
        to.update((k, start[k] * high / shape.jh) for k in start if k[0] and k not in to and max(abs(m) for m in known.moves[k]) < 0.01)
    if any(on_type for on_type, _ in to):
        kind = _own_type(doc, symbol, u"Poch\u00e9 %d x %d, 1 to %d" % (round(b.wide), round(b.deep), s))
        if kind.Id != now.Symbol.Id:
            R._ready(kind)
            now.ChangeTypeId(kind.Id)
            doc.Regenerate()
    lengths = dict(_lengths(now, False))
    lengths.update(_lengths(now.Symbol, True) if any(t for t, _ in to) else {})
    for k in sorted(to):
        lengths[k].Set(to[k] / MM)
    doc.Regenerate()
    shape = _shape(now, view, p)
    wide, tall = shape.right - shape.left, shape.jh / s
    if abs(wide - b.wide) > 0.04 * b.wide:
        raise NoFit(u"it stays %d mm long, and this end needs %d" % (wide, b.wide))
    if not JAG_FROM <= tall <= JAG_TO:
        raise NoFit(u"its zigzag is %.1f mm on paper, and can't be changed" % tall)
    if abs(shape.a - shape.b) > 0.2 * wide:
        raise NoFit(u"its zigzag isn't near the middle")
    r, u = view.RightDirection, view.UpDirection
    dx, dy = -(shape.left + shape.right) / 2.0 / MM, -shape.base / MM
    DB.ElementTransformUtils.MoveElement(doc, now.Id, DB.XYZ(dx * r.X + dy * u.X, dx * r.Y + dy * u.Y, dx * r.Z + dy * u.Z))
    turn = (b.turn + (0 if known.up else 180)) % 360
    _turn(doc, view, now, p, turn)
    hides, extra = shape.values(known.up)[4], u""
    if not known.mask or hides < (P.CUT_IN + 0.5) * s:               # it has no mask, or one that leaves the end in sight
        left, right, low, high = b.hides()
        _region(doc, view, place, [(left, low), (right, low), (right, high), (left, high)])
        extra = u", with a masking region behind it"
    _front(doc, view, [now])
    box = _box(now, view, p)
    return (u"" if short is None else u"the one that was there, ") + u"asked %d long and %d deep, got %d long and %d deep, zigzag %.1f mm on paper, turned %d%s. Set: %s. Its box: %s" % (
        b.wide, b.deep, wide, hides, tall, turn, extra, u", ".join(u"%s %.1f" % (k[1], to[k]) for k in sorted(to)) or u"nothing",
        u"%d to %d, %d to %d" % box if box else u"none")


def place(doc, views, s, pick, side, said):
    """a break line on each cut end that has none, in one transaction. pick: a FamilySymbol or DRAWN. side: from side(). Returns how many."""
    todo, known, done = ends(doc, views, s), None, 0
    t = DB.Transaction(doc, u"Poch\u00e9: break lines")
    t.Start()
    try:
        why = None
        for x, where, b, short in todo:
            name = u"Break line on %s, side %s" % (x.family, b.side)
            if pick != DRAWN:
                step = DB.SubTransaction(doc)
                step.Start()
                try:
                    if known is None and why is None:
                        try:
                            known = Learned(doc, x.view, pick, where.at(*b.at), b.wide, side, said)
                        except Exception as ex:
                            why = u"%s" % ex
                    if known is None:
                        raise NoFit(why)
                    if short is not None and short.Symbol.Family.Id != pick.Family.Id:
                        raise NoFit(u"another break line is there")
                    line = fit(doc, x.view, where, b, pick if short is None else short.Symbol, known, short)
                    step.Commit()
                    said.append(u"%s: %s." % (name, line))
                    done += 1
                    continue
                except Exception as ex:
                    R._back(step)
                    said.append(u"%s: the family doesn't fit, %s. %s" % (
                        name, ex, u"Poch\u00e9 draws this one." if short is None else u"The one that is there stays as it is."))
            if short is not None:
                continue
            line = R._soft(doc, said, name, lambda: draw(doc, x.view, where, b))
            if line:
                said.append(u"%s: %s." % (name, line))
                done += 1
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit didn't keep the break lines.")
        return done
    finally:
        R._back(t)
