# -*- coding: utf-8 -*-
"""Tests of lib/poche_family_lines.py, the tool that places elevation lines in a door, in the Revit simulator. Passing here never means that it works in Revit."""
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
    print("LINES TESTS SKIPPED: no call list here. Set POCHE_SIM_DATA (see tests/simulator/README.md)")
    sys.exit(0)
import behaviours
import hosts
import leaves
import model as M

CALLS, TEMPLATES = simulate.data()
work = tempfile.mkdtemp()
GO = os.path.join(work, "go.py")
with io.open(GO, "w", encoding="utf-8") as f:
    f.write(u"import poche_family_lines as S\nimport poche_family_listen as L\nif FAULT:\n    S.Lines.test = lambda self, when='': [][0]\nOFFERED = S.is_offered(DOC)\n"
            u"OUT = S.put_in(DOC, S.items(DOC)[0], FOLDER, u'test', listen=L.listen) if OFFERED else None\nPAGE = OUT and S.page(OUT)\n")
count = [0]


def go(state=None, fault=False, **change):
    """(report, page, finished family)"""
    sim = hosts.new_sim(CALLS, TEMPLATES["Generic Models"], "pyrevit")
    sim.state, sim.no_lines = state or leaves.pair(TEMPLATES), True      # the made-up lines don't follow their sizes
    for k, v in change.items():
        setattr(sim, k, v)
    count[0] += 1
    names = {"DOC": sim.document, "FOLDER": os.path.join(work, str(count[0])), "FAULT": fault}
    ui = hosts.Plain(esc=lambda t: "%s" % t, header=lambda *a: " | ".join(a), stats=lambda items: str([i[:2] for i in items]))
    result = hosts.run_script(GO, sim, [LIB], names, watch=os.path.join(LIB, "poche_family_lines.py"), modules={"poche_ui": ui})
    if result.status in ("crashed", "not known") or not names.get("PAGE"):
        raise result.error or AssertionError("not offered")
    assert not sim.windows and not sim.open and len(os.listdir(names["FOLDER"])) == 2, (sim.windows, os.listdir(names["FOLDER"]))
    return result.out["report"], names["PAGE"], sim.state


def in_it(state):
    return [i for i in state.all("FamilyInstance") if i.nested.flat]


def told(r):
    return dict((q["asked"], q["answer"]) for q in r["learned"])


def untouched(state):
    return not in_it(state) and not state.assoc and not [p for p in state.all("ReferencePlane") if p.name.startswith("Elevation")] and not state.param_named("Show Pivot Axis")


try:
    # placed in front of the face, locked twice, linked, and every size put back
    r, page, state = go()
    assert r["result"] == "PASS" and r["kept"] and r["shown"], (r["break"], page)
    one, = in_it(state)
    assert [round(v / M.MM, 2) for v in one.point] == [0, -5, 40] and one.frame[:2] == ((0, 1), (2, 1)), (one.point, one.frame)
    locks = [d for d in state.all("Dimension") if d.sub == "align"]
    assert len(locks) == 2 and all(d.locked for d in locks) and len(state.assoc) == 9, state.assoc
    now = dict((p.name, state.value(p.id)) for p in state.params.values())
    assert round(now["Panel_Height"] / M.MM, 3) == 2000 and now["Door Offset"] == 0 and now["Show Opening Lines"] == now["Show Pivot Axis"] == now["Show Steel Behind"] == 1, now
    assert len(r["cases"]) == 30 and not [c for c in r["cases"] if c["faults"]] and [c for c in r["cases"] if c["numbers"] == {"Key Height": 610}], [c["name"] for c in r["cases"]]
    # the frame's own steel size is taken over, and said to stay
    assert told(r)["Steel Size"] == "was 50, now 60 as in GEN_Sample Frame" and "Steel Size, 60, the same as in the door's frame" in page and "Axis Overrun" not in page, page
    assert "Hidden in plan" not in page and "Look at the lines yourself" in page and "save the door" in page and "don't move with" not in page, page

    # its lines are compared with the door's planes: these stay where they are, so the first new size is a fault
    r, page, state = go(no_lines=False)
    assert r["result"] == "BROKE" and untouched(state) and "leaves wider" in r["break"]["words"] and "opening line, left leaf, top, should be at 1050.00, 2040.00" in r["break"]["words"], r["break"]

    # a door without the inset, and one with a steel size of its own
    r, page, state = go(leaves.pair(TEMPLATES, leave_out=("Backer Back Formula",)))
    assert r["result"] == "PASS" and len(state.assoc) == 8 and "Steel Inset, 20, no part" in page, page
    state = leaves.pair(TEMPLATES)
    leaves.size(state, "Steel Size", 55)
    r, page, state = go(state)
    assert r["result"] == "PASS" and len(state.assoc) == 10 and "Steel Size: Steel Size" in r["follows"] and not [f for f in r["fixed"] if f.startswith("Steel Size")], r["follows"]

    # it stays behind when the door moves: taken as the last way, and said
    r, page, state = go(stays_put=True)
    assert r["result"] == "PASS" and "They don't move with Door Offset" in page and "staying behind" in str(r["learned"]), page

    # what stops it, with nothing left behind
    for state, words in ((leaves.pair(TEMPLATES, width2=900), "The leaves are 1000 and 900 wide"), (leaves.pair(TEMPLATES, leave_out=("Key_Height",)), "This door doesn't have: Key_Height.")):
        r, page, state = go(state)
        assert r["result"] == "BROKE" and words in r["break"]["error"] and untouched(state) and "Nothing in the door was changed" in page, r["break"]
    deny = lambda end, words: lambda member, args: words if member.endswith(end) else None
    for change, words in ((dict(deny=deny("NewAlignment", "No lock here.")), "No lock here."), (dict(deny=deny("NewDimension", "No size here.")), "No size here."),
                          (dict(deny=deny("AssociateElementParameterToFamilyParameter", "No link here.")), "No link here."), (dict(flat_ways=()), "Revit took no way"),
                          (dict(posted=[("Error", "Constraints are not satisfied.")]), "Constraints are not satisfied.")):
        r, page, state = go(**change)
        assert r["result"] == "BROKE" and r["undone"] and untouched(state) and words in r["break"]["words"], (words, r["break"])
    r, page, state = go(fault=True)
    assert r["break"]["error"] == "list index out of range" and r["break"]["lines"] and untouched(state), r["break"]

    # not shown is no pass
    r, page, state = go(vanishes=lambda s, rec: rec.cls == "FamilyInstance" and rec.nested.flat)
    assert r["result"] == "INCOMPLETE" and "the elevation doesn't show them" in page, page
    # never twice, and only offered with the item loaded
    r, page, state = go(state)
    assert "in this door already" in r["break"]["error"] and len(in_it(state)) == 1, r["break"]
    try:
        go(leaves.pair(TEMPLATES, items=()))
        raise RuntimeError("it was offered")
    except AssertionError as ex:
        assert "not offered" in str(ex)
    print("LINES PASSED")
finally:
    shutil.rmtree(work)
