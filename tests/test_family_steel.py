# -*- coding: utf-8 -*-
"""Tests of lib/poche_family_steel.py, the tool that puts dashed steel lines on a leaf's face and links them to the door's switch, in the Revit simulator.
Passing here never means that it works in Revit."""
import io
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "lib")
sys.path[:0] = [os.path.join(HERE, "simulator"), LIB]
import simulate

if simulate.data_folder() is None:
    print("STEEL TESTS SKIPPED: no call list here. Set POCHE_SIM_DATA (see tests/simulator/README.md)")
    sys.exit(0)
import behaviours as B
import hosts
import leaves
import model as M
from model import Rec

CALLS, TEMPLATES = simulate.data()
work = tempfile.mkdtemp()
GO = os.path.join(work, "go.py")
with io.open(GO, "w", encoding="utf-8") as f:
    f.write(u"import poche_family_steel as S\nimport poche_family_listen as L\nLEAF, DOOR = S.leaf_is_offered(DOC), S.door_is_offered(DOC)\nif FAULT:\n    S.Job.judge = lambda self: [][0]\n"
            u"if JOB == 'leaf':\n    ITEMS = S.for_side(DOC, SIDE)\n    LACKING = S.lacking([n for n, _ in ITEMS])\n    OUT = S.put_in(DOC, ITEMS, FOLDER, u'test', listen=L.listen)\n"
            u"else:\n    INSIDE = S.look_inside(DOC)\n    OUT = S.connect(DOC, INSIDE, FOLDER, u'test', listen=L.listen)\nPAGE = S.page(OUT)\n"
            u"SIDES = [S.side_of(t) for t in ('Leaf-Left.rfa', 'Leaf-Right', 'Bright Leaf', 'Left or Right')]\n")
count, SWITCH = [0], "Show Steel Behind"


def go(job, state, side="left", fault=False, **change):
    sim = hosts.new_sim(CALLS, TEMPLATES["Generic Models"], "pyrevit")
    sim.state = state
    for k, v in change.items():
        setattr(sim, k, v)
    count[0] += 1
    names = {"DOC": sim.document, "JOB": job, "SIDE": side, "FAULT": fault, "FOLDER": os.path.join(work, str(count[0]))}
    ui = hosts.Plain(esc=lambda t: "%s" % t, header=lambda *a: " | ".join(a), stats=lambda items: str([i[:2] for i in items]))
    result = hosts.run_script(GO, sim, [LIB], names, watch=os.path.join(LIB, "poche_family_steel.py"), modules={"poche_ui": ui})
    if result.status in ("crashed", "not known") or not names.get("PAGE"):
        raise result.error
    assert not sim.open and not sim.behind, "a file is still open"
    return result.out["report"], names["PAGE"], sim.state, names


def yesno(s, value=0):
    p = B.add_param(s, SWITCH, "yesno", "GroupTypeId.Visibility", True)
    for t in s.types:
        s.values[t.id][p.id] = value
    s.unset.discard(p.id)
    return p


def drawing(extra=()):
    s = leaves.family(TEMPLATES["Detail Items"])
    for name, value in (("Leaf Width", 900), ("Leaf Height", 2000), ("Front Thickness", 20)) + tuple(extra):
        leaves.size(s, name, value)
    leaves.size(s, "Tube Size", 50, instance=False)
    leaves.size(s, "Inner Formula", 880, formula="Leaf Width - Front Thickness")
    s.add(Rec("DetailCurve", a=[0.0, 0.0, 0.0], b=[1.0, 2.0, 0.0], mid=None, circle=None, view_n=[0, 0, 1], settings={}, style=None, visibility=None))
    return s


def leaf(extra=(), loaded=("Steel Left", "Steel Left Braces", "Steel Right", "Steel Right Braces")):
    s = leaves.leaf(TEMPLATES, swings=())
    leaves.size(s, "Panel_Width", 1000)
    leaves.size(s, "Panel_Height", 2100)
    for n in loaded:
        B.load_family(s, "DET_Sample_" + n, drawing(extra))
    for rec in s.elements.values():
        rec.fresh = False
    return s


def lines(s):
    return [i for i in s.all("FamilyInstance") if i.nested.flat]


def put(s, name, inner, linked=None):
    B.load_family(s, name, inner)
    kind = s.all("FamilySymbol")[-1]
    one = s.add(Rec("FamilyInstance", name=kind.name, point=[0.0, 0.0, 0.0], type=kind.id, nested=inner.copy(), settings={}, visibility=None))
    one.fresh = False
    if linked:
        p = [q for q in one.nested.params.values() if q.name == SWITCH][0]
        s.assoc[(one.id, ("nested", p.id))] = linked.id
    return one


try:
    # both drawings of the open leaf's side go in: held twice, linked to the leaf's sizes, and seen when the switch is on
    r, page, state, names = go("leaf", leaf())
    assert r["result"] == "PASS" and r["kept"] and names["LEAF"] and not names["DOOR"] and not names["LACKING"], (r["break"], page)
    assert names["SIDES"] == ["left", "right", None, None], names["SIDES"]
    assert len(lines(state)) == 2 and len([d for d in state.all("Dimension") if d.sub == "align" and d.locked]) == 4
    switch, = [p for p in state.params.values() if p.name == SWITCH]
    assert switch.instance and switch.kind == "yesno" and state.value(switch.id) == 0
    hosts_of = sorted(state.params[p].name for p in state.assoc.values())
    assert hosts_of == ["Front Thickness"] * 2 + ["Panel_Height"] * 2 + ["Panel_Width"] * 2 + [SWITCH] * 2, hosts_of
    cases = [c["name"] for c in r["cases"]]
    assert cases[:4] == ["as it is", SWITCH + " on", SWITCH + " off", "Panel_Width +50"], cases
    assert len(cases) == 18 and "after Revit kept it" in cases[-1], cases
    assert "Save the panel" in page and "Drawings placed" in page, page
    assert dict((p.name, round(state.value(p.id) / M.MM)) for p in state.params.values() if p.name.startswith("Panel_")) == {"Panel_Width": 1000, "Panel_Height": 2100}
    # a second time there is nothing to do, and nothing changes
    r, page, state, _ = go("leaf", state)
    assert r["result"] == "BROKE" and r["undone"] and "already" in r["break"]["error"] and len(lines(state)) == 2, r["break"]
    # one of the two isn't loaded
    assert go("leaf", leaf(loaded=("Steel Left",)))[3]["LACKING"] == ["DET_Sample_Steel Left Braces"]

    # whatever goes wrong, all of it is undone, the new switch too
    clean = lambda s: not lines(s) and not s.assoc and not [p for p in s.params.values() if p.name == SWITCH]
    r, page, state, _ = go("leaf", leaf(extra=(("Unknown Size", 5),)))
    assert r["result"] == "BROKE" and clean(state) and "no size called 'Unknown Size'" in r["break"]["words"] and "Nothing in the family was changed" in page, r["break"]
    r, page, state, _ = go("leaf", leaf(), fault=True)
    assert r["result"] == "BROKE" and r["undone"] and clean(state), r["break"]
    r, page, state, _ = go("leaf", leaf(), posted=[("Error", "Constraints are not satisfied.")])
    assert r["result"] == "BROKE" and not r["kept"] and clean(state), r["break"]

    # the door: the panel gets the switch, the steel with its old lines loses it
    def door(with_lines=True):
        s = leaves.family(TEMPLATES["Generic Models"])
        mine = yesno(s)
        panel = leaf()
        if with_lines:
            panel = go("leaf", panel)[2]
        else:
            yesno(panel)
        frame = leaves.family(TEMPLATES["Generic Models"])
        yesno(frame, 1)
        return s, mine, put(s, "GEN_Sample Leaf-Left", panel), put(s, "GEN_Sample Frame", frame, mine)

    s, mine, panel, frame = door()
    r, page, state, names = go("door", s)
    assert names["DOOR"] and names["INSIDE"] == {"GEN_Sample Leaf-Left": True, "GEN_Sample Frame": False}, names["INSIDE"]
    assert r["result"] == "PASS" and [k[0] for k in state.assoc if state.assoc[k] == mine.id] == [panel.id], (r["break"], state.assoc)
    assert len(r["cases"]) == 6 and "Panels linked" in page and "tick " + SWITCH in page, page
    r, page, state, _ = go("door", state)            # the same again
    assert r["result"] == "PASS", r["break"]
    # panels without the lines, or one that can't be read: nothing is touched
    s, mine, panel, frame = door(False)
    r, page, state, _ = go("door", s)
    assert r["result"] == "BROKE" and "No panel" in r["break"]["error"] and [k[0] for k in state.assoc] == [frame.id], r["break"]
    s, mine, panel, frame = door()
    r, page, state, _ = go("door", s, locked_families=("GEN_Sample Frame",))
    assert r["result"] == "BROKE" and "look inside" in r["break"]["error"] and [k[0] for k in state.assoc] == [frame.id], r["break"]
    print("STEEL PASSED")
finally:
    shutil.rmtree(work)
