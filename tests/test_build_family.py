# -*- coding: utf-8 -*-
"""Tests of the two ways to build a family: the Build Family button and the Dynamo script, both in the Revit
simulator, with stand-ins for the windows. Passing here never means that a family works in Revit."""
import copy
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "simulator"), os.path.join(HERE, "..", "lib")]
import model as M
import poche_family_recipe as R
import poche_family_run as run
import poche_family_set as parts_of
import sample_recipe

BUTTON = os.path.join(HERE, "..", "Poche.tab", "Families.panel", "Family Builder.pulldown",
                      "Build Family.pushbutton", "script.py")
recipe, standards = sample_recipe.recipe(), sample_recipe.standards()
bracket, panel = recipe["families"]
for key in ("tables_approved", "check_stamp"):
    recipe["approval"][key] = {"fingerprint": R.fingerprint(recipe)}
build_file = {"format": run.BUILD_FILE, "recipe": recipe, "standards": standards}

# ---- 1. the file from the page
work = tempfile.mkdtemp()


def put(folder, name, content):
    folder = os.path.join(work, folder)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    path = os.path.join(folder, name)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(content if isinstance(content, str) else json.dumps(content))
    return path


try:
    put("mixed", "a build.json", build_file)
    put("mixed", "the same again.json", build_file)
    put("mixed", "only a recipe.json", recipe)
    put("mixed", "something else.json", {"format": "dlg-report/1", "recipe": 1})
    put("mixed", "broken.json", '{"format": "dlg-build/1", ')
    put("mixed", "notes.txt", "dlg-build/1")
    put("mixed", "a list.json", '["dlg-recipe/1"]')
    found = run.find([os.path.join(work, "mixed"), os.path.join(work, "not there")])
    assert sorted(f["standards"] is None for f in found) == [False, True], [f["path"] for f in found]
    assert run.why_not(recipe, standards) == []
    assert "Download the build file" in run.why_not(recipe, None)[0]
    assert "damaged" in run.why_not({"format": R.FORMAT}, standards)[0]
    assert run.needs(panel) == [bracket["name"]] and [f["name"] for f in run.after(recipe, bracket["name"])] == [panel["name"]]
    print("BUILD FILE PASSED")

    import simulate
    if simulate.data_folder() is None:
        print("BUTTON TESTS SKIPPED: no call list here. Set POCHE_SIM_DATA (see tests/simulator/README.md)")
        sys.exit(0)
    import build_family
    import behaviours
    import hosts

    class Leave(Exception):
        """script.exit() inside pyRevit"""

    left_early = []

    def leave():
        left_early.append(True)
        raise Leave()
    CALLS, TEMPLATES = simulate.data()

    # ---- 2. the button
    def press(answers, families=(), is_family=True, files=(("downloads", "build.json", build_file),), prepare=None, lib=build_family.LIB,
              trials=False, template="Generic Models", stay=None, can_select=True, tool=None):
        """click the button and answer its windows in order. Returns (everything it showed, finished family).
        stay = a dictionary to keep this Revit and this computer in, for a second click. "selected" in it is what the button selected.
        trials = with the two small trials switched on, which Revit has answered and the button now leaves out."""
        button = tool or BUTTON
        if trials:
            with io.open(BUTTON, encoding="utf-8") as f:
                text = f.read()
            assert text.count("TRY_HOLLOW, TRY_ROUND = False, False") == 1
            button = put("trials", "script.py", text.replace("TRY_ROUND = False, False", "TRY_ROUND = True, True"))
        stay = {} if stay is None else stay
        home = stay.setdefault("home", None) or tempfile.mkdtemp(dir=work)
        stay["home"] = home
        for folder, name, content in files:
            put(os.path.join(home, "Downloads" if folder == "downloads" else folder), name, content)
        shown, left = [], list(answers)

        def window(title, *a, **k):
            shown.append((title, k.get("message") or (a[0] if a and isinstance(a[0], str) else ""), k.get("detail")))

        def choose(title, options, **k):
            window(title, **k)
            shown[-1] += (options,)
            stay["start"] = k.get("start")           # the card it begins at
            return left.pop(0)

        def confirm(title, message, **k):
            if title == "The report is saved":       # the last window: the report's folder
                reports.append(k["detail"])
                return True
            window(title, message, **k)
            return left.pop(0)
        page, reports, opened = [], [], []

        def startfile(path):                         # Windows only
            opened.append(path)
            if stay.get("no_folder"):
                raise OSError("no such folder")
        os.startfile = startfile
        sim = stay.get("sim") or hosts.new_sim(CALLS, TEMPLATES[template], "pyrevit", families)
        stay["sim"] = sim
        if prepare:
            prepare(sim)
        before = sorted(sim.state.elements)
        stay.pop("opened", None)
        del left_early[:]
        fake = hosts.Plain

        def on_screen(path):
            assert not sim.open and not sim.behind, "a file is still open behind it"
            sim.state, sim.path = sim.saved[path], path
            stay["opened"] = path

        def set_to(parts):
            if not can_select:
                raise ValueError("no selection")
            stay["selected"] = [e._id for e in parts]
        pyrevit = fake(DB=sim.module("Autodesk.Revit").DB, HOST_APP=fake(app=sim.make("Application", _text="Application"), uiapp=fake(OpenAndActivateDocument=on_screen)), revit=fake(doc=sim.document if is_family else None, get_selection=lambda: fake(set_to=set_to)),
                       forms=fake(pick_file=lambda **k: left.pop(0)),
                       script=fake(exit=leave, get_output=lambda: fake(print_html=page.append)))
        ui = fake(exchange_dir=lambda f: os.path.join(home, "exchange"), setup=lambda *a: None, esc=lambda t: "%s" % t,
                  header=lambda *a: " | ".join(a), stats=lambda items: str([i[:2] for i in items]))
        dialogs = fake(choose=choose, confirm=confirm, notice=window)
        keep = os.environ.get("HOME"), os.environ.get("USERPROFILE")
        os.environ["HOME"] = os.environ["USERPROFILE"] = home
        try:
            result = hosts.run_script(button, sim, [lib], watch=os.path.join(lib, "poche_family_engine.py"),
                                      modules={"poche_outside": fake(newer=lambda *a: bool(stay.get("newer")), look_for_newer=lambda *a: True, answer_file=lambda: ""), "pyrevit": pyrevit, "poche_dialogs": dialogs, "poche_ui": ui})
        finally:
            for name, v in zip(("HOME", "USERPROFILE"), keep):
                os.environ.pop(name, None) if v is None else os.environ.update({name: v})
        if result.error and not isinstance(result.error, Leave) and not page:      # a page = the button reached its end
            raise result.error
        assert not left, "these answers were never asked for: %s" % left
        if left_early and "opened" not in stay:      # pyRevit answers Cancelled, so Revit takes it all back
            assert sorted(sim.state.elements) == before, "it changed the open family, then left with script.exit(): Revit undoes it"
        if "shared" in answers:                      # that page has no report
            return shown, "".join(page), [], sim.state
        saved = os.path.join(home, "exchange", "families", "reports")
        assert opened == [saved][:len(page)] and len(reports) == len(page) and all(saved in r for r in reports), (opened, reports)
        return shown, "".join(page), sorted(os.listdir(saved)) if os.path.isdir(saved) else [], sim.state

    shown, page, files, finished = press([0, bracket["name"], True])
    assert [s[0] for s in shown] == ["Build a family", "Which family?", "Build GEN_Sample Bracket?"], shown
    assert shown[0][3][0][1] == "Sample, version 1" and "Load GEN_Sample Bracket" in shown[1][3][1][2]
    assert "Test sizes 12" in shown[2][2] and "all 12 test sizes passed" in page, page[:1500]
    # open at the top: the parameters to lock, then what to do. Closed below: everything else, once
    top, below = page.split("click a line to open it")
    assert "Nothing to lock in Family Types" in top and "Tick Lock" not in page and "What went wrong" not in page and "held to planes" not in top, top
    order = [top.index(w) for w in ("Parameters to lock", "Nothing to lock", "What to do now")]
    assert order == sorted(order), top
    assert below.count("display:none") == below.count("onclick") > 4 and "Parts held to planes (12)" in below and "parameters to lock" not in below.lower(), below
    assert "Next: open a new Metric Generic Model.rft, load GEN_Sample Bracket, and build GEN_Sample Panel." in page
    assert len(files) == 2 and files[0].startswith("GEN_Sample Bracket v1 revit ") and "What Revit answered" in page
    assert not [p for p in finished.params.values() if p.name.startswith("Poche Test")], "a test question was left behind"
    loaded = [(bracket["name"], finished)]
    shown, page, files, _ = press([0, panel["name"], True], loaded)
    assert "test sizes passed" in page and "Next:" not in page and page.count("(as expected)") == 16 and "It is held by a typed size on a dimension that was locked before it got its label: it is at 50, the size reads 50 (as expected)" in page, page

    # the two trials are off. Switched on, the hollow tube is tried before the inner family only, and leaves nothing behind
    assert "TRIED FIRST" not in press([0, bracket["name"], True])[1]
    page = press([0, bracket["name"], True], trials=True)[1]
    assert "the inner outline makes a hole, and the wall kept its thickness in all 11 test sizes" in page, page
    assert not [n for n in ("Tube Wall", "Tube_Top") if n in [getattr(e, "name", "") for e in finished.elements.values()] + [
        p.name for p in finished.params.values()]]

    # and so is a round hole whose centre is locked, drawn in two ways
    for way in ("one full circle", "two half circles"):
        for line in ("a round part with a round hole, drawn as %s: a hole (as expected)",
                     "does the hole's centre have a reference, drawn as %s: yes (as expected)",
                     "The outside and the hole moved, drawn as %s: 0 and 5 mm (as expected)"):
            assert line % way in page, page

    # a trial that can't even start doesn't cost the build
    def changed(old, new):
        """a copy of lib/ with one thing in poche_family_settle.py changed."""
        other = os.path.join(tempfile.mkdtemp(dir=work), "lib")
        shutil.copytree(build_family.LIB, other)
        path = os.path.join(other, "poche_family_settle.py")
        with io.open(path, encoding="utf-8") as f:
            text = f.read()
        assert text.count(old) == 1, old
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new))
        return other
    page = press([0, bracket["name"], True], lib=changed("def tube(category", "def tube(nothing, category"), trials=True)[1]
    assert "the trial itself failed" in page and "all 12 test sizes passed" in page, page[:3000]

    # and nothing is built on a trial that can't be undone
    for old, new, words in (("return out, undone\n\n\ndef one(", "return out, False\n\n\ndef one(", "The test questions"),
                            ("return out, undone\n\n\ndef round_hole(", "return out, False\n\n\ndef round_hole(", "round hole"),
                            ('"undone": r["break"]["undone"] if r["break"] else True', '"undone": False', "hollow tube")):
        page, files, state = press([0, bracket["name"], True], lib=changed(old, new), trials=True)[1:]
        assert words in page and "could not be undone, so nothing was built" in page and len(files) == 2, page[:2000]
        assert "Close it without saving" in page and not state.all("Extrusion"), page[:2000]

    # Revit's own words reach the report, and an error undoes the build without a window
    def complains(kind):
        def prepare(sim):
            def post(member, args):                  # only once the real build is on its way
                if member.endswith("NewReferencePlane") and [p for p in sim.state.params.values() if p.name == "Arm Length"]:
                    sim.posted = [(kind, "Constraints are not satisfied.")]
            sim.deny = post
        return prepare
    page = press([0, bracket["name"], True], prepare=complains("Error"))[1]
    assert "Not built." in page and "ERROR: Constraints are not satisfied. (Dimension " in page and "Nothing in the family was changed." in page, page[:3000]
    page = press([0, bracket["name"], True], prepare=complains("Warning"))[1]
    assert "all 12 test sizes passed" in page and "warning: Constraints are not satisfied. (Dimension " in page
    # a pass doesn't hide it: it is in the open part too, after the parameters to lock
    top = page.split("click a line to open it")[0]
    assert top.index("Nothing to lock") < top.index("Look at this") < top.index("Revit said this when it kept the family: Constraints"), top

    # a rollback never shows Revit's window, whatever went wrong before it
    seen = []

    def grumbles(sim):
        def post(member, args):
            if member.endswith("NewReferencePlane") and not [p for p in sim.state.params.values() if p.name == "Arm Length"]:
                sim.posted = [("Error", "Constraints are not satisfied.")]
        sim.deny = post
        seen.append(sim)
    page = press([0, bracket["name"], True], prepare=grumbles, trials=True)[1]
    assert "all 12 test sizes passed" in page and not seen[0].windows, seen[0].windows

    # Revit dies in the middle: the progress file says where. A folder that can't be written to stops nothing
    folder = tempfile.mkdtemp(dir=work)
    say = run.Progress(os.path.join(folder, "new", "folder"), "x in progress.txt")
    say("one")
    say("two")
    with io.open(say.path, encoding="utf-8") as f:
        assert [line.split("  ")[1].strip() for line in f] == ["one", "two"]
    say.done()
    assert not os.path.exists(say.path)
    say.done()
    run.Progress(put(folder, "a file.txt", {}), "x.txt")("this folder is a file")

    # an empty wall based family: the trial that cuts an opening, moves it, and leaves nothing behind
    import walls

    def in_a_wall(answers=("wall", True), opening=None, **change):
        def prepare(sim):
            walls.put_wall(sim.state, opening=opening)
            for k, v in change.items():
                setattr(sim, k, v)
        shown, page, files, state = press(list(answers), files=(), prepare=prepare)
        assert len(state.all("ReferencePlane")) == 2 and len(state.all("Opening")) == (1 if opening else 0) and len(state.all("WallType")) == 1, "the trial left something"
        assert not [d for d in state.all("Dimension")] and state.kind == "Generic Models" and "Width" not in [p.name for p in state.params.values()] and not state.types
        return shown, page, files
    shown, page, files = in_a_wall()
    assert shown[0][3][0][1] == "Trial: an opening in the wall" and [f[:26] for f in files] == ["Wall opening trial revit 2"] * 2, (shown, files)
    assert page.count("hoped for") == 2 and "('27 of 29', 'Answers as we hoped')" in page and "Close this family without saving." in page, page
    for words in ("the wall's exterior face: at (0, 75, 0), faces (0, 1, 0)", "what it can be placed on: OneLevelBasedHosted, host Wall", "openings that are there already: 0",
                  "the text Placement Side: at (0, -914.4, 0), nearest to the wall's interior face", "as a door, does it have Width: yes, type", "as a door, does it have Sill Height: no",
                  "Height set to 0, reads: 0", "drawn in the middle of the wall. It runs: from -500 to 500 and up from 0 to 2000",
                  "held by the lines of its sketch. The opening runs: from -530 to 550 and up from 0 to 2080", "held by the faces it leaves in the wall. The opening runs: from -500 to 500 and up from 0 to 2000 (hoped for: from -530 to 550",
                  "the plane held to its interior face, held by the lines of its sketch: at -150", "the plane held to its exterior face, before anything is cut: at 150",
                  "locks still there, held by the lines of its sketch: 4", "locks still there, held by the faces it leaves in the wall: 3"):
        assert words in page, (words, page)
    # each refusal is an answer, and the rest is still asked
    for change, there, gone in (
            (dict(opening_at=0.5), "drawn in the wall's exterior face. It runs: from -500 to 500", None),
            (dict(opening_at=9), "drawn in the wall's exterior face: The opening could not be created. (hoped for: no error)", "held by"),
            (dict(opening_at=9), "the plane held to its interior face, before anything is cut: at -150", None),
            (dict(off_the_floor=True), "lifted off the floor. It runs: from -500 to 500 and up from 500 to 2000", "bottom side"),
            (dict(off_the_floor=True), "held by the lines of its sketch. The opening runs: from -530 to 550 and up from 500 to 2080", None),
            (dict(wall_box=(-600, 600, 0, 2100)), "It runs: from -360 to 360 and up from 0 to 1470", None),
            (dict(wall_box=(0, 3000, 0, 2400)), "The opening runs: from 970 to 2050 and up from 0 to 1760", None),
            (dict(unread="Width"), "as a door, does it have Width: yes, not read", "does it have Height: no"),
            (dict(no_sketch_lines=True), "left side, held by the lines of its sketch: nothing there to lock (hoped for: locked)", "4, held by the lines"),
            (dict(no_reveals=True), "top side, held by the faces it leaves in the wall: nothing there to lock (hoped for: locked)", None),
            (dict(category_switches=()), "switching it to Doors: The category is not appropriate for this family.", "as a door, plane"),
            (dict(deny=lambda m, args: "No lock here." if m.endswith("NewAlignment") else None), "a plane locked to the exterior face: No lock here.", "locked (")):
        page = in_a_wall(**change)[1]
        assert there in page and (gone is None or gone not in page) and "drawn in" in page, (there, page)
    page = in_a_wall(opening=(-400, 450, 0, 1900))[1]
    assert "an opening that is there already: from -400 to 450 and up from 0 to 1900" in page and "so that one is tried" in page and "The opening runs: from -430 to 500 and up from 0 to 1980" in page, page
    assert page.count("hoped for") == 2, page
    # it isn't offered in a family without a wall, nor in one that isn't empty
    assert "wall" not in [o[0] for o in press([None])[0][0][3]]
    print("WALL TRIAL PASSED")

    # a door leaf with its plan swing loaded: the button offers to place it, and asks which end the hinge is at
    import leaves

    def in_a_leaf(answers, state=None, stay=None):
        def prepare(sim):
            sim.state = state or leaves.leaf(TEMPLATES)
        return press(answers, prepare=prepare, stay=stay)
    shown, page, files, state = in_a_leaf(["swing", "end", "hide"])
    assert [s[0] for s in shown][:3] == ["Build a family", "Where is the hinge?", "Place the swing in Family1?"] and shown[0][3][0][1] == "Place the plan swing", shown
    assert "Edge_Far" in shown[2][1] and "Door Leaf, now 1000" in shown[2][1] and "it followed every test" in page and len(files) == 2 and files[0].startswith("Plan swing in Family1 revit "), (shown, files)
    assert len([i for i in state.all("FamilyInstance") if i.nested.flat]) == 1
    assert not [n for n in files if not n.endswith((".txt", ".json"))], files
    # the folder doesn't open: said, and the swing stays
    shown, page, files, kept = in_a_leaf(["swing", "end", "hide"], stay={"no_folder": True})
    assert shown[-1][0] == "The folder didn't open" and [i for i in kept.all("FamilyInstance") if i.nested.flat], shown[-1]
    shown, page, files, state = in_a_leaf(["swing", True], state=state)
    assert shown[-1][0] == "The swing is in already" and "says that the plan shows the swing" in page and files[0].startswith("Plan swing check in Family1 revit "), (shown[-1], files)
    shown, page, files, state = in_a_leaf(["swing", False], state=state)
    assert not page and not files, files
    for answers in (["swing", None], ["swing", "start", None]):
        shown, page, files, state = in_a_leaf(answers)
        assert not page and not files and not [i for i in state.all("FamilyInstance") if i.nested.flat], shown
    assert "swing" not in [o[0] for o in press([None])[0][0][3]]

    # a door whose panels hold a swing: everything else is hidden in plan, and it stays that way after the last window
    def in_a_door(answers, **more):
        def prepare(sim):
            sim.state = leaves.door(TEMPLATES, **more)
        return press(answers, prepare=prepare)
    shown, page, files, state = in_a_door(["hide door", True])
    assert [s[0] for s in shown] == ["Build a family", "Hide 3 parts in plan?"] and shown[0][3][0][1] == "Hide the door in plan", shown
    assert "3 x GEN_Sample Strip" in shown[1][2] and "GEN_Sample Leaf-Left\nGEN_Sample Leaf-Right" in shown[1][2] and "test project" in page and files[0].startswith("Hide in plan in Family1 revit "), (shown[1], files)
    assert len([i for i in state.all("FamilyInstance") if i.settings]) == 3
    shown, page, files, state = in_a_door(["hide door", False])
    assert not page and not files and not [i for i in state.all("FamilyInstance") if i.settings]
    shown, page, files, state = in_a_door(["hide door"], swings=0)
    assert shown[-1][0] == "No part with a plan swing" and not files and not [i for i in state.all("FamilyInstance") if i.settings], shown[-1]
    assert "hide door" not in [o[0] for o in press([None])[0][0][3]]
    print("PLAN SWING PASSED")

    # a leaf with drawings of its steel loaded: the button puts them on the face, and asks which leaf it is when the name doesn't say
    def steel_state(names):
        s = leaves.leaf(TEMPLATES, swings=())
        for n in ("Panel_Width", "Panel_Height"):
            leaves.size(s, n, 1000)
        for n in names:
            d = leaves.family(TEMPLATES["Detail Items"])
            for m in ("Leaf Width", "Leaf Height"):
                leaves.size(d, m, 900)
            leaves.B.load_family(s, n, d)
        return s

    def with_steel(answers, names=("DET_Sample_Steel Left", "DET_Sample_Steel Left Braces")):
        def prepare(sim):
            sim.state = steel_state(names)
        return press(answers, prepare=prepare)
    on_face = lambda state: len([i for i in state.all("FamilyInstance") if i.nested.flat])
    shown, page, files, state = with_steel(["steel lines", "left", True])
    assert [t[0] for t in shown][:3] == ["Build a family", "Which leaf is this?", "Put the steel lines in Family1?"], shown
    assert on_face(state) == 2 and "Save the panel" in page and files[0].startswith("Steel lines in Family1 revit "), files
    for answers in (["steel lines", None], ["steel lines", "left", False]):
        shown, page, files, state = with_steel(answers)
        assert not page and not files and not on_face(state), shown
    for answers, names in ((["steel lines", "right"], ("DET_Sample_Steel Left",)), (["steel lines", "left"], ("DET_Sample_Steel Left",))):
        shown, page, files, state = with_steel(answers, names)
        assert shown[-1][0] == "Load the drawings first" and not files and not on_face(state), shown[-1]
    assert not [o for o in press([None])[0][0][3] if o[0] in ("steel lines", "steel switch")]
    print("STEEL LINES PASSED")

    # everything that has to stop it before anything is made
    def stops(title, answers, **more):
        shown, page, files, state = press(answers, **more)
        assert shown[-1][0] == title and not page and not files and not state.all("ReferencePlane")[3:], shown[-1]
        return shown[-1]
    old = copy.deepcopy(build_file)
    old["recipe"]["sizes"]["Plate Height"]["value"] = 161
    assert "was for an earlier version" in stops("This file can't be built yet", [0], files=[("downloads", "b.json", old)])[2]
    stops("This file can't be built yet", [0], files=[("downloads", "r.json", recipe)])
    stops("Open a new family first", [0, bracket["name"], False], is_family=False)
    stops("Load the inner family first", [0, panel["name"], False])
    stops("This is not a build file", ["pick", put("other", "x.json", {"a": 1})], files=())
    stops("Build a family", [None])
    stops("Build GEN_Sample Bracket?", [0, bracket["name"], False])
    shown, page, files, _ = press([0, bracket["name"], True], files=[
        ("downloads", "r.json", recipe), (os.path.join("exchange", "families"), "standards.json", standards)])
    assert "all 12 test sizes passed" in page
    thin = copy.deepcopy(build_file)
    thin["recipe"]["sizes"]["Plate Thickness"]["min"] = 0.5
    for key in ("tables_approved", "check_stamp"):
        thin["recipe"]["approval"][key] = {"fingerprint": R.fingerprint(thin["recipe"])}
    page = press([0, bracket["name"], True], files=[("downloads", "t.json", thin)])[1]
    assert "2 of 12 test sizes went wrong" in page and "Close the family without saving." in page

    # several small parts: one click builds each in its own new file and saves what passed in one folder. Nothing open is touched
    many = sample_recipe.boards()                    # a board, and a detail that places it twice
    many["families"][1:1] = [copy.deepcopy(sample_recipe.outlined_drawing()["families"][0]), copy.deepcopy(bracket)]
    many["sizes"].update(copy.deepcopy(dict(sample_recipe.outlined_drawing()["sizes"], **recipe["sizes"])))
    for key in ("tables_approved", "check_stamp"):
        many["approval"][key] = {"fingerprint": R.fingerprint(many)}
    names, all_of_them = [f["name"] for f in many["families"]], "all the small parts"

    def press_set(answers, stay=None, prepare=None, **more):
        def files_there(sim):
            for f in many["families"]:
                path = put("templates", f["template"], "a template")
                sim.template_files[path] = TEMPLATES[f["category"]]
            if prepare:
                prepare(sim)
        stay = {} if stay is None else stay
        shown, page, files, state = press(answers, files=[("downloads", "m.json", dict(build_file, recipe=many))], prepare=files_there, stay=stay, **more)
        built = os.path.join(stay["home"], "exchange", "families", "built")
        made = dict((d, sorted(os.listdir(os.path.join(built, d)))) for d in os.listdir(built)) if os.path.isdir(built) else {}
        whole = [os.path.join(stay["home"], "exchange", "families", "reports", n) for n in files if n.endswith(" set.json")]
        return shown, page, made, [R.load(p) for p in sorted(whole)], stay["sim"]
    picks = [os.path.join(work, "templates", t) for t in sorted(set(f["template"] for f in many["families"]))]
    stay = {}
    shown, page, made, sets, sim = press_set([0, all_of_them, True] + picks, stay)
    assert stay["start"] == shown[1][3][0][0], "nothing is built yet: it begins at the small parts"
    assert shown[1][3][0][1] == "All 3 small parts in one go" and [s[0] for s in shown[2:]] == ["Build 3 parts?"] + ["Pick the template once"] * len(picks), shown
    label = "%s v%s" % (many["id"], many["version"])
    assert made == {label: [n + ".rfa" for n in sorted(names[:3])]}, made
    assert "All 3 parts are built, tested and saved." in page and "select every family in it" in page and "Leave out any with a number at the end" in page and "pick DET_Sample Boards" in page, page
    assert not sim.behind and not sim.state.all("Extrusion") and len(sim.saved) == 3 and [len(s.all("FilledRegion")) for s in sim.saved.values()] == [1, 1, 0]
    assert len(sets) == 1 and sets[0]["format"] == "dlg-report-set/1" and [p["family"] for p in sets[0]["parts"]] == names[:3] and sets[0]["folder"] == label, sets
    assert [r["recipe"]["family"] for r in sets[0]["reports"]] == names[:3] and all(p["saved"] for p in sets[0]["parts"]) and work not in json.dumps(sets[0]["parts"])
    # a small part for another category than its template's: the click switches it, nobody has to
    keep_many, keep_standards = many, dict(standards)
    many = json.loads(json.dumps(many).replace('"Generic Models"', '"Doors"'))
    for key in ("tables_approved", "check_stamp"):
        many["approval"][key] = {"fingerprint": R.fingerprint(many)}
    in_doors = json.loads(json.dumps(standards).replace('"Generic Models"', '"Doors"'))
    in_doors["templates"]["Metric Generic Model.rft"].update(category="Generic Models", category_by_hand=["Doors"])
    standards.clear(); standards.update(in_doors)

    def generic(sim):
        for f in many["families"]:
            if f["template"] == "Metric Generic Model.rft":
                sim.template_files[os.path.join(work, "templates", f["template"])] = TEMPLATES["Generic Models"]
    page, made, sim = [press_set([0, all_of_them, True] + picks, {}, prepare=generic)[i] for i in (1, 2, 4)]
    assert "All 3 parts are built, tested and saved." in page and sorted(s.kind for s in sim.saved.values()) == ["Detail Items", "Detail Items", "Doors"], page[:1500]
    # Revit refuses the switch: the step says how to do that one part by hand, and the others are kept

    def refuses(sim):
        generic(sim)
        sim.category_switches = ()
    page, made = [press_set([0, all_of_them, True] + picks, {}, prepare=refuses)[i] for i in (1, 2)]
    assert "2 of 3 parts are built and saved." in page and "GEN_Sample Bracket: use File > New > Family and pick Metric Generic Model.rft. In Create > Family Category and Parameters pick Doors." in page, page[:2500]
    assert "Wait for a new file" not in page and len(made[label]) == 2, page[:2500]
    many = keep_many
    standards.clear(); standards.update(keep_standards)
    # the second time it knows the templates, asks about what passed before, and never writes over the first folder
    shown, page, made, _, _ = press_set([0, all_of_them, False, True], stay)
    assert sorted(made) == [label, label + " (2)"] and shown[2][0] == "Leave out what you have built already?" and shown[2][1].startswith("3 of"), (made, shown)
    shown, page, again, _, _ = press_set([0, all_of_them, True], stay)
    assert again == made and shown[-1][0] == "Nothing left to build" and not page, shown
    # one built by itself. Not offered: one that was drawn another way, one from before engine 17, one that didn't pass
    stay = {"home": tempfile.mkdtemp(dir=work)}
    there = os.path.join(stay["home"], "exchange", "families", "reports")
    put(there, "odd.json", [1])
    put(there, "odder.json", dict(sets[0]["reports"][0], recipe=None))
    one, two, three = sets[0]["reports"]
    put(there, one["job"] + " v1 revit.json", one)
    put(there, two["job"] + " v1 revit.json", dict(two, recipe=dict((k, v) for k, v in two["recipe"].items() if k != "part")))
    put(there, three["job"] + " v1 revit.json", dict(three, result="INCOMPLETE"))
    shown, page, made = press_set([0, all_of_them, True, True] + picks, stay)[:3]
    assert shown[2][1].startswith("1 of") and shown[3][0] == "Build 2 parts?" and made == {label: [n + ".rfa" for n in sorted(names[1:3])]}, (shown, made)
    assert "Load %s too, from where you saved it." % names[0] in page and "All 2 parts are built" in page and "pick DET_Sample Boards" in page, page
    drawn = R.part_print(many, many["families"][0])
    put(there, one["job"] + " v1 revit.json", dict(one, versions=dict(one["versions"], engine="16")))      # another engine drew it
    assert names[0] not in parts_of.built_before(there, many)
    put(there, one["job"] + " v1 revit.json", one)
    for change in (lambda f, s: f["fills"][0].update(fill_type="Another"), lambda f, s: f["planes"][0].update(direction=-f["planes"][0]["direction"]),
                   lambda f, s: s[f["planes"][0]["distance"]].update(value=s[f["planes"][0]["distance"]]["value"] + 1)):
        other = copy.deepcopy(many)
        change(other["families"][0], other["sizes"])
        assert R.part_print(other, other["families"][0]) != drawn and \
            names[0] not in parts_of.built_before(there, other) and names[0] in parts_of.built_before(there, many)
    other = copy.deepcopy(many)                      # another recipe with the same part in it
    other.update(id="another", version=9)
    other["sizes"][other["families"][0]["planes"][0]["distance"]]["source"] = "said again"
    assert R.part_print(other, other["families"][0]) == drawn
    # a part that isn't finished is named, and nobody is told to load the parts
    rows = [{"family": r["job"], "result": r["result"], "saved": "x", "why": "", "done": {"report": r, "file": "x", "catalog": None}} for r in (one, two, three)]
    told = lambda: parts_of.summary({"rows": rows, "folder": "there", "file": "x"}, many)
    assert told()[0].startswith("All 3 parts are built") and "Load Family" in str(told()[1]), told()
    rows[1]["done"]["report"] = dict(two, result="INCOMPLETE", locks=[dict(two["locks"][0], held=0)])
    said = told()
    assert said[0] == "All 3 parts are saved, but 1 isn't finished." and "Load Family" not in str(said[1]) and \
        "Don't load %s yet. It was built and no test size went wrong, but 1 parts held to planes could not be checked." % two["job"] in said[1], said
    rows[1]["done"]["report"] = dict(two, result="INCOMPLETE", refused=[{"why": "Tick Medium by hand"}])
    said = told()
    assert "All 3 parts are built" in said[0] and [s for s in said[1] if s.startswith("Open %s.rfa. Tick Medium by hand" % two["job"])], said
    # one part goes wrong, or Revit won't save, or can't make a new file: the others go on, and nothing wrong is saved
    broken = lambda sim: setattr(sim, "deny", lambda m, a: "No." if m.endswith("NewFilledRegion") or m == "FilledRegion.Create" else None)
    shown, page, made, sets, sim = press_set([0, all_of_them, True] + picks, prepare=broken)
    assert "1 of 3 parts are built and saved." in page and made == {label: ["GEN_Sample Bracket.rfa"]}, (made, page)
    assert [p["saved"] for p in sets[0]["parts"]] == [False, False, True] and len(sets[0]["reports"]) == 3 and "Step 7" in sets[0]["parts"][0]["why"], sets[0]["parts"]
    shown, page, made, sets, sim = press_set([0, all_of_them, True] + picks, prepare=lambda sim: setattr(sim, "no_save", "Not here."))
    assert "0 of 3 parts" in page and not made.get(label) and "Not here." in page and not sim.behind, page
    page = press_set([0, all_of_them, True] + picks[:1] + picks[:1], prepare=lambda sim: sim.template_files.pop(picks[1]))[1] if picks[1:] else page
    assert "What went wrong" in page
    press_set([0, all_of_them, False])
    print("SET OF PARTS PASSED")

    # the whole way with one recipe: the small parts in one go, a new family opened for the main one, and one file to send
    import poche_family_record as known
    stay = {"newer": True}
    shown = press_set([0, all_of_them, True] + picks, stay)[0]
    assert "A newer Poch\u00e9 is out" in shown[0][1] and shown[1][3][1][2] == "Poch\u00e9 opens a new family for it" or shown[1][3][1][2] == "Ready to build", shown[1][3]
    home = os.path.join(stay["home"], "exchange", "families")
    boards, label = names[3], "%s v%s" % (many["id"], many["version"])
    for n in (names[0] + ".0001.rfa", names[0] + ".0002.rfa", "Not one of ours.0001.rfa"):
        put(os.path.join(home, "built", label), n, "a backup")
    stay["newer"] = False
    shown = press_set([0, boards, True], stay)[0]
    assert stay["start"] == boards, "the parts are saved: it begins at the family that holds them"
    assert "newer" not in shown[0][1] and shown[1][3][1][2].startswith("Passed and saved, 2") and shown[1][3][4][2].startswith("Load "), shown[1][3]
    assert shown[-1][0] == boards + " is open" and names[0] in shown[-1][2] and os.path.join(home, "built", label) in shown[-1][2], shown[-1]
    assert sorted(os.listdir(os.path.join(home, "built", label))) == sorted([n + ".rfa" for n in names[:3]] + ["Not one of ours.0001.rfa"])
    assert sorted(os.listdir(os.path.join(home, "backups", label))) == [names[0] + ".0001.rfa", names[0] + ".0002.rfa"]
    sim = stay["sim"]
    main = os.path.join(home, "main", label, boards + ".rfa")
    assert stay["opened"] == main == sim.path and [getattr(v, "level", None) for v in sim.state.all("ViewPlan")] == ["Fine"] and sim.state.all("ViewPlan")[0].scale == 5
    # its parts are loaded by hand, then the next click builds it
    for n in R.needs(many["families"][3]):
        behaviours.load_family(sim.state, n, sim.saved[os.path.join(home, "built", label, n + ".rfa")])
    shown, page, _, _, _ = press_set([0, boards, True], stay)
    assert "Click Save. It has its name already, in " + os.path.dirname(main) in page or "click Save. It has its name already, in " + os.path.dirname(main) in page, page
    assert stay["start"] == boards, "it begins at the family that is open"
    assert "In it too: a picture of the open view and the report of the small parts." in page and "Where this recipe stands: 4 of 4 built" in page, page
    assert "Check that you saved " + boards in page, page
    path = [os.path.join(home, "reports", n) for n in os.listdir(os.path.join(home, "reports")) if n.startswith(boards) and n.endswith(".json")][0]
    whole = R.load(path)
    import base64
    assert base64.b64decode(whole["picture"]["base64"]) == b"a picture of Ref. Level at Fine" and whole["parts_report"]["format"] == "dlg-report-set/1" and whole["format"] == "dlg-report/1"
    # it is saved: that shows by the time of its file
    places, was_home = [os.path.join(home, n) for n in ("built", "main")], os.environ["HOME"]
    os.environ["HOME"] = stay["home"]                # a report names the file from the person's own folder on
    stand = lambda: [r["state"] for r in known.stands(many, os.path.join(home, "reports"), places)]
    assert stand() == ["saved"] * 3 + ["passed"]
    os.utime(main, (os.path.getmtime(path) + 60,) * 2)
    assert whole["family_file"] and known.own_file(whole) == main, (whole.get("family_file"), main)
    assert stand() == ["saved"] * 4 and known.next_step(many, known.stands(many, os.path.join(home, "reports"), places)) is None
    every = known.record(os.path.join(home, "reports"), places)
    assert sorted(every) == sorted(names) and every[boards]["file"] == main and every[boards]["left"] is False and every[boards]["sizes"][0] == every[boards]["sizes"][1] > 0, every
    assert every[names[0]]["part"] == every[names[0]]["whole"] == R.part_print(many, many["families"][0]) and every[names[0]]["saved"]
    # every family says which recipe it comes from: its own print, and that of what is inside it
    line = lambda state: [(p.formula, p.instance) for p in state.params.values() if p.name == "Poche Version"]
    for f, state in zip(many["families"], [sim.saved[os.path.join(home, "built", label, n + ".rfa")] for n in names[:3]] + [sim.state]):
        assert line(state) == [('"%s v%s %s"' % (many["id"], many["version"], R.whole_print(many, f)[7:15]), False)], line(state)
    assert every[boards]["whole"] == R.whole_print(many, many["families"][3]) != every[boards]["part"]
    other = copy.deepcopy(many)                      # a part changes: the family that holds it isn't the same any more
    held = [f for f in other["families"] if f["name"] in R.needs(other["families"][3])][0]
    held["planes"][0].update(direction=-held["planes"][0]["direction"])
    assert R.whole_print(other, other["families"][3]) != every[boards]["whole"] and R.part_print(other, other["families"][3]) == every[boards]["part"]
    # a part from an older Poch\u00e9 is to be built again, until the family that holds it has passed
    folder = os.path.join(home, "reports")
    whole_set = [os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(" set.json")][0]
    kept_as_it_was = R.load(whole_set)
    older = copy.deepcopy(kept_as_it_was)
    older["reports"][0]["versions"]["engine"] = "17"
    put(folder, os.path.basename(whole_set), older)
    row = known.stands(many, folder, places)[0]
    assert row["state"] == "passed before" and row["done"] is (names[0] in R.needs(many["families"][3])), row
    assert not known.stands(dict(many, families=many["families"][:1]), folder, places)[0]["done"]
    put(folder, os.path.basename(whole_set), kept_as_it_was)
    # what else a report can say
    r = R.load(path)
    for change, state in ((dict(result="FAIL"), "went wrong"), (dict(result="INCOMPLETE", to_link=[1]), "step left"), (dict(result="INCOMPLETE", refused=[{"why": "Tick it"}]), "saved"),
                          (dict(recipe=dict(r["recipe"], part="sha256:other")), "drawn differently"), (dict(where="simulator"), "to do")):
        put(os.path.join(home, "reports"), os.path.basename(path), dict(r, **change))
        os.utime(path, (os.path.getmtime(main) - 30,) * 2)
        assert stand()[3] == state and (known.next_step(many, known.stands(many, os.path.join(home, "reports"), places)) is None) == (state == "saved"), (stand(), state)
    # only the file that the family was built in counts, saved after its report
    alone, late = os.path.dirname(path), os.path.getmtime(main)
    def reports_are(*rows):
        for i, (result, own, at) in enumerate(rows):
            p = os.path.join(alone, "%s try %d.json" % (boards, i))
            put(alone, os.path.basename(p), dict(r, result=result, family_file=own, when="2030-01-01 10:%02d" % i))
            os.utime(p, (late + at,) * 2)
        now = known.stands(many, alone, places)[3]
        for i in range(len(rows)):
            os.remove(os.path.join(alone, "%s try %d.json" % (boards, i)))
        return now["state"], now["file"]
    put(alone, os.path.basename(path), dict(r, where="simulator"))
    empty = os.path.join(home, "main", label + " (2)", boards + ".rfa")
    put(os.path.dirname(empty), os.path.basename(empty), "a new family, not built yet")
    os.utime(empty, (late + 100,) * 2)
    good, bad = known.report.PASSED, "FAIL"
    assert reports_are((good, main, -9)) == ("saved", main)
    assert reports_are((good, main, 9))[0] == "passed", "it passed after the file was saved"
    assert reports_are((good, None, -9))[0] == reports_are((good, "", -9))[0] == "passed", "no file is known"
    assert reports_are((good, main, 9), (bad, empty, 200))[0] == "passed", "a new, empty family is not the one that passed"
    assert reports_are((good, main, -9), (bad, main, -5))[0] == "passed", "the build that went wrong was saved over it"
    assert reports_are((good, main, -9), (bad, main, 5)) == ("saved", main), "the build that went wrong was not saved"
    assert reports_are((good, main, -9), (good, main, 5)) == ("saved", main), "checked again, and nothing to save"
    os.remove(empty)
    assert known.for_report(os.path.join(os.path.expanduser("~"), "a", "b.rfa")) == os.path.join("~", "a", "b.rfa") and known.own_file({"family_file": known.for_report(main)}) == main
    # the report stays whole when the writing goes wrong
    import types
    sys.modules.update({"Autodesk": types.ModuleType("Autodesk"), "Autodesk.Revit": types.ModuleType("Autodesk.Revit")})
    sys.modules["Autodesk.Revit"].DB = None          # writing the file asks nothing of Revit
    import poche_family_start as begin
    for m in ("Autodesk", "Autodesk.Revit", "poche_family_start"):
        del sys.modules[m]
    put(alone, "whole.json", {"é": 1})
    wrong, begin.report.as_json = begin.report.as_json, lambda r: 5
    try:
        begin.one_file(os.path.join(alone, "whole.json"), own=main)
        assert False
    except TypeError:
        pass
    finally:
        begin.report.as_json = wrong
    assert R.load(os.path.join(alone, "whole.json")) == {"é": 1} and not [n for n in os.listdir(alone) if n.endswith(".new")]
    os.environ["HOME"] = was_home
    # no picture, or no new family: it says so, and the report is there all the same
    shown, page, _, _, _ = press_set([0, boards, False], stay)
    assert not page
    stay = {}
    press([0, bracket["name"], True], stay=stay, prepare=lambda sim: setattr(sim, "no_picture", "No screen."))
    told = [R.load(os.path.join(stay["home"], "exchange", "families", "reports", n)) for n in os.listdir(os.path.join(stay["home"], "exchange", "families", "reports")) if n.endswith(".json")]
    assert len(told) == 1 and "picture" not in told[0] and "parts_report" not in told[0]
    shown = press_set([0, boards, True] + picks[:1], {}, prepare=lambda sim: sim.template_files.clear())[0]
    assert shown[-1][0] == "The new family didn't open" and "File > New > Family" in shown[-1][1], shown
    # the saved 2D parts made shared. One that Revit won't save is named, and stays as it was
    stay = {}
    press_set([0, all_of_them, True] + picks, stay)
    built = os.path.join(stay["home"], "exchange", "families", "built", label)
    flat = [f["name"] for f in many["families"][:3] if f["kind"] == "2d"]
    is_shared = lambda: [n for n in names[:3] if next(f for f in stay["sim"].saved[os.path.join(built, n + ".rfa")].all("Family") if f.owner).settings.get("FAMILY_SHARED") == 1]
    assert is_shared() == [] and len(flat) == 2
    shown, page, _, _, _ = press_set(["pick", os.path.join(stay["home"], "Downloads", "m.json"), "shared", True], stay)
    assert shown[-1][0] == "Make 2 saved parts shared?" and "2 of 2 parts are shared." in page and is_shared() == sorted(flat, key=names.index), (page, is_shared())
    assert "Open %s, the one you saved." % boards in page and sorted(os.listdir(built)) == sorted(n + ".rfa" for n in names[:3]), page
    assert sorted(os.listdir(os.path.join(stay["home"], "exchange", "families", "backups", label))) == sorted(n + ".0001.rfa" for n in flat)
    page = press_set([0, "shared", True], stay)[1]
    assert page.count("was shared already") == 2 and not stay["sim"].behind, page
    stay["sim"].saved.pop(os.path.join(built, flat[0] + ".rfa"))
    page = press_set([0, "shared", True], stay)[1]
    assert "1 of 2 parts are shared." in page and flat[0] + ".rfa was left as it is: The file could not be found." in page, page
    # a part that a person has open is left alone: by its file however that is spelled, by its name, or because Revit hands it back
    part = os.path.join(built, flat[1] + ".rfa")
    for f in stay["sim"].saved[part].all("Family"):
        f.settings.pop("FAMILY_SHARED", None)
    elsewhere = os.path.join(stay["home"], "a way round")
    os.symlink(built, elsewhere)
    for title, at in ((flat[1] + ".rfa", part), (flat[1], ""), (flat[1].upper() + ".rfa", ""), ("Another title", os.path.join(built, ".", flat[1] + ".rfa")),
                      ("Another title", os.path.join(built, "..", label, flat[1].upper() + ".RFA")), ("Not told", os.path.join(elsewhere, "..", "a way round", flat[1] + ".rfa"))):
        page = press_set([0, "shared", True], stay, prepare=lambda sim: sim.also_open.update({title: at}))[1]
        assert flat[1] + ".rfa is open in Revit. Save and close it" in page and not any(f.settings.get("FAMILY_SHARED") for f in stay["sim"].saved[part].all("Family") if f.owner), (title, at, page)
    import types
    sys.modules.update({"Autodesk": types.ModuleType("Autodesk"), "Autodesk.Revit": types.ModuleType("Autodesk.Revit")})
    sys.modules["Autodesk.Revit"].DB = None
    import poche_family_share as sharing
    for m in ("Autodesk", "Autodesk.Revit", "poche_family_share"):
        del sys.modules[m]
    class Held(object):                              # Revit gives the open one back, and nothing in its name or path said so
        Title, PathName = "Something else", "Z:\\mapped\\other.rfa"
        def Equals(self, other):
            return self is other
    held = Held()
    class App(object):
        Documents = [held]
        def OpenDocumentFile(self, path):
            return held
    assert sharing.share(App(), [part]) == [{"path": part, "said": sharing.OPEN, "ok": False}], "a tick, a save or a close would have raised"
    print("SHARED PARTS PASSED")

    # Load Parts: the saved parts go into the family that holds them, with every link and size tried before and after
    LOAD = os.path.join(os.path.dirname(BUTTON), "..", "Load Parts.pushbutton", "script.py")
    held = R.needs(many["families"][3])
    stay = {}
    press_set([0, all_of_them, True] + picks, stay)
    place = os.path.join(stay["home"], "exchange", "families", "built", label)
    press_set([0, boards, True], stay)
    sim, main = stay["sim"], stay["opened"]

    def pull(answers, trouble=None, prepare=None, title=None, **more):
        """click Load Parts. trouble = what goes wrong with the first part"""
        sim.reload = {held[0]: trouble} if trouble else {}
        sim.path = os.path.join(os.path.dirname(main), (title or boards + " TRIAL") + ".rfa")
        try:
            return press(answers, files=(), stay=stay, tool=LOAD, prepare=prepare, **more)
        finally:
            sim.path = main

    def newest():
        folder = os.path.join(stay["home"], "exchange", "families", "reports")
        return R.load(max([os.path.join(folder, n) for n in os.listdir(folder) if n.startswith("Load parts in ") and n.endswith(".json")], key=os.path.getmtime))

    def forget():
        folder = os.path.join(stay["home"], "exchange", "families", "reports")
        for n in os.listdir(folder):
            if n.startswith("Load parts in "):
                os.remove(os.path.join(folder, n))
    # not a family, nothing saved, and not on a copy yet
    assert "Open the family first" == press([], is_family=False, tool=LOAD)[0][0][0]
    assert press([], tool=LOAD)[0][0][0] == "No saved parts for this family"
    shown = pull([], title=boards)[0]
    assert shown[0][0] == "Try it on a copy first" and "%s TRIAL" % boards in shown[0][2], shown
    # an empty family that is about to be built: its recipe says what it needs
    empty = sim.state.copy()
    forget()
    put(os.path.join(stay["home"], "exchange", "families", "reports"), "Load parts in x revit 1.json", {"where": "revit", "result": "PASS", "trial": True, "parts": [{"said": "loaded over the old one"}]})
    shown, page, files, state = pull([True], title=boards)
    assert shown[0][0] == "Load %d part%s into %s?" % (len(held), "s"[len(held) == 1:], boards) and shown[0][2].count("(new here)") == len(held) and place in shown[0][2], shown
    assert sorted(f.name for f in state.all("Family") if not f.owner and f.name in held) == sorted(held) and "%d of %d parts loaded" % (len(held), len(held)) in page, page
    forget()
    sim.state = empty.copy()
    # the finished family, with the parts loaded by hand
    for n in held:
        behaviours.load_family(sim.state, n, sim.saved[os.path.join(place, n + ".rfa")])
    press_set([0, boards, True], stay)
    whole, links = sim.state.copy(), dict(sim.state.assoc)
    assert links and sim.state.all("FamilyInstance")
    shared = lambda: sorted(f.name for f in sim.state.all("Family") if not f.owner and f.settings.get("FAMILY_SHARED"))
    press_set(["pick", os.path.join(stay["home"], "Downloads", "m.json"), "shared", True], stay)
    for n in held:
        put(place, n + ".0001.rfa", "a backup")
    assert not shared() and pull([False])[1] == "" and not shared()
    shown, page, files, state = pull([True])
    r = newest()
    assert r["result"] == "PASS" and r["kept"] and r["trial"] and not sim.open and not sim.windows, (r["break"], r["cases"])
    assert "0001" not in shown[0][2] and shared() == sorted(set(held) & set(flat)) and state.assoc == links, (shown, shared())
    assert "the family still works as before." in page and "Save this copy, close it and open it once more." in page and [p["shared"] for p in r["parts"] if p["family"] in flat] == ["yes"] * len(set(held) & set(flat)), page
    assert len([c for c in r["cases"] if c["name"].endswith(" +10 mm") and c["numbers"].get("parts that move")]) >= 1, r["cases"]
    assert work not in json.dumps(r) and not [n for n in files if "in progress" in n], files
    # it has run on a copy, so now it runs in the family itself. There is nothing new to load
    shown, page, _, _ = pull([True], title=boards)
    assert "Revit found nothing new in the saved files" in page and "Nothing to do, if the parts" in page and "Shared: yes" in page and not newest()["kept"], page
    # whatever a reload costs is seen, and all of it is undone
    for trouble, words in (("links", "is no longer linked to"), ("gone", "is not where it was."), ("refuse", "was refused: The family can't be loaded."), ("no", "found nothing new in the file")):
        sim.state = whole.copy()
        forget()
        page = pull([True], trouble)[1]
        r = newest()
        assert words in page and (r["result"], sim.state.assoc) == ("PASS" if trouble == "no" else "FAIL", links) and not sim.open, (trouble, page)
        assert r["kept"] is False and (r["kept"] or not shared()), (trouble, r["kept"], shared())
        assert ("so all of it was undone" in page) is (trouble in ("links", "gone")), page
        assert pull([], title=boards)[0][0][0] == "Try it on a copy first", "a trial that failed doesn't open the button"
    # one part is refused and another one goes in
    sim.state = whole.copy()
    other = [n for n in flat if n not in held][0]
    behaviours.load_family(sim.state, other, sim.saved[os.path.join(place, other + ".rfa")])
    sim.saved[os.path.join(place, other + ".rfa")].all("Family")[0].settings["FAMILY_SHARED"] = 1
    page = pull([True], "refuse")[1]
    assert "1 of 2 parts loaded" in page and newest()["kept"] and "Load the parts that were refused by hand." in page and newest()["result"] == "FAIL", page
    # nothing is loaded, without a reason, into a family that doesn't have it yet
    sim.state = empty.copy()
    assert "Revit didn't load it, and gave no reason." in pull([True], "no")[1] and newest()["result"] == "FAIL"
    # a part that can't be measured is no pass, and doesn't open the button
    sim.state = whole.copy()
    forget()
    box_of, M.box_of = M.box_of, lambda rec: None if rec.cls == "FamilyInstance" else box_of(rec)
    try:
        page = pull([True])[1]
    finally:
        M.box_of = box_of
    assert newest()["result"] == "INCOMPLETE" and "look at them yourself: " + held[0] in page and pull([], title=boards)[0][0][0] == "Try it on a copy first", page
    # locks that go without a part moving are told
    sim.state = whole.copy()
    assert "Revit took out" in pull([True], "locks")[1] or "doesn't move as it did before." in newest()["cases"][3]["faults"][0]
    # Revit's own error when it keeps a part undoes that part, and none of its windows shows
    sim.state = whole.copy()

    def grumble(sim):
        sim.deny = lambda m, a: sim.posted.append(("Error", "Constraints are not satisfied.")) if m == "Document.LoadFamily" else None
    page = pull([True], prepare=grumble)[1]
    sim.deny = None
    assert "Revit didn't keep it. Constraints are not satisfied." in page and not shared() and not sim.windows and "Revit loaded none of the parts." in page, page
    # it breaks halfway: undone, with the line and the step
    page = pull([True], prepare=lambda sim: setattr(sim, "deny", lambda m, a: "Not now." if m.endswith(".get_BoundingBox") and shared() else None))[1]
    sim.deny = None
    assert "It stopped at looking at the family again. Not now." in page and not shared() and newest()["undone"], page
    print("LOAD PARTS PASSED")
    # Revit refuses that line: it is told, and the family passes all the same
    for way in ("FamilyManager.SetFormula", "FamilyManager.AddParameter"):
        def no_line(sim, way=way):
            sim.deny = lambda m, a: "No line." if m == way and "Poche Version" in [str(a[0]) if a else ""] + [
                p.name for p in sim.state.params.values() if p.id == getattr(a[0], "_id", None)] else None
        page, state = [press([0, bracket["name"], True], prepare=no_line)[i] for i in (1, 3)]
        assert "all 12 test sizes passed" in page and "No line." in page and "Revit built it" in page and not line(state), (way, page[:3000])
    print("FROM PARTS TO ONE FILE PASSED")

    # a part that swaps: the first click builds and says what to tie, the second one checks the same family
    swapping = sample_recipe.swapping()
    for key in ("tables_approved", "check_stamp"):
        swapping["approval"][key] = {"fingerprint": R.fingerprint(swapping)}
    kinds, swaps = [f["name"] for f in swapping["families"][:2]], {"files": [("downloads", "s.json", dict(build_file, recipe=swapping))]}
    parts = [(k, build_family.build(swapping, standards, k)[1]) for k in kinds]
    assert "Load GEN_Sample Bracket and GEN_Sample Bracket-Long into" in press([0, None], **swaps)[0][1][3][3][2]
    assert kinds[1] in stops("Load the inner family first", [0, panel["name"], False], families=parts[:1], **swaps)[2]
    stay = {}
    shown, page, files, state = press([0, panel["name"], True], parts, stay=stay, **swaps)
    top = page.split("click a line to open it")[0]
    assert "1 step left" in top and "all 42 test sizes passed. One step is left for you." in top and "What went wrong" not in top, top
    order = [top.index(w) for w in ("Tie the 2 parts to Bracket Type (1 step)", "(Bracket 1, Bracket 2). Poch\u00e9 did that for you.", "pick Bracket Type",
                                    "Click Build Family again and pick Check", "Don't tick Lock beside any parameter yet", "Do the step above")]
    assert order == sorted(order) and "TIE THE" not in page and "Tie the 2" not in page.split("click a line to open it")[1], page
    assert stay["selected"] == [e.id for e in state.all("FamilyInstance")] and "Family type parameters, read back" in page, page
    # nothing is tied yet
    shown, page, files, _ = press(["check"], stay=stay, files=())
    assert shown[0][0] == "Check GEN_Sample Panel?" and "Bracket Type" in shown[0][1] and "Nothing was tested yet. Still to tie: Bracket 1, Bracket 2 to Bracket Type." in page, page
    # one is
    behaviours.tie_by_hand(stay["sim"].state, "Bracket Type", [0])
    page = press(["check"], stay=stay, files=(), can_select=False)[1]
    assert "Still to tie: Bracket 2 to" in page and "Tie the part to Bracket Type" in page and "did that for you" not in page, page
    behaviours.tie_by_hand(stay["sim"].state, "Bracket Type")
    shown, page, files, _ = press(["check"], stay=stay, files=())
    top = page.split("click a line to open it")[0]
    assert "PASS" in top and "Bracket Type swaps its parts, and all 42 test sizes passed." in top and "Nothing to lock in Family Types" in top, top
    assert "pick each type and look at it in the 3D view. Then save it as GEN_Sample Panel.rfa" in top and "Tie the" not in page, top
    assert len([f for f in files if f.endswith(".json")]) >= 1 and "Check GEN_Sample Panel?" == shown[0][0]
    # somebody typed a size since, or wants to build something else
    state = stay["sim"].state
    state.values[state.current][state.param_named("Panel Height").id] = 950 / 304.8
    page = press(["check"], stay=stay, files=())[1]
    assert "The open family isn't as it was built." in page and "Panel Height is 950" in page and "Put right what is named above" in page, page
    assert press([None], stay=stay, files=())[1] == ""
    shown, page, _, _ = press(["build", 0, panel["name"], True], stay=stay, files=())
    assert "This family isn't empty. It has the planes " in page.replace("&#39;", "'") and " and 2 placed GEN_Sample Bracket. Delete that, or start from a new family." in page and "Nothing in the family was changed." in page, page
    print("TWO CLICKS PASSED")

    # a 2D file: the inner detail, then the outer one, each in an empty detail item template
    drawing = sample_recipe.drawing()
    for key in ("tables_approved", "check_stamp"):
        drawing["approval"][key] = {"fingerprint": R.fingerprint(drawing)}
    flat_file, flat = dict(build_file, recipe=drawing), {"files": [("downloads", "d.json", dict(build_file, recipe=drawing))]}
    shown, page, files, square = press([0, "DET_Sample Square", True], template="Detail Items", trials=True, **flat)
    assert "all 5 test sizes passed" in page and "TRIED FIRST" not in page and "Parts      4" in shown[2][2], page[:2000]
    assert "Look at it. Then save it as DET_Sample Square.rfa" in page and len(files) == 2, page
    square = [("DET_Sample Square", square)]
    shown, page, files, state = press([0, "DET_Sample Section", True], square, template="Detail Items", **flat)
    assert "test sizes passed" in page and len(state.all("DetailLine") or state.all("DetailCurve")) == 4, (page[:2000], shown)
    # Revit takes no script's way to place the inner one: a person places it, and the second click checks
    plain = copy.deepcopy(drawing)
    hold = plain["families"][1]["nested"][0]
    del hold["links"]
    for key in ("tables_approved", "check_stamp"):
        plain["approval"][key] = {"fingerprint": R.fingerprint(plain)}

    def none(sim):
        sim.flat_in_flat, sim.flat_ways = True, ()
    for lock, words in ((True, "test sizes passed"), (False, "Tube didn't follow at")):
        stay = {}
        page = press([0, "DET_Sample Section", True], square, template="Detail Items", stay=stay, prepare=none,
                     files=[("downloads", "p.json", dict(build_file, recipe=plain))])[1]
        assert "No script can place Tube, so you do that by hand." in page.replace("&#39;", "'") and "Place Tube by hand" in page, page[:3000]
        behaviours.place_by_hand(stay["sim"].state, "DET_Sample Square", [((45, 45, 0), [h["plane"] for h in hold["holds"]])], lock=lock, levels=32768)
        page = press(["check"], stay=stay, files=())[1].replace("&#39;", "'")
        assert words in page, page[:3000]
    page = press([0, "DET_Sample Square", True], **flat)[1]              # the wrong template is open
    assert "This recipe needs 'Detail Items'" in page and "Nothing in the family was changed." in page, page[:2000]

    # a 3D family with a 2D one placed in its views. Revit is asked first, undone, and every answer is in the report, also after a refusal
    holder = sample_recipe.with_part()
    for key in ("tables_approved", "check_stamp"):
        holder["approval"][key] = {"fingerprint": R.fingerprint(holder)}
    dot = [("DET_Sample Dot", build_family.build(holder, build_file["standards"], "DET_Sample Dot")[1])]
    name, files_in = holder["families"][1]["name"], [("downloads", "h.json", dict(build_file, recipe=holder))]

    def answers(prepare=None):
        stay = {}
        _, page, files, state = press([0, name, True], dot, stay=stay, files=files_in, prepare=prepare)
        with io.open(os.path.join(stay["home"], "exchange", "families", "reports", [f for f in files if f.endswith(".json")][0]), encoding="utf-8") as f:
            told = json.load(f)
        rows = [q for q in told["learned"] if q["asked"].startswith("DET_Sample Dot in the view ")]
        return page, told, dict((q["asked"].split("in the view ")[1], q["answer"]) for q in rows), [q for q in rows if q["answer"] != q["expected"]], state
    page, told, said, off, state = answers()
    odd = dict((q["asked"].split("in the view ")[1], q["answer"]) for q in off)
    assert sorted(k.split(", ", 1)[1] for k in odd if k.startswith("Left")) == sorted(["its host", "its work plane"] + ["placing it " + w for w in ("in the view", "on the plane as its work plane",
        "on that work plane as on a face", "on the plane as on a face", "at a point", "on the level")]), odd
    assert "test sizes passed" in page and not told["refused"] and not told["to_place"] and len(state.all("FamilyInstance")) == 3, (page, off)
    assert page.index("Nothing to lock") < page.index("Before you save: load it into a new, empty project") < page.index("Save it as %s.rfa" % name), page
    assert "If Upper Dot and Side Dot can't be seen, don't save the family." in page.replace("&#39;", "'"), page
    assert len(said) == 54 and "swap" not in page and not [q for q in told["learned"] if "trial itself" in q["asked"]], said
    for view in ("Left", "Ref. Level"):
        assert said["%s, both planes moved 7 and 5 mm. It moved" % view] == "7 and 5 mm", said
        assert said["%s, locks still there after that" % view] == 2, said
    for change, view_says, words in (
            (lambda sim: setattr(sim, "no_foreground", True), "It has: Visible", "tick Draw in Foreground"),
            (lambda sim: setattr(sim, "deny", lambda m, args: "Not in a view of this type." if m.endswith("NewFamilyInstance") else None),
             "Not in a view of this type.", "Not in a view of this type."),
            (lambda sim: setattr(sim, "deny", lambda m, args: "No references." if m.endswith("GetReferences") else None), "No references.", "No references.")):
        page, told, said, off, state = answers(change)
        assert [q for q in off if view_says in str(q["answer"])] and words in json.dumps([told["refused"], told["learned"]]), (off, told["break"])
        assert not told["break"] and state.all("Extrusion") and "Before you save" in page or told["to_place"], page
        if "Not in" not in words:                    # one refusal doesn't hide the later answers
            assert said["Left, can its Visible setting follow a parameter"] == "yes", said

    # Revit lets no script place it: the rest is built, a person places the three, and the second click checks the same family
    stay, mid = {}, (0, 0, 0)
    _, page, files, state = press([0, name, True], dot, stay=stay, files=files_in, prepare=lambda sim: setattr(sim, "flat_ways", ()))
    top = page.split("click a line to open it")[0]
    assert "1 step left" in top and "No script can place Upper Dot and Side Dot and Plan Dot, so you do that by hand." in top and "Tick Lock beside" not in top, top
    order = [top.index(w) for w in ("Place 3 2D parts by hand", "set the detail level to Fine", "Click Build Family again and pick Check", "Do the step above")]
    assert order == sorted(order) and "Save the family after the check has passed, not before." in top and "What went wrong" not in top, top
    shown, page, _, _ = press(["check"], stay=stay, files=())
    assert "Check it once you have placed Upper Dot and Side Dot and Plan Dot." in shown[0][1] and "Still to do: place Upper Dot and Side Dot and Plan Dot." in page, page
    # only the two in the side view are missing here. The first time a padlock is left open, and one has the wrong type
    side = copy.deepcopy(holder)
    side["families"][1]["nested"] = [n for n in side["families"][1]["nested"] if n["name"] != "Plan Dot"]
    for n in side["families"][1]["nested"]:
        n["holds"][0]["ref"] = "centre_lr"
    for key in ("tables_approved", "check_stamp"):
        side["approval"][key] = {"fingerprint": R.fingerprint(side)}
    planes = [(mid, (h[0]["plane"], h[1]["plane"])) for h in [n["holds"] for n in side["families"][1]["nested"]]]

    def by_hand(**more):
        stay = {}
        press([0, name, True], dot, stay=stay, files=[("downloads", "h.json", dict(build_file, recipe=side))], prepare=lambda sim: setattr(sim, "flat_ways", ()))
        behaviours.place_by_hand(stay["sim"].state, "DET_Sample Dot", planes, **more)
        before = sorted(stay["sim"].state.elements)
        page = press(["check"], stay=stay, files=())[1]
        assert before == sorted(stay["sim"].state.elements)
        return page.split("click a line to open it")[0]
    top = by_hand(type_name="Large", levels=49154)
    assert "PASS" in top and "all 12 test sizes passed" in top and "Nothing to lock in Family Types" in top and "Save it as %s.rfa" % name in top, top
    top = by_hand(type_name="Large")
    assert "Upper Dot shows at coarse, medium, fine." in top and "tick only medium and fine." in top and "Put right what is named above" in top, top
    top = by_hand(type_name="Large", lock=False, levels=49154)
    assert "Upper Dot and Side Dot didn't follow at" in top.replace("&#39;", "'") and "close the padlock both times" in top and "Close the family without saving" not in top, top
    top = by_hand(type_name="Small")
    assert "Upper Dot has the type Small. Pick Large in the Type Selector." in top and "Put right what is named above" in top, top
    print("2D IN 3D PASSED")

    # a family in a template that brings its own wall and opening
    house = sample_recipe.door()
    for key in ("tables_approved", "check_stamp"):
        house["approval"][key] = {"fingerprint": R.fingerprint(house)}
    house_file = dict(build_file, recipe=house)
    TEMPLATES["Sample Door.rft"] = sample_recipe.door_template(TEMPLATES["Generic Models"])
    leaf = [("DOR_Sample Leaf", build_family.build(house, standards, "DOR_Sample Leaf")[1])]
    given = {"files": [("downloads", "h.json", house_file)], "families": leaf}
    page = press([0, "DOR_Sample Door", True], template="Sample Door.rft", **given)[1]
    assert "test sizes passed" in page, page[:2000]
    plain = dict(TEMPLATES["Generic Models"], category="Doors", builtin="OST_Doors")
    TEMPLATES["no wall"] = plain
    page = press([0, "DOR_Sample Door", True], template="no wall", **given)[1]
    assert "Not built." in page and "'Inside' was not found" in page and "Nothing in the family was changed." in page, page[:2000]
    # that question goes wrong: it is told, and the family is built all the same
    page = press([0, panel["name"], True], [(bracket["name"], build_family.build(recipe, standards, bracket["name"])[1])], prepare=lambda sim: setattr(sim, "deny", lambda m, a: "Not that." if m == "ElementTransformUtils.MoveElement" and sim.state.elements[a[1]._id].cls == "ReferencePlane" else None))[1]
    assert "Revit said: Not that." in page and "test sizes passed" in page, page
    print("BUTTON PASSED")

    # ---- 3. the Dynamo graph: the same engine, and the same numbers as the button's
    import compare
    import make_dynamo
    template = make_dynamo.text_of(make_dynamo.code())
    assert "import *" not in template and "import System" not in template and "traceback" not in template.replace("_traceback", "")

    def play(text, families=(), is_family=True, category="Generic Models"):
        """open the graph and press Run. Returns (what Watch shows, the saved report or None, finished family)."""
        home = tempfile.mkdtemp(dir=work)
        nodes = json.loads(text)["Nodes"]
        assert nodes[0]["Engine"] == "CPython3"
        path = put(os.path.basename(home), "node.py", nodes[0]["Code"])
        sim = hosts.new_sim(CALLS, TEMPLATES[category], "dynamo", families)
        if not is_family:
            sim.document = None
        keep = os.environ.get("HOME"), os.environ.get("USERPROFILE")
        os.environ["HOME"] = os.environ["USERPROFILE"] = home
        try:
            result = hosts.run_script(path, sim, watch="poche_family_engine.py")
        finally:
            for name, v in zip(("HOME", "USERPROFILE"), keep):
                os.environ.pop(name, None) if v is None else os.environ.update({name: v})
        if result.status in ("crashed", "not known") or result.out is None:
            raise result.error
        assert not [m for m in sys.modules if m == "pyrevit" or m == "poche_family_engine"], "modules were left behind"
        saved = os.path.join(home, "Documents", "DLG Revit Reports")
        found = [os.path.join(saved, n) for n in os.listdir(saved) if n.endswith(".json")] if os.path.isdir(saved) else []
        return result.out, R.load(found[0]) if found else None, sim.state
    families = []
    for f, (_, mine) in zip(recipe["families"], build_family.build_all(recipe, standards)):
        shown, r, state = play(make_dynamo.fill(template, build_file, f["name"]), families)
        assert "test sizes passed" in shown[0] and r["versions"]["host"] == "Dynamo", shown[:12]
        assert compare.compare_cases(mine["cases"], r["cases"])[0] == [] and compare.compare_logs(mine["log"], r["log"]) == []
        assert all(q["answer"] == q["expected"] for q in r["learned"])
        families.append((f["name"], state))
    families = []
    for f, (_, mine) in zip(drawing["families"], build_family.build_all(drawing, standards)):
        shown, r, state = play(make_dynamo.fill(template, flat_file, f["name"]), families, category="Detail Items")
        assert "test sizes passed" in shown[0] and compare.compare_cases(mine["cases"], r["cases"])[0] == [], shown[:12]
        families.append((f["name"], state))
    shown, r, _ = play(make_dynamo.fill(template, house_file, "DOR_Sample Door"), leaf, category="Sample Door.rft")
    mine = build_family.build(house, standards, "DOR_Sample Door", leaf)[0]
    assert "test sizes passed" in shown[0] and compare.compare_cases(mine["cases"], r["cases"])[0] == [], shown[:12]
    assert "empty template" in play(template)[0][0]
    assert play(make_dynamo.fill(template, build_file, bracket["name"]), is_family=False)[0][0].startswith("Open a new family")
    assert play(make_dynamo.fill(template, old, bracket["name"]))[0][0].startswith("NOT BUILT")
    shown, r, _ = play(make_dynamo.fill(template, build_file, panel["name"]))
    assert "is not loaded" in shown[0] and r["break"]["lines"] and r["break"]["undone"], shown[:5]
    assert r["versions"]["code"] == run.code_on_disk(), "the graph and the button must say that they run the same code"
    broken = template.replace(make_dynamo.RECIPE, "bm90IGpzb24=").replace(make_dynamo.FAMILY, "eA==")
    shown = play(broken)[0]
    assert shown[0].startswith("FAILED") and "JSONDecodeError" in shown[1] and "node.py line" in shown[2] and "Send this file" in shown[-1], shown
    print("DYNAMO GRAPH PASSED (same steps, same numbers as the engine alone)")
    handed = "/mnt/project-files/Revit simulator/dynamo/family.template.dyn"
    if os.path.isfile(handed) and make_dynamo.read(handed) != template:
        print("NOTE: the template the family page uses is older than lib/. Write it again with make_dynamo.py")
finally:
    shutil.rmtree(work)
