# -*- coding: utf-8 -*-
"""Tests of lib/poche_family_swing.py, the tool that places a plan swing in a door leaf, in the Revit simulator. Passing here never means that it works in Revit."""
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
    print("SWING TESTS SKIPPED: no call list here. Set POCHE_SIM_DATA (see tests/simulator/README.md)")
    sys.exit(0)
import behaviours
import hosts
import leaves
import model as M

CALLS, TEMPLATES = simulate.data()
work = tempfile.mkdtemp()
GO = os.path.join(work, "go.py")
with io.open(GO, "w", encoding="utf-8") as f:
    f.write(u"import poche_family_swing as S\nimport poche_family_listen as L\nif FAULT:\n    S.Work.test = lambda self: [][0]\nif HIDING:\n    S.Work.hide_solid = lambda self, e: [][0]\nOFFERED = S.is_offered(DOC)\n"
            u"OUT = S.put_in(DOC, S.swings(DOC)[0], END, HIDE, FOLDER, u'test', listen=L.listen) if OFFERED else None\nPAGE = OUT and S.page(OUT)\n"
            u"if CHECK:\n    OUT = S.check_it(DOC, FOLDER + u'c', u'test')\n    PAGE = S.page(OUT)\nGUESSED = dict((t, S.guess(t)) for t in TITLES)\n")
TITLES = ("Leaf-Left", "Leaf-Right.rfa", "Leaf Right Swing trial", "Bright Leaf", "Left or Right")
count = [0]


def go(end="start", hide=True, state=None, fault=False, hiding_fault=False, check=False, **change):
    """(report, page, finished family, the simulated Revit)"""
    sim = hosts.new_sim(CALLS, TEMPLATES["Generic Models"], "pyrevit")
    sim.state = state or leaves.leaf(TEMPLATES)
    for k, v in change.items():
        setattr(sim, k, v)
    count[0] += 1
    names = {"DOC": sim.document, "END": end, "HIDE": hide, "FOLDER": os.path.join(work, str(count[0])), "TITLES": TITLES, "FAULT": fault, "HIDING": hiding_fault, "CHECK": check}
    ui = hosts.Plain(esc=lambda t: "%s" % t, header=lambda *a: " | ".join(a), stats=lambda items: str([i[:2] for i in items]))
    result = hosts.run_script(GO, sim, [LIB], names, watch=os.path.join(LIB, "poche_family_swing.py"), modules={"poche_ui": ui})
    if result.status in ("crashed", "not known") or not names.get("PAGE"):
        raise result.error or AssertionError("not offered")
    go.guessed = names["GUESSED"]
    assert not sim.windows and not sim.open and len(os.listdir(names["FOLDER"])) == 2, (sim.windows, os.listdir(names["FOLDER"]))
    return result.out["report"], names["PAGE"], sim.state, sim


def in_it(state):
    return [i for i in state.all("FamilyInstance") if i.nested.flat]


def told(r):
    return dict((q["asked"], q["answer"]) for q in r["learned"])


def untouched(state):
    """nothing of the tool is left."""
    return not in_it(state) and not [d for d in state.all("Dimension") if d.sub == "align"] and not state.assoc and not [
        s for s in state.all("Extrusion", "FamilyInstance") if s.visibility or s.settings]


try:
    # both hands: placed at the hinge, locked twice, linked twice, and every size put back
    for end, x, way in (("start", 0, 1), ("end", 1000, -1)):
        r, page, state, sim = go(end)
        assert r["result"] == "PASS" and r["kept"], (r["break"], page)
        one, = in_it(state)
        assert abs(one.point[0] / M.MM - x) < 0.01 and abs(one.point[1]) < 1e-6 and one.frame[0] == (0, way) and one.frame[1] == (1, 1), (one.point, one.frame)
        locks = [d for d in state.all("Dimension") if d.sub == "align"]
        assert len(locks) == 2 and all(d.locked for d in locks) and len(state.assoc) == 2
        assert dict((p.name, round(state.value(p.id) / M.MM, 3)) for p in state.params.values() if p.kind == "length") == {"Door Leaf": 1000, "Front Thickness": 20, "Core Thickness": 50, "Depth": 70, "Thickness": 0, "Rough Width": 0}
        names = [c["name"] for c in r["cases"]]
        assert names[:5] == ["as it is", "Door Leaf +50", "Door Leaf -50", "Depth +5, through Core Thickness", "back as it was"] and len(names) == 10 and "after Revit kept it" in names[-1], names
        assert r["cases"][1]["numbers"] == {"Door Leaf": 1050, "Depth": 70} and r["cases"][3]["numbers"] == {"Door Leaf": 1000, "Depth": 75}, r["cases"]
        assert told(r)["the hinge is held to"] == ("Center (Left/Right)" if end == "start" else "Edge_Far") and told(r)["solids and parts hidden in plan"] == "4 of 4", told(r)
        assert [e.visibility["_IsShownInTopBottom"] or e.visibility["_IsShownInPlanRCPCut"] or not e.visibility.get("_IsShownInFrontBack", True) for e in state.all("Extrusion")] == [False, False]
        assert [i.settings["GEOM_VISIBILITY_PARAM"] for i in state.all("FamilyInstance") if not i.nested.flat] == [57406 - 18] * 2
        assert "it followed every test" in page and "Nothing to lock" not in page and "Look at this" not in page and "save the family" in page, page
    # a mirrored swing goes by its lines in the plan, whatever GetTransform says about it (Revit refused a good one on 2026-12-29)
    r, page, state, _ = go("end")
    way = "placed on a work plane that faces the view, mirrored"
    said = dict((k[len("placed "):] if k.startswith("placed ") else k, v) for k, v in told(r).items())
    before, after = [said["%s, %s" % (way[len("placed "):], w)] for w in ("before", "after")]
    assert told(r)[way] == "yes" and "X (1, 0, 0); Y (0, 1, 0); mirrored False" in before and "X (-1, 0, 0); Y (0, -1, 0); mirrored True" in after, (before, after)
    assert "box from (1000, -750, 0) to (1900, 150, 0)" in before and "box from (100, -750, 0) to (1000, 150, 0)" in after, (before, after)
    for reads in (((0, 1), (1, 1), (2, 1)), ((0, -1), (1, 1), (2, 1))):
        r, page, state, _ = go("end", mirror_reads=reads)
        assert r["result"] == "PASS" and in_it(state)[0].frame[:2] == ((0, -1), (1, 1)), r["break"]
    # but not one whose lines stay as they were, or end up at the back
    real = behaviours.turned_over
    for frame, words in ((((0, 1), (1, 1), (2, 1)), "still runs the wrong way"), (((0, -1), (1, -1), (2, 1)), "opens to the back")):
        behaviours.turned_over = lambda rec: rec.__dict__.update(frame=frame, over=True)
        try:
            r, page, state, _ = go("end")
        finally:
            behaviours.turned_over = real
        assert r["result"] == "BROKE" and untouched(state) and words in r["break"]["words"] and [k for k in told(r) if k.endswith("mirrored, after")], r["break"]
    # a left one never gets there
    assert not [k for k in told(go()[0]) if "mirrored" in k]

    # Revit won't mirror: the hand is flipped instead, or nothing stays
    r, page, state, _ = go("end", no_mirror=True, can_flip=True)
    assert r["result"] == "PASS" and "yes" in [v for k, v in told(r).items() if "hand flipped" in k], told(r)
    r, page, state, _ = go("end", no_mirror=True)
    assert r["result"] == "BROKE" and untouched(state) and "The element can't be mirrored." in r["break"]["words"] and "Nothing in the family was changed." in page, page

    # only placed, and a leaf whose thickness is typed
    r, page, state, _ = go(hide=False, state=leaves.leaf(TEMPLATES, formula=False))
    assert r["result"] == "PASS" and not [e for e in state.all("Extrusion") if e.visibility] and r["cases"][3]["name"] == "Depth +5", r["cases"]

    # what won't be hidden is a step by hand, and the swing stays
    r, page, state, _ = go(stays_in_plan=True)
    assert r["result"] == "PASS" and in_it(state) and told(r)["solids and parts hidden in plan"] == "0 of 4" and "2 x GEN_Sample Strip, 2 x solid" in page, page
    r, page, state, _ = go(all_ticked="always")
    assert told(r)["solids and parts hidden in plan"] == "2 of 4" and "GEOM_VISIBILITY_PARAM" not in state.all("FamilyInstance")[0].settings, told(r)

    # one refusal undoes all of it
    def refuses(end_of_name, words, after=0):
        seen = [0]

        def deny(member, args):
            if member.endswith(end_of_name):
                seen[0] += 1
                return words if seen[0] > after else None
        return deny
    for change, words in ((dict(deny=refuses("NewAlignment", "No lock here.")), "No lock here."),
                          (dict(deny=refuses("AssociateElementParameterToFamilyParameter", "No link here.")), "No link here."),
                          (dict(deny=refuses("AssociateElementParameterToFamilyParameter", "No link here.", 1)), "No link here."),
                          (dict(loose_links=("Door Leaf",)), "Leaf Width in the swing is 900.00. Door Leaf is 1000.00."),
                          (dict(flat_ways=()), "Revit took no way"),
                          (dict(posted=[("Error", "Constraints are not satisfied.")]), "Constraints are not satisfied.")):
        for end in ("start", "end"):
            if "posted" in change:
                change = dict(posted=list(change["posted"]) or [("Error", "Constraints are not satisfied.")])
            r, page, state, _ = go(end, **change)
            assert r["result"] == "BROKE" and r["undone"] and not r["kept"] and untouched(state) and words in r["break"]["words"], (words, r["break"])
            assert "Nothing in the family was changed." in page and "save the family" not in page, page

    # Revit drops a lock when it keeps the change: said, with the way back
    state = leaves.leaf(TEMPLATES)
    keep, behaviours.M.drop_doubles = behaviours.M.drop_doubles, lambda s: [setattr(d, "locked", False) for d in s.all("Dimension") if d.sub == "align"]
    try:
        r, page, state, _ = go("end", state=state)
    finally:
        behaviours.M.drop_doubles = keep
    assert r["result"] == "BROKE" and r["kept"] and "failed the test after Revit kept it" in page and "Ctrl+Z once" in page and told(r)["locks still there after Revit kept it"] == "0", page

    # the plan is asked whether it shows the swing. Seen by a person on 2026-12-29: every test passed, and it wasn't there to see
    flat = lambda rec: rec.cls == "FamilyInstance" and rec.nested.flat
    r, page, state, _ = go()
    said = told(r)
    assert r["shown"] is True and [said["%s, the plan 'Ref. Level' shows it" % w] for w in ("once placed", "once tested", "with the leaf hidden", "once kept", "at the end")] == ["yes"] * 5, said
    assert said["at the end, it stands at"] == "(0, 0, 0)" and said["at the end, swings in the family"] == "1" and said["at the end, the plan's view range, cut"] == "1200" and "at the end, Preview Visibility" in said, said
    # it goes with the leaf: the hiding is undone, and the swing stays
    r, page, state, _ = go(vanishes=lambda s, rec: flat(rec) and [e for e in s.all("Extrusion") if e.visibility])
    assert r["result"] == "PASS" and r["shown"] and in_it(state) and not [e for e in state.all("Extrusion") if e.visibility] and r["hidden"] == 0, told(r)
    assert told(r)["with the leaf hidden, the plan 'Ref. Level' shows it"] == "no" and "hiding it took the swing away too" in page and "Hide these" not in page, page
    # it goes when Revit keeps the change, or was never to be seen: no pass
    for vanishes in (lambda s, rec: flat(rec) and not sim_open[0].open, lambda s, rec: flat(rec)):
        sim_open = [None]
        state = leaves.leaf(TEMPLATES)
        real = hosts.new_sim

        def new_sim(*a):
            sim_open[0] = real(*a)
            return sim_open[0]
        hosts.new_sim = new_sim
        try:
            r, page, state, _ = go(state=state, vanishes=vanishes)
        finally:
            hosts.new_sim = real
        assert r["result"] == "INCOMPLETE" and r["shown"] is False and in_it(state) and "the plan doesn't show it" in page and "Don't save" in page and "save the family" not in page, page
    # and a swing that is there already can be asked about. Nothing changes
    before = len(state.elements), dict(state.assoc)
    r, page, state, sim = go(state=state, check=True, vanishes=lambda s, rec: flat(rec))
    assert r["only_checked"] and r["shown"] is False and (len(state.elements), dict(state.assoc)) == before and "the plan doesn't show the swing" in page and "Ctrl+Z" not in page, page

    # never a second one, and no guessing where the leaf is
    r, page, state, _ = go(state=state)
    assert "in this family already" in r["break"]["error"] and len(in_it(state)) == 1, r["break"]
    state = leaves.leaf(TEMPLATES)
    for d in state.all("Dimension"):
        if d.axis == 0:
            d.label = None
    r, page, state, _ = go(state=state)
    assert "No plane to the right of 'Center (Left/Right)'" in r["break"]["error"] and untouched(state), r["break"]

    # a fault of the script's own names its lines, and all is undone
    r, page, state, _ = go(fault=True)
    assert r["result"] == "BROKE" and r["break"]["error"] == "list index out of range" and r["break"]["lines"] and untouched(state), r["break"]

    # a size without a value is named, and stops it before anything is made
    state = leaves.leaf(TEMPLATES)
    state.empty.add(state.param_named("Door Leaf").id)
    r, page, state, _ = go(state=state)
    assert r["break"]["error"] == "'Door Leaf' has no value." and untouched(state), r["break"]

    # a fault of its own while hiding never costs the swing
    r, page, state, _ = go(hiding_fault=True)
    assert r["result"] == "PASS" and in_it(state) and "list index out of range" in told(r).values() and "Hide these in plan by hand" in page, page

    # where the window begins, by the family's name
    assert [go.guessed[t] for t in TITLES] == ["start", "end", "end", "start", "start"], go.guessed

    # it is only offered where a swing is loaded
    for swings in ((), ("not one",)):
        state = leaves.leaf(TEMPLATES, swings=())
        for name in swings:
            behaviours.load_family(state, name, leaves.swing(TEMPLATES, leave_out=("Pivot Depth",)))
        try:
            go(state=state)
            raise RuntimeError("it was offered")
        except AssertionError as ex:
            assert "not offered" in str(ex)
    print("SWING PASSED")
finally:
    shutil.rmtree(work)
