# -*- coding: utf-8 -*-
"""Poché rooms: the pure-Python half of Rooms from CAD (testable without Revit).

  read_rooms_file(path) -> (meta, rows)       the file POCHEROOMS writes in AutoCAD
  read_room_list(path)  -> [(number, name, level)]   an optional list of rooms to place
  grid_point(g1, g2)    -> (x, y)             intersection of two grids (lines or arcs)
  fit(pairs)            -> Similarity          CAD -> Revit from two matching points
  check_scale(sim, units) -> (ok, message)

A grid here is ("line", (x0, y0), (dx, dy)) or ("arc", (cx, cy), radius).
"""
import cmath
import io
import math

UNIT_FT = {  # AutoCAD INSUNITS -> feet per drawing unit
    1: 1.0 / 12, 2: 1.0, 4: 1.0 / 304.8, 5: 1.0 / 30.48, 6: 1.0 / 0.3048,
}
UNIT_NAME = {0: u"unitless", 1: u"inches", 2: u"feet", 4: u"millimetres", 5: u"centimetres", 6: u"metres"}


def _u(t):
    try:
        return unicode(t)  # noqa: F821 (IronPython)
    except NameError:
        return u"%s" % t


def _csv_split(line):
    out, cur, q, i = [], u"", False, 0
    while i < len(line):
        c = line[i]
        if q:
            if c == u'"' and i + 1 < len(line) and line[i + 1] == u'"':
                cur += u'"'
                i += 1
            elif c == u'"':
                q = False
            else:
                cur += c
        elif c == u'"':
            q = True
        elif c == u",":
            out.append(cur)
            cur = u""
        else:
            cur += c
        i += 1
    out.append(cur)
    return out


def _read_lines(path):
    raw = io.open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc).splitlines()
        except Exception:
            pass
    return []


def read_rooms_file(path):
    """meta: {source, units(int), level, refs:[(name, x, y)]}; rows: [{number, name, x, y, layer}]"""
    meta = {u"source": u"", u"units": 0, u"level": u"", u"refs": []}
    rows, header = [], None
    for line in _read_lines(path):
        if not line.strip():
            continue
        cells = _csv_split(line)
        key = cells[0].strip().lower()
        if key.startswith(u"#"):
            k = key[1:]
            if k == u"ref" and len(cells) >= 4:
                meta[u"refs"].append((cells[1].strip(), float(cells[2]), float(cells[3])))
            elif k == u"units":
                try:
                    meta[u"units"] = int(float(cells[1]))
                except Exception:
                    pass
            elif k in (u"source", u"level") and len(cells) > 1:
                meta[k] = cells[1].strip()
            continue
        if header is None:
            header = [c.strip().lower() for c in cells]
            continue
        r = dict(zip(header, cells))
        try:
            rows.append({u"number": r.get(u"number", u"").strip(), u"name": r.get(u"name", u"").strip(),
                         u"x": float(r[u"x"]), u"y": float(r[u"y"]), u"layer": r.get(u"layer", u"")})
        except Exception:
            continue
    return meta, rows


def read_room_list(path):
    """A list of rooms to place: columns number, name, (level). xlsx or csv."""
    if path.lower().endswith(u".xlsx"):
        import poche_xlsx as X
        headers, data = X.read_table(path)
    else:
        lines = [_csv_split(l) for l in _read_lines(path) if l.strip()]
        headers, data = (lines[0], lines[1:]) if lines else ([], [])
    h = [(_u(x)).strip().lower() for x in headers]

    def col(*names):
        for n in names:
            if n in h:
                return h.index(n)
        return None
    ci, cn, cl = col(u"number", u"room number", u"no"), col(u"name", u"room name"), col(u"level")
    if ci is None:
        raise ValueError(u"The list needs a 'number' column.")
    out = []
    for r in data:
        r = list(r) + [u""] * len(h)
        num = _u(r[ci]).strip()
        if num:
            out.append((num, _u(r[cn]).strip() if cn is not None else u"",
                        _u(r[cl]).strip() if cl is not None else u""))
    return out


# ---- geometry ---------------------------------------------------------------------
def _line_line(p, d, q, e):
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-12:
        return []
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return [(p[0] + t * d[0], p[1] + t * d[1])]


def _line_circle(p, d, c, r):
    fx, fy = p[0] - c[0], p[1] - c[1]
    a = d[0] * d[0] + d[1] * d[1]
    b = 2 * (fx * d[0] + fy * d[1])
    cc = fx * fx + fy * fy - r * r
    disc = b * b - 4 * a * cc
    if disc < 0:
        return []
    s = math.sqrt(disc)
    return [(p[0] + t * d[0], p[1] + t * d[1]) for t in ((-b - s) / (2 * a), (-b + s) / (2 * a))]


def _circle_circle(c1, r1, c2, r2):
    dx, dy = c2[0] - c1[0], c2[1] - c1[1]
    d = math.hypot(dx, dy)
    if d < 1e-9 or d > r1 + r2 or d < abs(r1 - r2):
        return []
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(r1 * r1 - a * a, 0))
    mx, my = c1[0] + a * dx / d, c1[1] + a * dy / d
    return [(mx + h * dy / d, my - h * dx / d), (mx - h * dy / d, my + h * dx / d)]


def grid_point(g1, g2, near=None):
    """Intersection of two grids on their full (unbounded) geometry.
    Where there are two answers (line through an arc), the one nearest `near`
    (e.g. the middle of the drawn grid line) wins."""
    k1, k2 = g1[0], g2[0]
    if k1 == u"line" and k2 == u"line":
        pts = _line_line(g1[1], g1[2], g2[1], g2[2])
    elif k1 == u"line" and k2 == u"arc":
        pts = _line_circle(g1[1], g1[2], g2[1], g2[2])
    elif k1 == u"arc" and k2 == u"line":
        pts = _line_circle(g2[1], g2[2], g1[1], g1[2])
    else:
        pts = _circle_circle(g1[1], g1[2], g2[1], g2[2])
    if not pts:
        return None
    if near is None or len(pts) == 1:
        return pts[0]
    return min(pts, key=lambda q: math.hypot(q[0] - near[0], q[1] - near[1]))


class Similarity(object):
    """w = a*z + b on complex numbers: rotation + uniform scale + shift (no mirror)."""

    def __init__(self, a, b):
        self.a, self.b = a, b

    @property
    def scale(self):
        return abs(self.a)

    @property
    def rotation_deg(self):
        return math.degrees(cmath.phase(self.a))

    def apply(self, x, y):
        w = self.a * complex(x, y) + self.b
        return w.real, w.imag


def fit(pairs):
    """pairs: [((cad_x, cad_y), (revit_x, revit_y)), ...] -> Similarity (first two pairs)."""
    (z1, w1), (z2, w2) = [(complex(*c), complex(*r)) for c, r in pairs[:2]]
    if abs(z2 - z1) < 1e-9:
        raise ValueError(u"The two CAD reference points are the same point.")
    a = (w2 - w1) / (z2 - z1)
    return Similarity(a, w1 - a * z1)


def check_scale(sim, units):
    """(ok, message): compares the fitted scale with the drawing's units."""
    want = UNIT_FT.get(units)
    got = sim.scale
    if not want:
        return True, u"Drawing units not set; scale taken from the grid points (1 unit = %.5f ft)." % got
    err = abs(got - want) / want
    name = UNIT_NAME.get(units, u"units")
    if err <= 0.02:
        return True, u"Units check: %s, off by %.2f%%." % (name, err * 100)
    return False, (u"The grid points give 1 unit = %.5f ft, but the drawing is in %s (%.5f ft). "
                   u"The grid names may not match between AutoCAD and Revit." % (got, name, want))


def split_grid_names(text):
    """'A/86' -> ('A', '86'); also accepts 'A-86', 'A x 86', 'A,86'."""
    for sep in (u"/", u"\\", u" x ", u",", u"-", u" "):
        if sep in text:
            a, b = text.split(sep, 1)
            if a.strip() and b.strip():
                return a.strip(), b.strip()
    return None


class Affine(object):
    """x' = a x + b y + c ; y' = d x + e y + f  (any rotation, scale, mirror)."""

    def __init__(self, m):
        self.m = m

    def apply(self, x, y):
        a, b, c, d, e, f = self.m
        return a * x + b * y + c, d * x + e * y + f

    @property
    def scale(self):
        a, b, c, d, e, f = self.m
        return math.sqrt(abs(a * e - b * d))

    @property
    def mirrored(self):
        a, b, c, d, e, f = self.m
        return (a * e - b * d) < 0

    @property
    def rotation_deg(self):
        a, b, c, d, e, f = self.m
        return math.degrees(math.atan2(d, a))


def _solve3(M, v):
    """3x3 linear solve (Cramer)."""
    def det(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    D = det(M)
    if abs(D) < 1e-12:
        raise ValueError(u"The three points are in a line; pick rooms spread apart.")
    out = []
    for i in range(3):
        Mi = [row[:] for row in M]
        for r in range(3):
            Mi[r][i] = v[r]
        out.append(det(Mi) / D)
    return out


def fit_affine(pairs):
    """pairs: [((cad_x, cad_y), (revit_x, revit_y)) x3+] -> Affine (least squares when more than 3)."""
    # normal equations on [x y 1]
    S = [[0.0] * 3 for _ in range(3)]
    bx, by = [0.0] * 3, [0.0] * 3
    for (x, y), (X, Y) in pairs:
        r = (x, y, 1.0)
        for i in range(3):
            for j in range(3):
                S[i][j] += r[i] * r[j]
            bx[i] += r[i] * X
            by[i] += r[i] * Y
    a, b, c = _solve3(S, bx)
    d, e, f = _solve3(S, by)
    return Affine((a, b, c, d, e, f))


def spread_three(points):
    """Pick 3 of [(key, x, y)] far apart: the farthest pair, then the one farthest from their line."""
    if len(points) < 3:
        return points
    best, pair = -1, None
    for i in range(len(points)):
        for j in range(i + 1, len(points)):
            d = math.hypot(points[i][1] - points[j][1], points[i][2] - points[j][2])
            if d > best:
                best, pair = d, (points[i], points[j])
    p, q = pair
    dx, dy = q[1] - p[1], q[2] - p[2]
    L = math.hypot(dx, dy) or 1.0
    third = max((t for t in points if t not in pair), key=lambda t: abs((t[1] - p[1]) * dy - (t[2] - p[2]) * dx) / L)
    return [p, third, q]


def bridge_gaps(lines, max_gap, ang_tol_deg=4.0, off_tol=None):
    """Close door openings in traced wall lines.
    lines: [(x0, y0, x1, y1)]. A wall face that stops at a door and carries on after it
    leaves two loose ends facing each other on one straight line. Each such pair, at most
    max_gap apart, gets a bridging segment. Returns the new segments."""
    import collections
    off_tol = off_tol if off_tol is not None else max_gap * 0.03
    key = lambda x, y: (round(x, 3), round(y, 3))
    deg = collections.Counter()
    for x0, y0, x1, y1 in lines:
        deg[key(x0, y0)] += 1
        deg[key(x1, y1)] += 1
    ends = []      # loose ends: (x, y, ux, uy) with (ux, uy) pointing out of the line, into the gap
    for x0, y0, x1, y1 in lines:
        L = math.hypot(x1 - x0, y1 - y0)
        if L < 1e-9:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        if deg[key(x1, y1)] == 1:
            ends.append((x1, y1, ux, uy))
        if deg[key(x0, y0)] == 1:
            ends.append((x0, y0, -ux, -uy))
    cos_tol = math.cos(math.radians(ang_tol_deg))
    used, out = set(), []
    for i, (ax, ay, aux, auy) in enumerate(ends):
        if i in used:
            continue
        best, bd = None, max_gap
        for j, (bx, by, bux, buy) in enumerate(ends):
            if j == i or j in used:
                continue
            dx, dy = bx - ax, by - ay
            d = math.hypot(dx, dy)
            if d < 1e-6 or d > bd:
                continue
            # b must lie ahead of a, on a's line, and point back at a
            if (dx * aux + dy * auy) / d < cos_tol or (aux * bux + auy * buy) > -cos_tol:
                continue
            if abs(dx * auy - dy * aux) > off_tol:
                continue
            best, bd = j, d
        if best is not None:
            used.update((i, best))
            out.append((ax, ay, ends[best][0], ends[best][1]))
    return out
