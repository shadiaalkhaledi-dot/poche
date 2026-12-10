# -*- coding: utf-8 -*-
"""Sheet Clash files: runs never overwritten, settings round trip, history + page data rebuilt."""
import io, json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_sheetcheck_io as IO   # noqa: E402
import poche_xlsx as X             # noqa: E402

F = json.load(io.open(os.path.join(HERE, "fixtures", "sheetcheck_fixture.json"), encoding="utf-8"))
tmp = tempfile.mkdtemp()
try:
    d = IO.project_dir(tmp, u"PROJ: AR/central*")
    assert os.path.isdir(os.path.join(d, "runs")) and os.path.basename(d) == u"PROJ AR central"
    for r in F["runs"]:
        IO.save_run(d, json.loads(json.dumps(r)))
    again = json.loads(json.dumps(F["runs"][1]))
    p = IO.save_run(d, again)                         # same id: never overwrites
    assert p.endswith("-2.json") and again["run_id"].endswith("-2")
    os.remove(p)
    with io.open(os.path.join(d, "runs", "broken.json"), "w") as f:
        f.write(u"{half synced")                       # skipped, not fatal
    runs = IO.load_runs(d)
    assert [r["run_id"] for r in runs] == [r["run_id"] for r in F["runs"]]

    # settings: first run writes proposals; edits in Excel come back
    st = IO.load_settings(d)
    assert not st["exists"]
    st["roster"] = F["settings"]["roster"]
    st["pattern"] = F["settings"]["pattern"]
    st["issue_labels"] = F["settings"]["issue_labels"]
    path, locked = IO.write_settings(d, st, proposals=[(u"*consultant_upload*", u"Mechanical", u"100% M")])
    assert not locked
    back = IO.load_settings(d)
    assert back["exists"] and back["pattern"] == F["settings"]["pattern"]
    assert back["issue_labels"] == [u"Bid", u"Add 1"]
    assert len(back["roster"]) == 5 and back["roster"][4]["confirmed"] is False and back["roster"][0]["expected"]
    back["run_labels"] = {runs[1]["run_id"]: u"Add 1 issued"}

    assert back["has_ignore_tab"] and u"Z*" in back["ignore"]
    runs[1]["sheets"].append(dict(runs[1]["sheets"][0], uid="z-1", number=u"Z.WP", name=u"Working"))
    ev = IO.evaluate(runs, back)
    assert [u"mech-a", u"Z.WP"] in ev[1][0]["ignored"] and not [s for s in ev[1][0]["sheets"] if s["uid"] == "z-1"]
    assert ev[1][0]["label"] == u"Add 1 issued"
    # the unknown link is now in the roster (unconfirmed): no longer unassigned
    assert "MODEL-UNASSIGNED" not in [f["rule"] for f in ev[1][1]["flags"]]
    hp, locked = IO.write_history(d, ev, back)
    sheets = dict(X.read_tables(hp))
    assert set(["Runs", "Models", "Disciplines", "Roster", "Rules"]) <= set(sheets)
    assert sheets["Runs"][2][2] == u"Add 1 issued" and sheets["Runs"][2][7] == u"4"   # 4 Block flags in run 2
    runsheets = [n for n in sheets if n.startswith("R ")]
    assert len(runsheets) == 2 and all(len(n) <= 31 for n in runsheets)
    zone = [r for r in sheets[runsheets[0]] if r[2] == u"M42.07.60"][0]
    assert zone[3] == u"M42.7.60" and u"NUM-FMT" in zone[9]
    js = IO.write_data_js(d, ev, back)
    txt = io.open(js, encoding="utf-8").read()
    assert txt.startswith(u"window.SHEETCLASH = ")
    data = json.loads(txt[len(u"window.SHEETCLASH = "):].rstrip().rstrip(u";"))
    assert len(data["runs"]) == 2 and data["runs"][1]["result"]["flags"]

    # history workbook open in Excel: simulate a lock, nothing lost
    real = os.remove
    os.remove = lambda p, _r=real: (_ for _ in ()).throw(OSError("locked")) if p.endswith(IO.HISTORY) else _r(p)
    try:
        hp2, locked = IO.write_history(d, ev, back)
    finally:
        os.remove = real
    assert locked and hp2.endswith("new copy.xlsx") and os.path.exists(hp2)
    print("SHEETCLASH IO PASSED")
finally:
    shutil.rmtree(tmp)
