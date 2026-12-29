# -*- coding: utf-8 -*-
"""All of Sheet Clash against a made-up project (tests/simulator/sheets.py): both buttons, in Python 3 and, with the
.NET 8 SDK, in the IronPython Revit's Poché runs on."""
from __future__ import print_function
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, "..", "lib"), os.path.join(HERE, "simulator")):
    sys.path.insert(0, p)
import sheets  # noqa: E402
import poche_sheetcheck_io as IO  # noqa: E402

work = tempfile.mkdtemp()


def read(folder):
    with io.open(os.path.join(folder, IO.DATAJS), encoding="utf-8") as f:
        return json.loads(f.read()[len(u"window.SHEETCLASH = "):].rstrip().rstrip(u";"))


try:
    project = sheets.Project()
    folder = os.path.join(work, "sheetclash", "PROJ_AR")
    said = sheets.run(project, work)
    assert [a[0] for a in said["asked"]] == ["choose"], said["asked"]                 # one click, no questions
    page = said["out"].html[0]
    assert u"M1.1.03" in page and u"same discipline" in page and u"Not loaded, so not checked: PROJ_ST" in page
    assert u"Skipped 1 working sheet (Z.WP)" in page and u"<core>" not in page
    run = read(folder)["runs"][0]
    assert [m["name"] for m in run["models"]] == [u"PROJ_AR", u"PROJ_ME", u"PROJ_ME_LEVEL2", u"PROJ_EL", u"PROJ_ST"]
    assert u"someone" not in io.open(os.path.join(folder, "runs", os.listdir(os.path.join(folder, "runs"))[0]), encoding="utf-8").read()
    rules = set(f["rule"] for f in run["result"]["flags"])
    assert "NUM-DUP-DISC" in rules and "LIST-HIDDEN-REV" not in rules and "MODEL-UNASSIGNED" not in rules
    assert [s for s in run["sheets"] if s["schedules"]] and all(s["revisions"] == [u"Bid"] for s in run["sheets"] if u"Área" in s["name"])

    # each model has a row of its own, though one name starts like another's
    st = IO.load_settings(folder)
    assert [r["match"] for r in st["roster"]] == [u"proj_ar", u"proj_me", u"proj_me_level2", u"proj_el"]
    st["roster"][2]["discipline"] = u"Plumbing"
    IO.write_settings(folder, st)
    said = sheets.run(project, work, quick=False, answers={"ask_text": u"Bid"})
    assert [a[0] for a in said["asked"]] == ["ask_text", "choose"]                    # nothing new to confirm
    run = read(folder)["runs"][-1]
    assert run["label"] == u"Bid" and run["result"]["models"][run["models"][2]["key"]]["discipline"] == u"Plumbing"
    assert "NUM-DUP-X" in set(f["rule"] for f in run["result"]["flags"])
    assert u"Runs kept" in said["out"].html[0]

    # a link that isn't loaded now: its sheets keep their model and discipline on the page, and none is "removed"
    project.links[0].loaded = False
    said = sheets.run(project, work, answers={"choose": u"page"})
    assert said["opened"] == [os.path.join(folder, IO.PAGE)]
    data, gone = read(folder), u"cloud:guid-me"
    assert not [m for m in data["runs"][-1]["models"] if m["key"] == gone]
    shutil.copy(os.path.join(folder, IO.DATAJS), os.path.join(work, "data.js"))

    # a model that wasn't loaded on issue day says nothing about its sheets being left out of the issue
    project.links[0].loaded = True
    sheets.run(project, work, quick=False, answers={"ask_text": u"Add 1"})
    issue = [r for r in read(folder)["runs"] if r["label"] == u"Add 1"][0]
    assert not [f for f in issue["result"]["flags"] if f["rule"] == "REV-ORPHAN-ISSUE"]
    project.links[0].loaded = False
    sheets.run(project, work, quick=False, answers={"ask_text": u"Bid"})
    project.links[0].loaded = True
    sheets.run(project, work)
    assert not [f for f in read(folder)["runs"][-1]["result"]["flags"] if f["rule"] == "REV-ORPHAN-ISSUE"]

    # a new link while the settings are open in Excel: the run uses what was picked, and says it wasn't written
    new = sheets.RevitLinkType(u"PROJ_FP.rvt", sheets.make_doc(u"PROJ_FP", u"guid-fp", u"FP", 3))
    project.ar.elements += [new, sheets.RevitLinkInstance(link=new)]
    real = os.remove
    os.remove = lambda p: (_ for _ in ()).throw(OSError("locked")) if p.endswith(IO.SETTINGS) else real(p)
    try:
        said = sheets.run(project, work, quick=False, answers={"pick": lambda rows, *a, **k: [r[0] for r in rows]})
        quick = sheets.run(project, work)
    finally:
        os.remove = real
    assert [a[0] for a in said["asked"]] == ["ask_text", "pick", "notice", "choose"], [a[0] for a in said["asked"]]
    assert [a[0] for a in quick["asked"]] == ["notice", "choose"]
    for run in read(folder)["runs"][-2:]:
        assert run["result"]["models"]["cloud:guid-fp"]["assigned"]
    sheets.run(project, work)
    assert u"proj_fp" in [r["match"] for r in IO.load_settings(folder)["roster"]]

    # settings that can't be read: said plainly, and nothing is saved
    before = len(os.listdir(os.path.join(folder, "runs")))
    good = IO.load_settings
    IO.load_settings = lambda f: (_ for _ in ()).throw(IOError("in use"))
    try:
        said = sheets.run(project, work)
    finally:
        IO.load_settings = good
    assert [a[0] for a in said["asked"]] == ["notice"] and len(os.listdir(os.path.join(folder, "runs"))) == before

    # a row that Poché wrote under the local copy's name moves to the model's own
    st = IO.load_settings(folder)
    st["roster"][0]["match"] = u"*proj_ar_someone*"
    IO.write_settings(folder, st)
    sheets.run(project, work)
    assert IO.load_settings(folder)["roster"][0]["match"] == u"proj_ar"
    assert "MODEL-MISSING" not in [f["rule"] for f in read(folder)["runs"][-1]["result"]["flags"]]

    # the same number in two collections, which Revit allows: a warning that names the collections
    cover = [sheets.ViewSheet(u"A0.0.01", u"Cover", c) for c in project.ar.elements if isinstance(c, sheets.SheetCollection)]
    project.ar.elements += cover
    page = sheets.run(project, work)["out"].html[0]
    assert u"PACKAGE 1)" in page and u"PACKAGE 2)" in page
    twice = [f for f in read(folder)["runs"][-1]["result"]["flags"] if f["rule"] == "NUM-DUP-IN"]
    assert [f["severity"] for f in twice] == ["Warn"] * 2 and u"in PACKAGE 2" in twice[0]["msg"]
    cover[1].SheetCollectionId = cover[0].SheetCollectionId                          # normalized twins in one: still a Block
    cover[1].SheetNumber = u"A0.0.1"
    sheets.run(project, work)
    assert "Block" in [f["severity"] for f in read(folder)["runs"][-1]["result"]["flags"] if f["rule"] == "NUM-DUP-IN"]

    # not a project
    family = sheets.Doc(u"Family1")
    family.IsFamilyDocument = True
    assert [a[0] for a in sheets.run(project, work, doc=family)["asked"]] == ["notice"]

    # every labelled run stays on the page, and the newest others
    runs = [{"run_id": u"%03d" % i, "label": u"Bid" if i == 3 else u""} for i in range(50)]
    kept = [r["run_id"] for r in IO.shown(runs, {"run_labels": {u"005": u"Add 1"}})]
    assert kept[:2] == [u"003", u"005"] and len(kept) == 2 + IO.KEEP_PLAIN_RUNS and kept[-1] == u"049"

    if sys.version_info[0] == 3:
        if shutil.which("node"):
            js = (u"const fs=require('fs');global.window={};eval(fs.readFileSync(process.argv[2],'utf8'));const SC=require(process.argv[1]);"
                  u"const r=window.SHEETCLASH.runs,k='cloud:guid-me';if(SC.modelName(r,k)!=='PROJ_ME'||SC.discipline(r,k)!=='Mechanical')"
                  u"throw SC.modelName(r,k)+' '+SC.discipline(r,k);if(SC.diff(r,1,r.length-1).some(x=>x.kind==='removed'))throw 'removed';")
            subprocess.check_call(["node", "-e", js, os.path.join(HERE, "..", "lib", "sheetclash", "engines.js"), os.path.join(work, "data.js")])
        import in_ironpython
        if in_ironpython.console():
            subprocess.check_call(["dotnet", in_ironpython.console(), os.path.abspath(__file__)])
        else:
            print("(no .NET SDK: not run in IronPython)")
    print("SHEETCLASH REVIT PASSED (Python %d)" % sys.version_info[0])
finally:
    shutil.rmtree(work)
