# -*- coding: utf-8 -*-
"""Study Schedule in an open family (lib/poche_fields_family.py): which fields it adds, and adding them in the Revit simulator. Every name and id is
made up. Passing here never means that it works in Revit."""
import copy
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "lib")
sys.path[:0] = [os.path.join(HERE, "simulator"), LIB]
import simulate

if simulate.data_folder() is None:
    print("FIELDS IN A FAMILY TESTS SKIPPED: no call list here. Set POCHE_SIM_DATA (see tests/simulator/README.md)")
    sys.exit(0)
import behaviours as B
import hosts
import leaves

CALLS, TEMPLATES = simulate.data()
work = tempfile.mkdtemp()
GO = os.path.join(work, "go.py")
with io.open(GO, "w", encoding="utf-8") as f:
    f.write(u"import poche_fields_family as A\nA.GROUPS = A.GROUPS[:3]\nHAVE = A.studies(FOLDER)\nCATEGORY, SHARED = A.category_of(DOC), A.is_shared(DOC)\n"
            u"BEFORE = A.compare(DOC, HAVE[0][1])\nDONE = A.add(DOC, BEFORE[0])\nAFTER = A.compare(DOC, HAVE[0][1])\n")
CODES = os.path.join(work, "codes.py")
with io.open(CODES, "w", encoding="utf-8") as f:
    f.write(u"import poche_fields_family as A\nA.GROUPS = A.GROUPS[:3]\nEMPTY = A.takes_empty(DOC, [KIND], KIND)\nLEFT = A.compare(DOC, {'fields': [KIND], 'category': u'x'})[0]\n"
            u"MADE = A.make_code(APP, u'T', u'Generic Models', u'C1', HOME)\nAGAIN = A.make_code(APP, u'gone', u'x', u'C1', HOME)\n"
            u"MISSING = A.code_type(DOC, u'C1')\nWRONG = A.add(DOC, [KIND], [(KIND, u'C1')])\nLOAD()\n"
            u"DONE = A.add(DOC, [KIND], [(KIND, u'C1')])\nSHOWS = A.shown(DOC, KIND)\nBLANK = A.add(DOC, [], [(KIND, u'')])\nNOW = A.shown(DOC, KIND)\n")
TEXT = u"autodesk.spec:spec.string-2.0.0"


def field(name, n, **more):
    f = {"name": name, "guid": u"00000000-0000-4000-8000-%012d" % n, "source": "shared", "bound": [], "of": "Instance", "kind_id": TEXT,
         "kind": u"Text", "group": u"Construction"}
    f.update(more)
    return f


FIELDS = [field(u"Sample Finish", 1), field(u"Sample Given", 2, bound=[u"Generic Models"]), field(u"Door Width", 3), field(u"Sample Mark", 4, source="built-in"),
          field(u"Sample Kind", 5, of="ElementType", group=u"no such group"), field(u"Sample Room", 6, of="FromRoom"), field(u"Sample Elsewhere", 7, bound=[u"Walls"])]


def save(folder, name, **more):
    d = {"format": u"poche-schedule/1", "schedule": u"Sample", "model": u"M", "read": u"2026-01-01 10:00", "category": u"Generic Models", "fields": FIELDS}
    d.update(more)
    with io.open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps(d))


def go(state=None, **change):
    folder = tempfile.mkdtemp(dir=work)
    save(folder, "a.json", fields=[], read=u"2025-01-01 10:00")
    save(folder, "b.json")
    save(folder, "c.json", format=u"another")
    with io.open(os.path.join(folder, "d.json"), "w") as f:
        f.write(u"{")
    sim = hosts.new_sim(CALLS, TEMPLATES["Generic Models"], "pyrevit")
    sim.state = state or leaves.door(TEMPLATES)
    for k, v in change.items():
        setattr(sim, k, v)
    names = {"DOC": sim.document, "FOLDER": folder}
    result = hosts.run_script(GO, sim, [LIB], names, watch=os.path.join(LIB, "poche_fields_family.py"))
    if "AFTER" not in names:
        raise result.error
    assert [n for n, _ in names["HAVE"]] == ["b.json"], "the newest study of a schedule, and nothing that isn't one"
    return names, sim


try:
    n, sim = go()
    assert n["CATEGORY"] == "Generic Models" and not n["SHARED"]
    assert [f["name"] for f in n["BEFORE"][0]] == [u"Sample Finish", u"Sample Kind", u"Sample Elsewhere"] and n["BEFORE"][2] == [u"Door Width"]
    assert n["DONE"]["kept"] and not n["DONE"]["broke"] and not n["DONE"]["file"], n["DONE"]
    assert [(a["name"], a["instance"]) for a in n["DONE"]["added"]] == [(u"Sample Finish", True), (u"Sample Kind", False), (u"Sample Elsewhere", True)]
    assert n["AFTER"][0] == [] and [f["name"] for f in n["AFTER"][1]] == [u"Sample Finish", u"Sample Kind", u"Sample Elsewhere"], "a second click adds nothing"
    n, _ = go(sim.state)
    assert n["BEFORE"][0] == []
    n, sim = go(posted=[("Error", "Constraints are not satisfied.")])
    assert n["DONE"]["broke"] and not n["DONE"]["kept"] and n["DONE"]["undone"] and len(n["AFTER"][0]) == 3, n["DONE"]

    # the codes: a family made in the background, loaded by a person, then picked in every type. And a field left empty
    def codes(**change):
        sim = hosts.new_sim(CALLS, TEMPLATES["Generic Models"], "pyrevit")
        sim.state, sim.template_files = leaves.door(TEMPLATES), {u"T": TEMPLATES["Generic Models"]}
        for k, v in change.items():
            setattr(sim, k, v)
        made = {}

        def load():                                      # what Insert > Load Family does
            inner = list(sim.saved.values())[0]
            made["types"] = [t.name for t in inner.types]
            B.load_family(sim.state, u"C1", inner)
        names = {"DOC": sim.document, "APP": sim.document.Application, "HOME": os.path.join(tempfile.mkdtemp(dir=work), "codes"), "LOAD": load,
                 "KIND": field(u"Sample Pick", 9, kind_id=u"autodesk.revit.category.family:doors-1.0.0", kind=u"Family type: Doors")}
        result = hosts.run_script(CODES, sim, [LIB], names, watch=os.path.join(LIB, "poche_fields_family.py"))
        if "NOW" not in names:
            raise result.error
        assert not sim.open and not sim.behind, "a file is still open"
        return names, made
    n, made = codes()
    assert n["EMPTY"] and [f["name"] for f in n["LEFT"]] == [u"Sample Pick"], "the trial leaves nothing behind"
    assert made["types"] == [u"C1"] and n["MADE"] == n["AGAIN"] and n["MISSING"] is None
    assert n["WRONG"]["undone"] and u"isn't loaded" in n["WRONG"]["broke"], n["WRONG"]
    assert n["DONE"]["kept"] and not n["DONE"]["broke"] and n["DONE"]["added"][0]["shows"] == u"C1" and n["SHOWS"] == u"C1", n["DONE"]
    assert n["BLANK"]["kept"] and n["NOW"] == u"", n["BLANK"]
    refuse = lambda where, args: "The input ElementId is not valid." if where == "FamilyManager.Set" and getattr(args[1], "_id", 0) == -1 else None
    n, _ = codes(deny=refuse)
    assert not n["EMPTY"] and n["DONE"]["kept"] and n["BLANK"]["undone"] and n["NOW"] == u"C1", "Revit won't leave it empty"
    print("FIELDS IN A FAMILY PASSED")
finally:
    shutil.rmtree(work)
