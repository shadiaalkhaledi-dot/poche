# -*- coding: utf-8 -*-
import io, math, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import poche_rooms as R

# a CAD frame in mm, rotated 37 degrees and shifted against Revit (feet)
ang, k, shift = math.radians(37.0), 1 / 304.8, (120.5, -88.25)
def to_revit(x, y):
    c, s = math.cos(ang), math.sin(ang)
    return (k * (c * x - s * y) + shift[0], k * (s * x + c * y) + shift[1])

# grids: an arc (lettered) and two radial lines (numbered) around one centre, in both frames
C = (-150000.0, -200000.0)
arcA_cad = ("arc", C, 224790.0)
def radial(theta, f=lambda x, y: (x, y)):
    p0 = f(*C); p1 = f(C[0] + math.cos(theta) * 1000, C[1] + math.sin(theta) * 1000)
    return ("line", p0, (p1[0] - p0[0], p1[1] - p0[1]))
g86_cad, g74_cad = radial(math.radians(60)), radial(math.radians(20))
arcA_rvt = ("arc", to_revit(*C), 224790.0 * k)
g86_rvt, g74_rvt = radial(math.radians(60), to_revit), radial(math.radians(20), to_revit)

near_cad = (C[0] + 224790 * 0.5, C[1] + 224790 * 0.8)
p1c = R.grid_point(g86_cad, arcA_cad, near=near_cad)
p2c = R.grid_point(g74_cad, arcA_cad, near=(C[0] + 224790 * 0.9, C[1] + 224790 * 0.3))
p1r = R.grid_point(g86_rvt, arcA_rvt, near=to_revit(*near_cad))
p2r = R.grid_point(g74_rvt, arcA_rvt, near=to_revit(C[0] + 224790 * 0.9, C[1] + 224790 * 0.3))
assert math.hypot(*[a - b for a, b in zip(to_revit(*p1c), p1r)]) < 1e-6
sim = R.fit([(p1c, p1r), (p2c, p2r)])
for pt in [(-242788.0, -47744.0), (-235624.0, -85532.0)]:
    got, want = sim.apply(*pt), to_revit(*pt)
    assert math.hypot(got[0] - want[0], got[1] - want[1]) < 1e-6
assert abs(sim.rotation_deg - 37.0) < 1e-6
ok, msg = R.check_scale(sim, 4); assert ok, msg
ok, msg = R.check_scale(sim, 6); assert not ok
print("GEOMETRY + FIT PASSED", msg[:40])

# the file POCHEROOMS writes
p = os.path.join(tempfile.gettempdir(), "t_poche_rooms.csv")
io.open(p, "w", encoding="utf-8").write(u'''#poche-rooms,1
#source,20241127_04mez-aa.dwg
#units,4
#level,MEZZANINE
#ref,A/86,-12.5,40.25
#ref,K/74,100,-3
number,name,x,y,layer
M74C01,MECH,-242788.1,-47744.2,A-FLOR-RMNM
"M70D02","DATA, MAIN",-238178,-95536,A-FLOR-RMNM
''')
meta, rows = R.read_rooms_file(p)
assert meta["units"] == 4 and meta["level"] == "MEZZANINE" and len(meta["refs"]) == 2
assert meta["refs"][0] == ("A/86", -12.5, 40.25)
assert rows[1]["name"] == "DATA, MAIN" and rows[0]["x"] == -242788.1
assert R.split_grid_names("A/86") == ("A", "86") and R.split_grid_names("K 74") == ("K", "74")
lp = os.path.join(tempfile.gettempdir(), "t_list.csv")
io.open(lp, "w", encoding="utf-8").write(u"Number,Name,Level\nM74C07,Data Room,Mezzanine\nD80D01,Data Room,Departures\n")
assert R.read_room_list(lp)[1] == ("D80D01", "Data Room", "Departures")
print("FILES PASSED")

# ---- three clicked room numbers: affine fit, mirror detected ----------------------------
def mirror_revit(x, y):
    X, Y = to_revit(x, y)
    return (-X + 500.0, Y)
cad_pts = [("M81F02", -278049.0, 13406.0), ("M70D03", -241987.0, -97105.0), ("M77D01", -255839.0, -23142.0),
           ("M74C01", -242788.0, -47744.0), ("M71C01", -235624.0, -85532.0)]
three = R.spread_three(cad_pts)
assert set(t[0] for t in three) >= {"M81F02", "M70D03"}
aff = R.fit_affine([((x, y), mirror_revit(x, y)) for key, x, y in three])
for key, x, y in cad_pts:
    got, want = aff.apply(x, y), mirror_revit(x, y)
    assert math.hypot(got[0] - want[0], got[1] - want[1]) < 1e-6
assert aff.mirrored and abs(aff.scale - 1 / 304.8) < 1e-9
aff2 = R.fit_affine([((x, y), to_revit(x, y)) for key, x, y in three])
assert not aff2.mirrored and abs(aff2.rotation_deg - 37.0) < 1e-6
print("THREE-POINT FIT PASSED")

# ---- door openings get bridged; corners and parallel faces do not --------------------------
walls = [(0, 0, 4, 0), (5.5, 0, 10, 0),        # face with a 1.5 door gap
         (0, 0.2, 4, 0.2), (5.5, 0.2, 10, 0.2),  # other face of the same wall
         (10, 0, 10, 8),                         # corner (shared end: not loose)
         (0, 8, 3, 8), (20, 8, 30, 8)]           # 17 apart: too far
br = R.bridge_gaps(walls, max_gap=1.8)
got = sorted(tuple(round(v, 2) for v in b) for b in br)
assert got == [(4, 0, 5.5, 0), (4, 0.2, 5.5, 0.2)], got
assert R.bridge_gaps([(0, 0, 4, 0), (5, 1, 9, 1)], max_gap=1.8) == []      # offset lines: no bridge
print("DOOR GAPS PASSED")
