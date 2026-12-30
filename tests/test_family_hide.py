# -*- coding: utf-8 -*-
"""Tests of lib/poche_family_hide.py, the tool that hides a door in plan and leaves the panels with a swing alone, in the Revit simulator.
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
    print("HIDING TESTS SKIPPED: no call list here. Set POCHE_SIM_DATA (see tests/simulator/README.md)")
    sys.exit(0)
import hosts
import leaves

CALLS, TEMPLATES = simulate.data()
work = tempfile.mkdtemp()
GO = os.path.join(work, "go.py")
with io.open(GO, "w", encoding="utf-8") as f:
    f.write(u"import poche_family_hide as H\nimport poche_family_listen as L\nOFFERED = H.is_offered(DOC)\nINSIDE = H.look_inside(DOC)\nSORTED = H.sort(DOC, INSIDE)\n"
            u"OUT = H.hide(DOC, INSIDE, FOLDER, u'test', listen=L.listen)\nPAGE = H.page(OUT)\n")
count = [0]


def go(state=None, **change):
    """(report, page, finished family, the names the script left)"""
    sim = hosts.new_sim(CALLS, TEMPLATES["Generic Models"], "pyrevit")
    sim.state = state or leaves.door(TEMPLATES)
    for k, v in change.items():
        setattr(sim, k, v)
    count[0] += 1
    names = {"DOC": sim.document, "FOLDER": os.path.join(work, str(count[0]))}
    ui = hosts.Plain(esc=lambda t: "%s" % t, header=lambda *a: " | ".join(a), stats=lambda items: str([i[:2] for i in items]))
    result = hosts.run_script(GO, sim, [LIB], names, watch=os.path.join(LIB, "poche_family_hide.py"), modules={"poche_ui": ui})
    if result.status in ("crashed", "not known") or not names.get("PAGE"):
        raise result.error
    assert not sim.open and not sim.behind, "a file is still open"
    return result.out["report"], names["PAGE"], sim.state, names


def numbers(state):
    return dict((state.elements[state.elements[i.type].family].name, i.settings.get("GEOM_VISIBILITY_PARAM")) for i in state.all("FamilyInstance"))


def told(r):
    return dict((q["asked"], q["answer"]) for q in r["learned"])


LEFT, RIGHT, STRIP = "GEN_Sample Leaf-Left", "GEN_Sample Leaf-Right", "GEN_Sample Strip"
try:
    # everything goes but the two leaves, and nothing is left of the solid that showed how
    r, page, state, names = go()
    assert r["result"] == "PASS" and r["kept"] and r["hidden"] == 3 and names["OFFERED"], (r["break"], page)
    assert numbers(state) == {LEFT: None, RIGHT: None, STRIP: 57406 - 18}, numbers(state)
    assert not state.all("Extrusion") and told(r)["solids and parts hidden in plan"] == "3 of 3" and told(r)["hidden"] == "3 x GEN_Sample Strip", told(r)
    assert told(r)["left alone, for the swing inside"] == "%s, %s" % (LEFT, RIGHT) and "only the swings should show" in page and "Look at this" not in page, page
    # the same again changes nothing, and the door's own solids go too
    r, page, state, _ = go(state)
    assert r["result"] == "PASS" and numbers(state)[STRIP] == 57406 - 18
    r, page, state, _ = go(leaves.door(TEMPLATES, solids=2))
    assert r["hidden"] == 5 and not [e for e in state.all("Extrusion") if e.visibility["_IsShownInTopBottom"] or e.visibility["_IsShownInPlanRCPCut"]], r["break"]

    # a leaf that can't be read, or is open for editing, is never hidden: it is a step by hand
    for change in (dict(locked_families=(RIGHT,)), dict(edited_families=(RIGHT,))):
        r, page, state, names = go(**change)
        assert names["SORTED"][2] == [RIGHT] and numbers(state) == {LEFT: None, RIGHT: None, STRIP: 57406 - 18}, numbers(state)
        assert "unless it is a panel with a swing" in page and RIGHT in page and told(r)["solids and parts hidden in plan"] == "3 of 4", page
    # Revit won't take the number: nothing is claimed, nothing stays
    r, page, state, _ = go(all_ticked="always")
    assert r["result"] == "BROKE" and r["undone"] and not [i for i in state.all("FamilyInstance") if i.settings] and "Nothing was hidden" in page, page
    # Revit posts an error when it keeps the change
    r, page, state, _ = go(posted=[("Error", "Constraints are not satisfied.")])
    assert r["result"] == "BROKE" and not r["kept"] and not [i for i in state.all("FamilyInstance") if i.settings], r["break"]
    # a leaf by itself, with its own swing in it, is no door
    state = [e for e in leaves.door(TEMPLATES).all("Family") if e.name == LEFT][0].nested
    assert not go(state)[3]["OFFERED"]
    print("HIDING PASSED")
finally:
    shutil.rmtree(work)
