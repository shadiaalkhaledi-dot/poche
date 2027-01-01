# -*- coding: utf-8 -*-
"""The look of a material in Revit's own views, read from a linked model and put on a material of the open one.

The look: shading colour and transparency, and four patterns with their colours (surface and cut, foreground and
background). The rendered appearance isn't part of it, and isn't touched.

API (Revit API 25.5, RevitAPI.xml 2025.4):
  Material.Color, Transparency, UseRenderAppearanceForShading, SurfaceForegroundPatternId / Color (and Background, Cut) .. db-m.md
  FillPatternElement.GetFillPattern, Create (refuses a name that is there), FillPattern.GetFillGrids, IsSolidFill, Target,
  HostOrientation, FillGrid.Angle, Origin, Offset, Shift, GetSegments .................................................. db-f.md
  Color.IsValid (reading a channel of an invalid colour raises) ......................................................... db-b-c.md
  KeynoteTable.GetKeyBasedTreeEntries, BuiltInParameter.KEYNOTE_PARAM ................................................... db-j-l.md
  WorksharingUtils.GetCheckoutStatus, GetModelUpdatesStatus ............................................................. db-w-z.md
  HostObjAttributes.GetCompoundStructure, CompoundStructure.GetLayers ................................................... db-g-i.md
  Reference.LinkedElementId, Element.GetMaterialIds (its second answer: the paint) ...................................... db-r.md, db-e.md
Not said there: whether Material.Color gives the shown colour when the rendered look sets the shading, and whether a pattern
can be taken away with InvalidElementId. The first is told to the person, the second is caught and told.
"""
import math

from pyrevit import DB
from poche_names import name_of
import poche_keynotes as K

NOTHING = DB.ElementId.InvalidElementId
SLOTS = [(u"SurfaceForeground", u"Surface pattern"), (u"SurfaceBackground", u"Surface background"),
         (u"CutForeground", u"Cut pattern"), (u"CutBackground", u"Cut background")]
SAME, RENAMED, CLASH, MISSING = u"same", u"renamed", u"clash", u"missing"
FOOT = 304.8


# ---- patterns ------------------------------------------------------------------------------
class Pattern(object):
    """a fill pattern in plain numbers, so two models' can be compared. fill: Revit's own copy."""
    def __init__(self, element):
        self.id, self.fill, self.name = element.Id, element.GetFillPattern(), name_of(element)
        self.solid = self.fill.IsSolidFill
        self.model = not self.solid and self.fill.Target == DB.FillPatternTarget.Model
        self.turn = self.fill.HostOrientation.ToString()
        self._lines = None

    def lines(self):
        """[(angle, origin u, origin v, offset, shift, dashes)]"""
        if self._lines is None:
            self._lines = [] if self.solid else [(g.Angle, g.Origin.U, g.Origin.V, g.Offset, g.Shift, tuple(g.GetSegments()))
                                                 for g in self.fill.GetFillGrids()]
        return self._lines

    def draws_like(self, other):
        if self.solid or other.solid:
            return self.solid and other.solid
        mine, theirs = self.lines(), other.lines()
        return (self.model == other.model and self.turn == other.turn and len(mine) == len(theirs)
                and all(_alike(a, b) for a, b in zip(mine, theirs)))

    def words(self):
        return u"Solid fill" if self.solid else u"%s (%s)" % (self.name, u"model" if self.model else u"drafting")


def _alike(a, b):
    """two families of lines. A shift means nothing for a line without dashes."""
    if len(a[5]) != len(b[5]):
        return False
    first, second = [list(x[:4]) + ([x[4]] if x[5] else []) + list(x[5]) for x in (a, b)]
    return all(abs(x - y) < 1e-6 for x, y in zip(first, second))


class Patterns(object):
    """the patterns of the open model."""
    def __init__(self, doc):
        self.all = [Pattern(e) for e in DB.FilteredElementCollector(doc).OfClass(DB.FillPatternElement)]

    def match(self, p):
        """(state, the open model's pattern or None) for a linked one. CLASH: the name is taken by other lines."""
        named = [x for x in self.all if x.name.lower() == p.name.lower() and x.model == p.model and not x.solid]
        like = [x for x in named if x.draws_like(p)]
        if like and not p.solid:
            return SAME, like[0]
        like = [x for x in self.all if x.draws_like(p)]
        if like:
            return SAME if p.solid else RENAMED, like[0]
        return (CLASH, named[0]) if named else (MISSING, None)

    def free_name(self, name):
        taken, new, n = set(x.name.lower() for x in self.all), u"%s (linked)" % name, 2
        while new.lower() in taken:
            new, n = u"%s (linked %d)" % (name, n), n + 1
        return new


# ---- a look ---------------------------------------------------------------------------------
def rgb(color):
    return (int(color.Red), int(color.Green), int(color.Blue)) if color is not None and color.IsValid else None


class Look(object):
    def __init__(self, doc, material):
        self.name = name_of(material)
        self.rendered = material.UseRenderAppearanceForShading
        self.color, self.clear = rgb(material.Color), int(material.Transparency)
        self.patterns, self.colors = {}, {}
        for slot, title in SLOTS:
            e = doc.GetElement(getattr(material, slot + "PatternId"))
            self.patterns[slot] = Pattern(e) if e is not None else None
            self.colors[slot] = rgb(getattr(material, slot + "PatternColor"))
        p = material.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM)
        self.keynote = (p.AsString() or u"").strip() if p is not None else u""


def differences(now, wanted, used=None):
    """what of the look differs, by title. used: {slot: Pattern} the open model's patterns for it, None where one is added."""
    out = []
    if (wanted.color is not None and now.color != wanted.color) or now.rendered:
        out.append(u"Shading colour")
    if now.clear != wanted.clear:
        out.append(u"Transparency")
    for slot, title in SLOTS:
        a, b = now.patterns[slot], wanted.patterns[slot]
        if b is not None and used is not None:
            b = used.get(slot)
            same = a is not None and b is not None and a.id == b.id
        else:
            same = a is None and b is None or a is not None and b is not None and a.draws_like(b)
        if not same or (b is not None and wanted.colors[slot] is not None and now.colors[slot] != wanted.colors[slot]):
            out.append(title)
    return out


def put(doc, material, look, plan, keynote):
    """the look on a material, inside an open transaction. plan: {slot: an ElementId, or (the linked Pattern, its name here)}.
    keynote None leaves it. Returns [what didn't go, in words]. Anything else that fails raises."""
    said, made = [], {}
    material.UseRenderAppearanceForShading = False               # first: with it on, Revit works the colour out itself
    if look.color is not None:
        material.Color = DB.Color(*look.color)
    else:
        said.append(u"The linked material has no valid shading colour, so yours stays.")
    material.Transparency = look.clear
    for slot, title in SLOTS:
        if look.patterns[slot] is None:
            if getattr(material, slot + "PatternId") != NOTHING:
                try:
                    setattr(material, slot + "PatternId", NOTHING)
                except Exception as ex:
                    said.append(u"%s: Revit didn't let Poch\u00e9 take the pattern away. Set it to None by hand. (%s)" % (title, ex))
            continue
        where = plan[slot]
        if isinstance(where, tuple):
            pattern, name = where
            key = (name, pattern.model)
            if key not in made:
                fill = DB.FillPattern(pattern.fill)
                fill.Name = name
                made[key] = DB.FillPatternElement.Create(doc, fill).Id
            where = made[key]
        setattr(material, slot + "PatternId", where)
        if look.colors[slot] is not None:
            setattr(material, slot + "PatternColor", DB.Color(*look.colors[slot]))
    if keynote is not None:
        p = material.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM)
        if p is None or p.IsReadOnly:
            said.append(u"The keynote could not be set on this material.")
        else:
            p.Set(keynote)
    return said


# ---- keynotes ---------------------------------------------------------------------------------
def notes_of(doc):
    """({code: text}, [codes in the file's order]) of the keynote file a model reads. Empty when there is none."""
    table = DB.KeynoteTable.GetKeynoteTable(doc)
    rows = [(e.Key or u"", e.KeynoteText or u"") for e in table.GetKeyBasedTreeEntries()] if table is not None else []
    return dict(rows), [r[0] for r in rows]


class Note(object):
    """a linked material's keynote, beside this project's file. state: same, differs, missing, unread (the link doesn't say what
    it means), name (no keynote, but the material's name starts with a code of this project) or none."""
    def __init__(self, look, theirs, here):
        self.code, self.alike = look.keynote, None
        self.there = theirs.get(self.code, u"") if self.code else u""
        if not self.code:
            first = look.name.replace(u"_", u" ").split(u" ")[0] if look.name else u""
            self.state = u"name" if first and any(c.isdigit() for c in first) and first in here else u"none"
            self.code = first if self.state == u"name" else u""
        elif self.code not in here:
            self.state = u"missing"
        else:
            self.state = (u"unread" if not self.there else
                          u"same" if K.plain(self.there) == K.plain(here[self.code]) else u"differs")
        self.here = here.get(self.code, u"")
        if self.there and self.state in (u"missing", u"differs"):
            self.alike = next((c for c in sorted(here) if K.plain(here[c]) == K.plain(self.there)), None)


# ---- the model ----------------------------------------------------------------------------------
def links(doc):
    """([(name, document)] of the loaded links, each once, [names of the ones that aren't loaded])."""
    there, away = {}, set()
    for one in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        other = one.GetLinkDocument()
        if other is None:
            away.add(name_of(doc.GetElement(one.GetTypeId())) or name_of(one))
        else:
            there.setdefault(other.PathName or other.Title, (other.Title, other))
    return sorted(there.values(), key=lambda x: x[0].lower()), sorted(away)


def materials(doc):
    return sorted(DB.FilteredElementCollector(doc).OfClass(DB.Material), key=lambda m: name_of(m).lower())


def materials_on(doc, e):
    """([the materials], set of the painted ones' ids as text) on one element, paint last."""
    own = [i.ToString() for i in e.GetMaterialIds(False)]
    paint = [i.ToString() for i in e.GetMaterialIds(True)]
    some = dict((i.ToString(), doc.GetElement(i)) for which in (False, True) for i in e.GetMaterialIds(which))
    order = own + [i for i in paint if i not in own]
    return [some[i] for i in order if some[i] is not None], set(paint)


def hatch(doc, material):
    """the name of a material's surface pattern, or empty."""
    return name_of(doc.GetElement(material.SurfaceForegroundPatternId))


def held(doc, e):
    """why this can't be changed now, in words, or empty. As far as this computer knows."""
    if not doc.IsWorkshared:
        return u""
    def first(x):
        return x[0] if isinstance(x, tuple) else x                   # IronPython may add the owner's name
    if first(DB.WorksharingUtils.GetCheckoutStatus(doc, e.Id)) == DB.CheckoutStatus.OwnedByOtherUser:
        return u"Another person is working on this material. Ask them to sync, then try again."
    now = DB.WorksharingUtils.GetModelUpdatesStatus(doc, e.Id)
    if now == DB.ModelUpdatesStatus.UpdatedInCentral:
        return u"Another person changed this material. Click Reload Latest in Revit, then try again."
    if now == DB.ModelUpdatesStatus.DeletedInCentral:
        return u"Another person deleted this material. Click Reload Latest in Revit."
    return u""


def users(doc, material):
    """(types, placed): the wall, floor, ceiling and roof types with this material in a layer, and how many are placed."""
    types, placed = set(), 0
    for cls in (DB.WallType, DB.FloorType, DB.CeilingType, DB.RoofType):
        for t in DB.FilteredElementCollector(doc).OfClass(cls):
            build = t.GetCompoundStructure()
            if build is not None and any(x.MaterialId == material.Id for x in build.GetLayers()):
                types.add(t.Id.ToString())
    if types:
        c = DB.BuiltInCategory
        for cat in (c.OST_Walls, c.OST_Floors, c.OST_Ceilings, c.OST_Roofs):
            for e in DB.FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType():
                placed += e.GetTypeId().ToString() in types
    return len(types), placed


# ---- pictures ------------------------------------------------------------------------------------
WIDE, HIGH, MOST = 110.0, 44.0, 500


def hexed(color):
    return u"#%02x%02x%02x" % color if color else u"#1b2430"


def picture(pattern, color, plain=None):
    """a small drawing. A drafting pattern at 28 mm of paper across, a model one at 1400 mm of wall. plain: only this colour."""
    inside = u""
    if plain is not None or (pattern is not None and pattern.solid):
        inside = u'<rect width="%d" height="%d" fill="%s"/>' % (WIDE, HIGH, hexed(color if plain is None else plain))
    elif pattern is not None:
        inside = u'<path d="%s" stroke="%s" stroke-width="0.8" fill="none"/>' % (
            _strokes(pattern.lines(), FOOT * WIDE / (1400.0 if pattern.model else 28.0)), hexed(color))
    return (u'<svg width="%d" height="%d" viewBox="0 0 %d %d" style="background:#ffffff;border:1px solid #cfc9bf;'
            u'overflow:hidden">%s</svg>' % (WIDE, HIGH, WIDE, HIGH, inside))


def _strokes(lines, scale):
    """an SVG path of the lines inside the picture. At most MOST strokes: a very fine pattern is drawn in part."""
    out = []
    share = MOST // max(1, len(lines))
    for angle, u, v, offset, shift, dashes in lines:
        c, s, n = math.cos(angle), math.sin(angle), 0
        corners = [(x / scale - u, y / scale - v) for x in (0, WIDE) for y in (0, HIGH)]
        up = [(-x * s + y * c) / offset for x, y in corners]
        along = [x * c + y * s for x, y in corners]
        low, high, period = min(along), max(along), sum(abs(d) for d in dashes)
        for k in range(int(math.ceil(min(up))), int(math.floor(max(up))) + 1):
            if n > share:
                break
            parts = [(low, high)]
            if period * scale > 1.5:
                parts, t = [], k * shift + math.floor((low - k * shift) / period) * period
                while t < high and n + len(parts) <= share:
                    for i, d in enumerate(dashes):
                        if i % 2 == 0:
                            parts.append((t, t + max(abs(d), 0.8 / scale)))
                        t += abs(d)
            for a, b in parts:
                x, y = u - k * offset * s, v + k * offset * c
                out.append(u"M%.1f %.1fL%.1f %.1f" % ((x + a * c) * scale, HIGH - (y + a * s) * scale,
                                                     (x + b * c) * scale, HIGH - (y + b * s) * scale))
                n += 1
    return u"".join(out)
