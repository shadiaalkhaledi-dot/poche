# -*- coding: utf-8 -*-
"""Layer 2: a small model of one open family. Plain data, so a rollback is a copy put back.

What a size change does here, in order: formulas, planes, locked faces, arrays, nested parts.
Everything about how locks and dimensions follow is "assumed" until a Revit build report confirms
it, and the run says so. Where two rules fight, or something has no rule, it raises NotKnown.
Lengths are in feet and angles in radians, as inside Revit.
"""
import copy
import math
import pickle

import formula as F
from formula import NotKnown

TOL = 1e-9
MM = 1.0 / 304.8
SHORT = 0.00256026455729167          # Revit's ShortCurveTolerance in feet, about 0.78 mm
CENTRE_REF = {0: 1, 1: 4, 2: 7}      # axis -> FamilyInstanceReferenceType of the centre plane


class SizeError(Exception):
    """A size that breaks the geometry."""


class Rec(object):
    """one stored thing."""

    def __init__(self, cls, **kw):
        self.cls = cls
        self.__dict__.update(kw)


class State(object):
    def __init__(self):
        self.elements, self.order = {}, []
        self.next_id = 1000
        self.params, self.param_order = {}, []
        self.types, self.current, self.values = [], None, {}
        self.unset = set()
        self.empty = set()                           # parameters that have no value at all in Revit
        self.lines_stay = False                      # True = symbolic lines don't go with the plane they are drawn on
        self.lines_apart = False                     # True = lines that lost a lock as a double don't stay together
        self.stiff_arcs = False                      # True = the middle of a drawn arc stays where it is when its ends move
        self.assoc = {}
        self.stale = False

    # -------------------------------------------------------------- elements
    def add(self, rec):
        rec.id = self.next_id
        self.next_id += 1
        self.elements[rec.id] = rec
        self.order.append(rec.id)
        self.stale = True
        return rec

    def remove(self, eid):
        self.elements.pop(eid, None)
        if eid in self.order:
            self.order.remove(eid)

    def all(self, *classes):
        return [self.elements[i] for i in self.order if self.elements[i].cls in classes]

    def copy(self):
        return pickle.loads(pickle.dumps(self, 2))

    # -------------------------------------------------------------- parameters
    def param_named(self, name):
        for pid in self.param_order:
            if self.params[pid].name == name:
                return self.params[pid]
        return None

    def value(self, pid, tid=None):
        return self.values.get(tid if tid is not None else self.current, {}).get(pid)

    def kinds(self):
        return dict((p.name, p.kind) for p in self.params.values())

    def instances(self):
        return set(p.name for p in self.params.values() if p.instance)

    def trees(self):
        kinds, instances = self.kinds(), self.instances()
        return dict((p.name, F.check(p.formula, p.kind, kinds, p.instance, instances))
                    for p in self.params.values() if p.formula)

    def work_formulas(self, note=None):
        trees = self.trees()
        if not trees:
            return
        by_name = dict((p.name, p) for p in self.params.values())
        for tid in [t.id for t in self.types]:
            row = self.values[tid]
            values = dict((n, row.get(p.id)) for n, p in by_name.items())
            for name in F.order(trees):
                p = by_name[name]
                if note:
                    for r in F.reads(trees[name]):
                        if by_name[r].id in self.unset and not by_name[r].formula:
                            note("the value of '%s', read by a formula before anything set it" % r)
                values[name] = row[p.id] = F.work_out(trees[name], p.kind, values, note or F.quiet)


# ------------------------------------------------------------------ small vector helpers
def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def length(a):
    return math.sqrt(dot(a, a))


def unit(a):
    n = length(a)
    return [c / n for c in a]


def main_axis(n):
    """0, 1, 2 when a direction runs along X, Y or Z, otherwise None."""
    for i in range(3):
        if abs(abs(n[i]) - 1.0) < 1e-9:
            return i
    return None


# ------------------------------------------------------------------ solids
def arc_centre(a, b, mid):
    u, v = sub(mid, a), sub(b, a)
    n = cross(u, v)
    d = 2.0 * dot(n, n)
    return [a[i] + (dot(v, v) * cross(n, u)[i] - dot(u, u) * cross(n, v)[i]) / d for i in range(3)]


def arc_points(a, b, mid, steps=48):
    """points along an arc from a to b through mid (all in one plane)."""
    c, n = arc_centre(a, b, mid), unit(cross(sub(mid, a), sub(b, a)))
    r = sub(a, c)
    s = cross(n, r)
    end = math.atan2(dot(sub(b, c), s), dot(sub(b, c), r)) % (2 * math.pi)
    return [[c[i] + r[i] * math.cos(end * k / steps) + s[i] * math.sin(end * k / steps) for i in range(3)]
            for k in range(steps + 1)]


def arc_length(a, b, mid):
    points, radius = arc_points(a, b, mid), length(sub(a, arc_centre(a, b, mid)))
    return (len(points) - 1) * 2 * radius * math.asin(length(sub(points[1], points[0])) / (2 * radius))


def outline(loop):
    """every corner of a loop, with arcs as short lines."""
    out, n = [], len(loop["v"])
    for i in range(n):
        a, b, mid = loop["v"][i], loop["v"][(i + 1) % n], loop["mid"][i]
        out += [a] if mid is None else arc_points(a, b, mid)[:-1]
    return out


def signed_area(points, n):
    total = [0.0, 0.0, 0.0]
    for i in range(len(points)):
        c = cross(points[i], points[(i + 1) % len(points)])
        total = [total[k] + c[k] for k in range(3)]
    return dot(total, n) / 2.0


def corners(rec):
    if rec.cls == "Extrusion":
        pts = [p for loop in rec.loops for p in outline(loop)]
        return [[p[i] + rec.n[i] * s for i in range(3)] for p in pts for s in (rec.start, rec.end)]
    if rec.cls == "Revolution":
        out = []
        for r, z in rec.profile:
            out += [[r, 0, z], [-r, 0, z], [0, r, z], [0, -r, z]]
        return [[p[0] + rec.at[0], p[1] + rec.at[1], p[2]] for p in out]
    if rec.cls == "FamilyInstance":
        out = []
        for inner in rec.nested.all("Extrusion", "Revolution", "FamilyInstance"):
            out += corners(inner)
        if rec.nested.flat:                          # its lines and fills, turned the way it lies
            lines = [p for inner in rec.nested.all("DetailCurve", "FilledRegion") for p in corners(inner)]
            for p in lines:
                q = [0.0, 0.0, 0.0]
                for k, (axis, sign) in enumerate(getattr(rec, "frame", ((0, 1), (1, 1), (2, 1)))):
                    q[axis] += sign * p[k]
                out.append(q)
        return [[p[i] + rec.point[i] for i in range(3)] for p in out]
    if rec.cls in ("DetailCurve", "SymbolicCurve", "ModelCurve"):
        if rec.circle:
            p = rec.circle
            return arc_points(p[0], p[2], p[1]) + arc_points(p[2], p[0], p[3])
        return [rec.a, rec.b] if rec.mid is None else arc_points(rec.a, rec.b, rec.mid)
    if rec.cls == "FilledRegion":
        return [p for loop in rec.loops for p in outline(loop)]
    return []


def box_of(rec):
    pts = corners(rec)
    if not pts:
        return None
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def volume(rec):
    if rec.cls == "Revolution":
        total = 0.0
        for i in range(len(rec.profile)):
            (r1, z1), (r2, z2) = rec.profile[i], rec.profile[(i + 1) % len(rec.profile)]
            total += (z2 - z1) * (r1 * r1 + r1 * r2 + r2 * r2) / 3.0
        return abs(math.pi * total)
    areas = [abs(signed_area(outline(l), rec.n)) for l in rec.loops]
    return (2 * max(areas) - sum(areas)) * (rec.end - rec.start)


def faces(rec):
    """[(kind, reference, normal, origin)] of an extrusion or a revolve."""
    out = []
    if rec.cls == "Revolution":
        n = len(rec.profile)
        for i in range(n):
            (r1, z1), (r2, z2) = rec.profile[i], rec.profile[(i + 1) % n]
            if abs(r1) < TOL and abs(r2) < TOL:
                continue
            flat = abs(z1 - z2) < TOL
            up = z1 > sum(z for _, z in rec.profile) / n
            out.append(("PlanarFace" if flat else "ConicalFace", ("rev", rec.id, i),
                        [0, 0, 1.0 if up else -1.0], [rec.at[0], rec.at[1], z1]))
        return out
    biggest = max(range(len(rec.loops)), key=lambda i: abs(signed_area(outline(rec.loops[i]), rec.n)))
    for k, loop in enumerate(rec.loops):
        turn = 1.0 if signed_area(outline(loop), rec.n) > 0 else -1.0
        if k != biggest:
            turn = -turn
        n = len(loop["v"])
        for i in range(n):
            a, b = loop["v"][i], loop["v"][(i + 1) % n]
            if loop["mid"][i] is not None:
                out.append(("CylindricalFace", ("side", rec.id, k, i), None, arc_centre(a, b, loop["mid"][i])))
                continue
            normal = [c * turn for c in unit(cross(sub(b, a), rec.n))]
            out.append(("PlanarFace", ("side", rec.id, k, i), normal, [a[j] + rec.n[j] * rec.start for j in range(3)]))
    o = rec.loops[0]["v"][0]
    out.append(("PlanarFace", ("cap", rec.id, 0), [-c for c in rec.n], [o[j] + rec.n[j] * rec.start for j in range(3)]))
    out.append(("PlanarFace", ("cap", rec.id, 1), list(rec.n), [o[j] + rec.n[j] * rec.end for j in range(3)]))
    return out


def edges(rec):
    """[(from, to, mid point of an arc or None)] of an extrusion. A revolve gives none, because nothing reads them yet."""
    out = []
    if rec.cls != "Extrusion":
        return out
    up = lambda p, s: [p[i] + rec.n[i] * s for i in range(3)]
    for loop in rec.loops:
        n = len(loop["v"])
        for i in range(n):
            a, b, mid = loop["v"][i], loop["v"][(i + 1) % n], loop["mid"][i]
            out += [(up(a, s), up(b, s), mid and up(mid, s)) for s in (rec.start, rec.end)]
            out.append((up(a, rec.start), up(a, rec.end), None))
    return out


# ------------------------------------------------------------------ where a reference is
def inner_offset(rec, kind):
    """position of a nested part's own reference plane, from its insertion point. A 2D part lies in the view it was placed in:
    rec.frame says which way its own X and Y run there."""
    for p in rec.nested.all("ReferencePlane"):
        if p.is_ref == kind and p.axis is not None:
            axis, sign = getattr(rec, "frame", ((0, 1), (1, 1), (2, 1)))[p.axis]
            return axis, sign * p.pos
    if kind == 7:
        return 2, 0.0
    return None


def where(state, ref):
    """(axis, position) of a flat reference square to X, Y or Z, otherwise None."""
    rec = state.elements.get(ref[1])
    if rec is None:
        raise KeyError(ref[1])
    if ref[0] == "plane":
        return None if rec.axis is None else (rec.axis, rec.pos)
    if ref[0] in ("level", "wall"):
        return 2, rec.elevation
    if ref[0] == "inst":
        off = inner_offset(rec, ref[2])
        return None if off is None else (off[0], rec.point[off[0]] + off[1])
    if ref[0] == "fill":
        loop = rec.loops[ref[2]]
        a, b = loop["v"][ref[3]], loop["v"][(ref[3] + 1) % len(loop["v"])]
        level = [ax for ax in (0, 1, 2) if ax != main_axis(rec.n) and abs(a[ax] - b[ax]) < TOL]
        return (level[0], a[level[0]]) if level and loop["mid"][ref[3]] is None else None
    if ref[0] in ("side", "cap", "rev"):
        for _, r, normal, origin in faces(rec):
            if r == ref and normal is not None:
                ax = main_axis(normal)
                return None if ax is None else (ax, origin[ax])
    if ref[0] == "curve" and rec.mid is None:
        for ax in (0, 1, 2):
            if abs(rec.a[ax] - rec.b[ax]) < TOL and ax != main_axis(rec.view_n):
                return ax, rec.a[ax]
    return None


# ------------------------------------------------------------------ planes and dimensions
def solve_planes(state, note):
    dims = [d for d in state.all("Dimension") if d.sub == "linear"]
    for axis in (0, 1, 2):
        pos, fixed = {}, set()
        for p in state.all("ReferencePlane"):
            if p.axis == axis:
                pos[p.id] = p.pos
                if p.origin or getattr(p, "to_wall", False):
                    fixed.add(p.id)
        for l in state.all("Level", "Wall"):         # the wall stands on the level
            if axis == 2:
                pos[l.id] = l.elevation
                fixed.add(l.id)
        rows = []                       # {plane: factor}, value, dimension
        for d in dims:
            ids = [r[1] for r in d.refs]
            if d.axis != axis or not all(i in pos for i in ids):
                continue
            pairs = list(zip(ids[:-1], ids[1:]))
            if d.label is not None:
                v = state.value(d.label)
                name = state.params[d.label].name
                if v is None or v <= TOL:
                    raise SizeError("'%s' is %s. A dimension between two planes must stay above zero" % (
                        name, "not set" if v is None else "%.4g mm" % (v / MM)))
                for (a, b), s in zip(pairs, d.signs):
                    rows.append(({b: 1.0, a: -1.0}, s * v, d))
            elif d.locked:
                for (a, b), v in zip(pairs, d.kept):
                    rows.append(({b: 1.0, a: -1.0}, v, d))
            if d.eq:
                for (a, b), (c, e) in zip(pairs[:-1], pairs[1:]):
                    row = {}
                    for i, f in ((b, 1.0), (a, -1.0), (e, -1.0), (c, 1.0)):
                        row[i] = row.get(i, 0.0) + f
                    rows.append((row, 0.0, d))
        solved = _solve(rows, pos, fixed)
        for p in state.all("ReferencePlane"):
            if p.axis == axis and abs(solved[p.id] - p.pos) > TOL:
                shift(p, solved[p.id] - p.pos)
        for d in dims:                  # planes may not swap sides
            ids = [r[1] for r in d.refs]
            if d.axis == axis and all(i in solved for i in ids):
                for a, b, s in zip(ids[:-1], ids[1:], d.signs):
                    if (solved[b] - solved[a]) * s <= TOL:
                        raise SizeError("%s and %s are %s apart, the wrong way round or touching" % (
                            name_of(state, a), name_of(state, b), "%.4g mm" % ((solved[b] - solved[a]) * s / MM)))


def shift(p, d):
    p.pos += d
    for end in (p.bubble, p.free):
        end[p.axis] += d


def name_of(state, eid):
    rec = state.elements.get(eid)
    return getattr(rec, "name", "") or "%s %s" % (rec.cls if rec else "deleted element", eid)


def _solve(rows, pos, fixed):
    """planes held by no dimension stay where they are (assumed)."""
    order = sorted((i for i in pos if i not in fixed), reverse=True)      # newest planes move first
    out = []
    for row, v, d in rows:
        row = dict(row)
        for i in list(row):
            if i in fixed:
                v -= row.pop(i) * pos[i]
        out.append([row, v, d])
    done = {}
    for i in order:
        hit = next((r for r in out if abs(r[0].get(i, 0.0)) > 1e-9), None)
        if hit is None:
            continue
        out.remove(hit)
        f = hit[0][i]
        hit = [dict((k, c / f) for k, c in hit[0].items()), hit[1] / f, hit[2]]
        for r in out + list(done.values()):
            g = r[0].get(i, 0.0)
            if g:
                for k, c in hit[0].items():
                    r[0][k] = r[0].get(k, 0.0) - g * c
                    if abs(r[0][k]) < 1e-12:
                        del r[0][k]
                r[1] -= g * hit[1]
        done[i] = hit
    for row, v, d in out:
        if not row and abs(v) > 1e-7:
            raise NotKnown("two dimensions fight over the same planes (%.4g mm apart). Revit may refuse one" % (
                abs(v) / MM), "Remove one of the two dimensions, or make one a formula")
    solved = dict(pos)
    for i, (row, v, d) in done.items():
        solved[i] = v - sum(c * pos[k] for k, c in row.items() if k != i)
    return solved


# ------------------------------------------------------------------ locks
def meetings(state):
    """[[(line, end)]] of the drawn lines' ends that lie on each other. Revit holds such ends together."""
    spots = []
    for rec in state.all("DetailCurve"):
        if not rec.circle:
            for end, p in enumerate((rec.a, rec.b)):
                hit = [s for s in spots if length(sub(s[0], p)) < TOL]
                if hit:
                    hit[0][1].append((rec.id, end))
                else:
                    spots.append((list(p), [(rec.id, end)]))
    return [s[1] for s in spots]


def drop_doubles(state):
    """when a change is kept, a lock goes if the others already hold the ends it holds. Written from the one report that shows
    it: two outlines of four lines with three locks each, where the whole-line locks went but for the first line's, and the
    last line's end. Gives the number of locks taken out."""
    spot, taken = {}, set()
    for k, group in enumerate(meetings(state)):
        spot.update((g, k) for g in group)
    locks = []
    for d in state.all("Dimension"):
        part = next((r for r in d.refs if r[0] in ("curve", "end") and (r[1], 0) in spot), None)
        if d.sub == "align" and d.locked and part:
            axis = where(state, next(r for r in d.refs if r is not part))[0]
            locks.append((d, part[1], [(spot[(part[1], e)], axis) for e in ((0, 1) if part[0] == "curve" else (part[2],))]))
    chains = []                                      # [(the first line, the spots)] of lines that meet
    for eid in sorted(set(l[1] for l in locks)):
        mine = {spot[(eid, 0)], spot[(eid, 1)]}
        meet = [c for c in chains if c[1] & mine]
        chains = [c for c in chains if c not in meet] + [(min([eid] + [c[0] for c in meet]), mine.union(*[c[1] for c in meet]))]
    first, out = set(c[0] for c in chains), 0
    for d, eid, holds in sorted(locks, key=lambda l: (len(l[2]) == 2 and l[1] not in first, l[0].id)):
        new = [h for h in holds if h not in taken]
        taken.update(new[:1])
        if not new:
            state.remove(d.id)
            state.elements[eid].joined = True
            out += 1
    return out


def stay_together(state, before, fixed):
    """ends that lay on each other still do, for the lines that lost a lock: {(line, end): the axes a lock put in place}."""
    for group in before:
        if state.lines_apart or not [1 for i, _ in group if getattr(state.elements[i], "joined", False)]:
            continue
        for axis in range(3):
            put_by = [g for g in group if axis in fixed.get(g, ())]
            for i, end in group if put_by else []:
                (state.elements[i].b if end else state.elements[i].a)[axis] = ends(state, put_by[0][0])[put_by[0][1]][axis]


def ties(state, rec):
    """{(loop, side): (axis, plane, distance)} of an extrusion's straight sides, each to the nearest plane that runs along it,
    as it was when the part was drawn. Revit does this by itself with what nothing holds: in the first bent plate
    (2026-12-25) both ends kept their distance to the nearest plane at all 29 sizes. That the nearest one is always taken
    is our reading of that one run."""
    if getattr(rec, "ties", None) is None:
        rec.ties = {}
        planes = [p for p in state.all("ReferencePlane") if p.axis is not None]
        for k, loop in enumerate(rec.loops):
            for i in range(0 if loop.get("circle") else len(loop["v"])):
                a, b = loop["v"][i], loop["v"][(i + 1) % len(loop["v"])]
                for ax in range(3):
                    near = sorted((abs(a[ax] - p.pos), p.id) for p in planes if p.axis == ax)
                    if loop["mid"][i] is None and ax != main_axis(rec.n) and abs(a[ax] - b[ax]) < TOL and near:
                        rec.ties[(k, i)] = (ax, near[0][1], a[ax] - state.elements[near[0][1]].pos)
    return rec.ties


def follow_loose(state, held, note):
    """the sides that no lock holds move with the plane they are tied to. An arc between them keeps its radius."""
    for rec in state.all("Extrusion"):
        old, went = copy.deepcopy(rec.loops), False
        for (k, i), (ax, plane, off) in sorted(ties(state, rec).items()):
            v = rec.loops[k]["v"]
            both = [(k, i), (k, (i + 1) % len(v))]
            if plane not in state.elements or [c for c in both if ax in held.get(rec.id, {}).get(c, ())]:
                continue
            for _, j in both:
                if abs(v[j][ax] - state.elements[plane].pos - off) > TOL:
                    v[j][ax], went = state.elements[plane].pos + off, True
        if went:
            note("which plane a side that no lock holds moves with", "Lock every side of the part to a plane of its own")
            for k, loop in enumerate(rec.loops):
                for i, mid in enumerate(loop["mid"]):
                    if mid is not None and not loop.get("circle"):
                        j = (i + 1) % len(loop["v"])
                        arc = Rec("ModelArc", a=loop["v"][i], b=loop["v"][j], mid=mid, view_n=rec.n)
                        bend_again(state, arc, (old[k]["v"][i], old[k]["v"][j], old[k]["mid"][i]), note)
                        loop["mid"][i] = arc.mid


def follow(state, note):
    """move every locked face, line and nested part to its plane."""
    held, arcs, rounds = {}, {}, {}                          # rounds: {arc: {axis: where its centre is held}}
    met, fixed = meetings(state), {}
    old = dict((r.id, copy.deepcopy(r.loops)) for r in state.all("FilledRegion"))
    for d in state.all("Dimension"):
        if d.sub != "align" or not d.locked:
            continue
        a, b = d.refs
        if b[0] in ("plane", "level"):
            a, b = b, a
        if a[0] not in ("plane", "level"):
            raise NotKnown("a lock between two parts instead of a part and a plane")
        if b[0] in ("plane", "level"):
            raise NotKnown("a lock between two planes")
        if a[1] not in state.elements or b[1] not in state.elements:
            continue
        axis, pos = where(state, a)
        rec = state.elements[b[1]]
        if b[0] == "inst":
            off = inner_offset(rec, b[2])
            rec.point[axis] = pos - off[1]
        elif b[0] == "cap":
            o = rec.loops[0]["v"][0]
            v = (pos - o[axis]) * rec.n[axis]
            if b[2]:
                rec.end = v
            else:
                rec.start = v
        elif b[0] in ("side", "fill"):
            loop = rec.loops[b[2]]
            n = len(loop["v"])
            for i in (b[3], (b[3] + 1) % n):
                held.setdefault(rec.id, {}).setdefault((b[2], i), set()).add(axis)
                if abs(loop["v"][i][axis] - pos) > TOL:
                    loop["v"][i][axis] = pos
                    rec.moved = True
        elif b[0] == "centre" and rec.cls == "DetailArc":    # one side of a fill: its middle is worked out after its ends
            rounds.setdefault((rec.owner, rec.loop, rec.side), {})[axis] = pos
        elif b[0] == "centre":                       # a circle moves whole
            if b[2] is None and rec.mid is not None:         # an arc held by its ends as well: its middle is worked out after
                arcs.setdefault(rec.id, (list(rec.a), list(rec.b), list(rec.mid)))
                rounds.setdefault(rec.id, {})[axis] = pos
                continue
            by = pos - centre_now(rec, b[2])[axis]
            for p in rec.circle if b[2] is None else rec.loops[b[2]]["v"] + rec.loops[b[2]]["mid"]:
                p[axis] += by
        elif b[0] == "curve":
            for k, end in enumerate((rec.a, rec.b)):
                end[axis] = pos
                fixed.setdefault((rec.id, k), set()).add(axis)
        elif b[0] == "end":
            if getattr(rec, "mid", None) is not None:
                arcs.setdefault(rec.id, (list(rec.a), list(rec.b), list(rec.mid)))
            spot = ends(state, b[1])[b[2]]
            if getattr(rec, "owner", None):
                n = len(state.elements[rec.owner].loops[rec.loop]["v"])
                held.setdefault(rec.owner, {}).setdefault((rec.loop, (rec.side + b[2]) % n), set()).add(axis)
                state.elements[rec.owner].moved = abs(spot[axis] - pos) > TOL or getattr(state.elements[rec.owner], "moved", False)
            spot[axis] = pos
            fixed.setdefault((b[1], b[2]), set()).add(axis)
        else:
            raise NotKnown("a lock on a %s" % b[0])
    stay_together(state, met, fixed)
    follow_loose(state, held, note)
    for eid, before in arcs.items():
        bend_again(state, state.elements[eid], before, note, rounds.get(eid))
    for rec in [state.elements[i] for i in held if state.elements[i].cls == "FilledRegion"]:
        for k, loop in enumerate(rec.loops):
            was = old[rec.id][k]
            for i, mid in enumerate(loop["mid"]):
                if mid is not None:                          # the arc in a fill, as a drawn one
                    j = (i + 1) % len(loop["v"])
                    arc = Rec("DetailArc", a=loop["v"][i], b=loop["v"][j], mid=mid, view_n=rec.n)
                    bend_again(state, arc, (was["v"][i], was["v"][j], was["mid"][i]), note, rounds.get((rec.id, k, i)))
                    loop["mid"][i] = arc.mid
    for eid, corners_held in held.items():
        rec = state.elements[eid]
        if not getattr(rec, "moved", False):
            continue
        rec.moved = False
        flat = [i for i in range(3) if i != main_axis(rec.n)]
        loose = 0
        for k, loop in enumerate(rec.loops):
            for i in range(0 if loop.get("circle") else len(loop["v"])):
                loose += len([ax for ax in flat if ax not in corners_held.get((k, i), ())])
        if loose:
            rec.loose = True
            note("what the unlocked or slanted sides of a solid do when its locked sides move",
                 "Lock every side, or nest the part and move it whole. Otherwise the first build shows it")


def centre_now(rec, loop, state=None):
    """the centre of a circle: a drawn one, a loop of a solid, or the arc of one side of a fill."""
    if loop is None and rec.cls == "DetailArc":
        side = state.elements[rec.owner].loops[rec.loop]
        a, b, mid = side["v"][rec.side], side["v"][(rec.side + 1) % len(side["v"])], side["mid"][rec.side]
    elif loop is None:
        a, mid, b = rec.circle[:3] if rec.circle else (rec.a, rec.mid, rec.b)
    else:
        a, b, mid = rec.loops[loop]["v"][0], rec.loops[loop]["v"][1], rec.loops[loop]["mid"][0]
    return arc_centre(a, b, mid)


def ends(state, eid):
    """the two ends of a drawn line, or of a line in a sketch, to read or to move."""
    rec = state.elements[eid]
    if getattr(rec, "owner", None):
        v = state.elements[rec.owner].loops[rec.loop]["v"]
        return v[rec.side], v[(rec.side + 1) % len(v)]
    return rec.a, rec.b


def bend_again(state, rec, before, note, held=None):
    """a drawn arc whose ends moved keeps its radius and its side (assumed)."""
    a, b, mid = before
    if max(length(sub(rec.a, a)), length(sub(rec.b, b))) <= TOL:
        return
    note("whether an arc keeps its radius when both its ends move with their planes", "The first 2D family with an arc shows it")
    if state.stiff_arcs:
        return
    if length(sub(rec.b, rec.a)) <= TOL:
        raise SizeError("an arc has a length of 0 mm")
    if held:
        chord = sub(rec.b, rec.a)                            # the centre lies square to the middle of the chord
        half, way = [(rec.a[i] + rec.b[i]) / 2.0 for i in range(3)], unit(cross(rec.view_n, chord))
        axis, pos = max(held.items(), key=lambda h: abs(way[h[0]]))
        c = [half[i] + way[i] * (pos - half[axis]) / way[axis] for i in range(3)]
        out = sub(half, c)
        out = way if length(out) <= TOL else unit(out)       # a half circle: its centre lies on the chord
        rec.mid = [c[i] + out[i] * length(sub(rec.a, c)) for i in range(3)]
        return
    radius, chord = length(sub(a, arc_centre(a, b, mid))), sub(rec.b, rec.a)
    half = length(chord) / 2.0
    if half >= radius:
        raise SizeError("an arc of radius %.4g mm can't reach over %.4g mm" % (radius / MM, 2 * half / MM))
    rise = [mid[i] - (a[i] + b[i]) / 2.0 for i in range(3)]
    way = unit(cross(rec.view_n, chord))
    way = way if dot(way, rise) > 0 else [-v for v in way]
    rec.mid = [(rec.a[i] + rec.b[i]) / 2.0 + way[i] * (radius - math.sqrt(radius ** 2 - half ** 2)) for i in range(3)]


def check_edges(state):
    """no edge of a solid or a fill, and no line, shorter than Revit's smallest."""
    def check(what, size):
        if size < SHORT:
            raise SizeError("%s of %.4g mm. Revit's smallest edge is about 0.78 mm" % (what, size / MM))
    for rec in state.all("Extrusion", "FilledRegion"):
        solid = rec.cls == "Extrusion"
        if solid:
            check("a solid has a depth", rec.end - rec.start)
        for loop in rec.loops:
            for i, a in enumerate(loop["v"]):
                check("a solid has an edge" if solid else "a fill has a side", length(sub(loop["v"][(i + 1) % len(loop["v"])], a)))
    for rec in state.all("DetailCurve", "SymbolicCurve"):
        if not rec.circle:
            check("a line has a length", length(sub(rec.b, rec.a)))


# ------------------------------------------------------------------ arrays and nested parts
def spread_arrays(state, note):
    for arr in state.all("LinearArray"):
        want = arr.count
        if arr.label is not None:
            want = state.value(arr.label)
        if want < 2:
            raise NotKnown("an array of %s" % want, "Autodesk's help allows 0 and 1; the rules keep it at 2 or more")
        first, last = [state.elements[arr.members[i]] for i in (0, -1)]
        locked = any(d.locked and any(r[1] == last.id for r in d.refs)
                     for d in state.all("Dimension") if d.sub == "align")
        if not locked:
            put(last, [place(first)[i] + arr.vector[i] for i in range(3)])
        a, b = place(first), place(last)
        if want != len(arr.members):
            for eid in arr.members[1:-1]:
                state.remove(arr.groups.pop(eid))
                state.remove(eid)
            middle = []
            for _ in range(want - 2):
                middle.append(copy_member(state, arr, first))
            arr.members = [first.id] + middle + [last.id]
            arr.count = want
        for i, eid in enumerate(arr.members):
            put(state.elements[eid], [a[k] + (b[k] - a[k]) * i / float(want - 1) for k in range(3)])
        arr.vector = sub(b, a)


def copy_member(state, arr, rec):
    new = pickle.loads(pickle.dumps(rec, 2))
    state.add(new)
    group = state.add(Rec("Group", members=[new.id]))
    arr.groups[new.id] = group.id
    for (eid, key), pid in list(state.assoc.items()):
        if eid == rec.id:
            state.assoc[(new.id, key)] = pid
    return new.id


def place(rec):
    if rec.cls != "FamilyInstance":
        raise NotKnown("an array of something other than a nested part")
    return list(rec.point)


def put(rec, p):
    rec.point = list(p)


def exchange(state, rec, symbol):
    """put another family in the place of a nested part. Links stay by name and locks by kind of reference, as in Revit on
    2026-12-26. A test can make it lose either: state.swap_loses."""
    old, new = rec.nested, state.elements[symbol.family].nested.copy()
    new.current = symbol.type_id
    lose = getattr(state, "swap_loses", None)
    links = [(old.params[k[1][1]], state.assoc.pop(k)) for k in list(state.assoc) if k[0] == rec.id and k[1][0] == "nested"]
    for inner, p in links:                           # all taken off first: the two families number their parameters alike
        q = new.param_named(inner.name)
        if lose != "links" and q is not None and q.instance and not q.formula and q.kind == inner.kind:
            state.assoc[(rec.id, ("nested", q.id))] = p
    rec.nested, rec.type, rec.name = new, symbol.id, symbol.name
    if lose == "locks":
        for d in state.all("Dimension"):
            if d.sub == "align" and any(r[1] == rec.id for r in d.refs):
                state.remove(d.id)


def drive(state, note):
    """family parameters -> the settings of elements and nested parts linked to them."""
    for (eid, key), pid in list(state.assoc.items()):
        rec, symbol = state.elements.get(eid), state.elements.get(state.value(pid)) if key[1] == "ELEM_TYPE_PARAM" else None
        if rec is not None and symbol is not None and rec.type != symbol.id:
            exchange(state, rec, symbol)
    for (eid, key), pid in state.assoc.items():
        rec = state.elements.get(eid)
        if rec is None:
            continue
        v = state.value(pid)
        if rec.cls == "FamilyInstance" and key[0] == "nested":
            inner = rec.nested
            p = inner.params[key[1]]
            for t in inner.types:
                inner.values[t.id][p.id] = v
            inner.unset.discard(p.id)
            inner.stale = True
        elif key[1] != "ELEM_TYPE_PARAM":
            rec.settings[key[1]] = v


def stay_on_plane(state, note):
    """a symbolic line goes with the plane its sketch was made on (assumed)."""
    for rec in state.all("SymbolicCurve"):
        on = state.elements.get(getattr(rec, "on", None))
        if on is None or state.lines_stay:
            continue
        ax, pos = (2, on.elevation) if on.cls == "Level" else (on.axis, on.pos)
        if ax is not None and abs(rec.a[ax] - pos) > TOL:
            note("whether a symbolic line follows the plane it is drawn on", "The first line on a plane that moves shows it")
            for p in [rec.a, rec.b] + (rec.circle or []) + ([rec.mid] if rec.mid else []):
                p[ax] = pos


def regenerate(state, note):
    if state.current is not None:
        state.work_formulas(note)
    drive(state, note)
    solve_planes(state, note)
    for e in state.all("FamilyInstance"):            # a 2D part lies on the plane it was placed on
        on = state.elements.get(getattr(e, "on", None))
        if on is not None:
            e.point[on.axis] = on.pos
    for rec in state.all("FamilyInstance"):
        regenerate(rec.nested, note)
    for rec in state.all("Extrusion"):
        for key, attr in (("EXTRUSION_START_PARAM", "start"), ("EXTRUSION_END_PARAM", "end")):
            if (rec.id, ("setting", key)) in state.assoc:
                setattr(rec, attr, rec.settings[key])
    stay_on_plane(state, note)
    follow(state, note)
    spread_arrays(state, note)
    check_edges(state)
    state.stale = False
