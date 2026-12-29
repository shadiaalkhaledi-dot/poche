# -*- coding: utf-8 -*-
"""The Door Check button without Revit: a made-up model is read, checked and shown in the real window with stand-in
controls. All doors here are invented.
Run: python tests/test_doors_window.py     Reading and checking run again in real IronPython when .NET is there."""
from __future__ import print_function
import io
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
CLI = sys.platform == "cli"


# ---- a made-up Revit ---------------------------------------------------------------------------
class NS(object):
    def __init__(self, **k):
        self.__dict__.update(k)


class Word(object):
    """an enum's value."""
    def __init__(self, text):
        self.text = text

    def ToString(self):
        return self.text


class Id(object):
    def __init__(self, n):
        self.Value = n if isinstance(n, int) else {"doors": -9}[n]

    def ToString(self):
        return u"%d" % self.Value

    def __eq__(self, other):
        return isinstance(other, Id) and other.Value == self.Value

    def __ne__(self, other):
        return not self == other

    __hash__ = None


Id.InvalidElementId = Id(-1)


class Bip(object):
    made = {}

    def __init__(self, n, name):
        self.n, self.name = n, name
        Bip.made[n] = self


NAMES = ("ALL_MODEL_MARK ELEM_FAMILY_PARAM ELEM_TYPE_PARAM ELEM_FAMILY_AND_TYPE_PARAM ALL_MODEL_TYPE_NAME ALL_MODEL_FAMILY_NAME "
         "DOOR_FIRE_RATING FIRE_RATING ROOM_NAME ROOM_NUMBER VIEW_PHASE VIEW_PHASE_FILTER INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM DOOR_WIDTH").split()
for i, name in enumerate(NAMES):
    setattr(Bip, name, Bip(-100 - i, name))
LENGTH = Word(u"length")


class Param(object):
    def __init__(self, kind, value, shown=None, spec=None):
        self.StorageType, self.value, self.shown = Word(kind), value, shown
        self.Definition = NS(GetDataType=lambda: spec)

    def AsString(self):
        return self.value if self.StorageType.text == "String" else None

    def AsValueString(self):
        return self.shown

    def AsDouble(self):
        return self.value

    def AsElementId(self):
        return self.value


def text(v):
    return Param("String", v)


class Element(object):
    IsTemplate = False

    def __init__(self, doc, name=u"", params=None, **k):
        doc.next += 1
        self.Id, self.UniqueId, self.Name, self.params, self.Document = Id(doc.next), u"u%d" % doc.next, name, params or {}, doc
        self.DemolishedPhaseId, self.DesignOption, self.status = Id(-1), None, Word("New")
        self.Category = None
        self.__dict__.update(k)
        doc.all[doc.next] = self

    def get_Parameter(self, key):
        assert key is not None
        return self.params.get(key)

    def GetTypeId(self):
        return self.kind.Id

    def GetPhaseStatus(self, phase):
        return self.status


class Door(Element):
    def __init__(self, doc, mark, kind, host=None, to=None, params=None, listed=True, level=None, **k):
        p = {Bip.ALL_MODEL_MARK: text(mark)}
        p.update(params or {})
        self.SuperComponent, self.to = None, to
        Element.__init__(self, doc, u"", p, Symbol=kind, kind=kind, Host=host, LevelId=(level or doc.level).Id, **k)
        self.Category = NS(Id=Id("doors"))
        doc.doors.append(self)
        if listed:
            doc.listed.append(self)

    def get_ToRoom(self, phase):
        assert phase is self.Document.Phases[-1], phase
        return self.to

    def get_FromRoom(self, phase):
        return None


class Wall(Element):
    pass


class ViewSchedule(Element):
    pass


class Collector(object):
    def __init__(self, doc, view=None):
        self.doc, self.view = doc, view

    def OfClass(self, kind):
        return self.doc.schedules

    def OfCategory(self, kind):
        assert kind == "doors"
        return self

    def WhereElementIsNotElementType(self):
        return self.doc.doors if self.view is None else self.doc.listed


def field(pid, heading, name=None, kind="Instance", hidden=False):
    return NS(ParameterId=pid, ColumnHeading=heading, FieldType=Word(kind), IsHidden=hidden, GetName=lambda: name or heading)


def schedule(doc, name, fields, params=None, **k):
    d = dict(CategoryId=Id("doors"), IsKeySchedule=False, IsMaterialTakeoff=False, GetFieldOrder=lambda: list(range(len(fields))),
             GetField=lambda i: fields[i])
    d.update(k)
    s = ViewSchedule(doc, name, params, Definition=NS(**d))
    doc.schedules.append(s)
    return s


def model():
    """8 doors on the schedule, one it leaves out, and some that aren't doors to check."""
    doc = NS(next=0, all={}, doors=[], listed=[], schedules=[], IsFamilyDocument=False, IsModelInCloud=False, IsWorkshared=False,
             PathName=u"C:/made up.rvt", Title=u"made up")
    doc.GetElement = lambda i: doc.all.get(i.Value)
    doc.level, up = Element(doc, u"Level 1"), Element(doc, u"Level 2")
    doc.Phases = [Element(doc, u"Existing"), Element(doc, u"New")]
    hw, mat = u"definition of hardware", u"definition of material"           # what GetDefinition gives for the office's own
    e_hw, e_mat = Element(doc, GetDefinition=lambda: hw), Element(doc, GetDefinition=lambda: mat)
    rated = Element(doc, u"Stud wall", {Bip.FIRE_RATING: text(u"1 h")})
    plain = Element(doc, u"Glass wall", {Bip.FIRE_RATING: text(None)})
    wall, glass = Wall(doc, kind=rated), Wall(doc, kind=plain)
    room = Element(doc, u"Lobby 100", {Bip.ROOM_NAME: text(u"Lobby"), Bip.ROOM_NUMBER: text(u"100")})

    def kind(name, rating):
        return Element(doc, name, {Bip.DOOR_FIRE_RATING: text(rating), Bip.DOOR_WIDTH: Param("Double", 3.0, u"900", LENGTH)})
    fire, bare = kind(u"Single, rated", u"45 min"), kind(u"Single", None)
    bare.params[Bip.DOOR_WIDTH] = Param("Double", 0.0, u"0", LENGTH)

    def own(h, m=u"Steel"):
        return {hw: text(h), mat: Param("ElementId", Id(5) if m else Id(-1), m or u"<By Category>")}
    for i in range(1, 6):
        Door(doc, u"%d" % i, fire, wall, room, own(u"HW-01"))
    Door(doc, u"5", fire, wall, room, own(u"HW01"), level=up)
    Door(doc, None, bare, wall, None, own(u"", None), level=up)
    Door(doc, u"7", fire, glass, room, own(u"HW-01"), level=up)
    front = Door(doc, u"8", bare, None, room, own(u"HW-01"), listed=False, level=up)
    front.SuperComponent = Element(doc, u"a storefront", SuperComponent=None, Category=NS(Id=Id(-5)))      # still a door
    leaf = Door(doc, None, bare, wall)
    leaf.SuperComponent = Element(doc, SuperComponent=doc.doors[0])          # two deep
    Door(doc, None, bare, wall, DesignOption=NS(IsPrimary=False))
    Door(doc, None, bare, wall, listed=False, status=Word("Existing"), DemolishedPhaseId=doc.Phases[1].Id)
    Door(doc, None, bare, wall, listed=False, status=Word("Past"), DemolishedPhaseId=doc.Phases[0].Id)
    doc.doors.append(Element(doc, u"not a family instance"))
    shows = Element(doc, u"Show New", GetPhaseStatusPresentation=lambda s: "no" if s.text == "Existing" else "by category")
    phase = {Bip.VIEW_PHASE: Param("ElementId", doc.Phases[1].Id), Bip.VIEW_PHASE_FILTER: Param("ElementId", shows.Id)}
    bip = lambda b: Id(b.n)                                                  # noqa: E731
    schedule(doc, u"Door Schedule", [
        field(bip(Bip.ALL_MODEL_MARK), u"No."), field(bip(Bip.DOOR_WIDTH), u"Width", kind="ElementType"),
        field(e_mat.Id, u"Material", u"Door Material"), field(e_hw.Id, u"Hardware set"),
        field(bip(Bip.DOOR_FIRE_RATING), u"Rating", u"Fire Rating", "ElementType"), field(bip(Bip.ROOM_NAME), u"To", u"To Room: Name", "ToRoom"),
        field(Id(-1), u"Count", kind="Count"), field(rated.Id, u"Odd"), field(e_mat.Id, u"Material", u"Frame Material"), field(e_hw.Id, u"Secret", hidden=True)], phase)
    schedule(doc, u"A smaller one", [field(e_hw.Id, u"FRR", u"Office rating")], phase)
    schedule(doc, u"Hardware keys", [], IsKeySchedule=True)
    schedule(doc, u"Windows", [], CategoryId=Id(-8))
    doc.schedules.append(ViewSchedule(doc, u"Template", IsTemplate=True, Definition=None))
    return doc


if not CLI:
    import test_dialogs as T              # noqa: E402   (runs its own tests first)
    pyrevit = T.pyrevit
else:
    pyrevit = types.ModuleType("pyrevit")
    pyrevit.DB = NS()
    sys.modules["pyrevit"] = pyrevit
    system = types.ModuleType("System")
    sys.modules["System"] = system
sys.modules["System"].Enum = NS(ToObject=lambda kind, n: Bip.made[n])
pyrevit.DB.__dict__.update(
    ElementId=Id, BuiltInCategory=NS(OST_Doors="doors"), BuiltInParameter=Bip, FilteredElementCollector=Collector, ViewSchedule=ViewSchedule,
    FamilyInstance=Door, Wall=Wall, SpecTypeId=NS(Length=LENGTH), PhaseStatusPresentation=NS(DontShow="no"))
import poche_doors as C                   # noqa: E402
import poche_doors_revit as R             # noqa: E402

# ---- reading -------------------------------------------------------------------------------------
doc = model()
some = R.schedules(doc)
assert [n for u, n, s in some] == [u"A smaller one", u"Door Schedule"]
got = R.read(doc, some[1][2])
assert got.columns == [u"Width", u"Material (Door Material)", u"Hardware set", u"Rating", u"To", u"Material (Frame Material)"], got.columns
assert got.rating == u"Rating" and got.spelled == [u"Hardware set", u"Rating"], (got.rating, got.spelled)
assert len(got.doors) == 9 and got.notes == [
    u"2 doors are left out: the schedule's phase doesn't show them.", u"2 columns are not checked, because Revit works them out."], got.notes
one, seven, last = got.doors[0], got.doors[6], got.doors[8]
assert one["values"] == {u"Width": u"900", u"Material (Door Material)": u"Steel", u"Hardware set": u"HW-01", u"Rating": u"45 min",
                         u"To": u"Lobby", u"Material (Frame Material)": u"Steel"}, one
assert (one["room"], one["level"], one["wall"], one["wall_rating"], one["type"]) == (u"Lobby 100", u"Level 1", u"Stud wall", u"1 h", u"Single, rated")
assert not any(seven["values"].values()) and seven["room"] == u"" and not last["walled"] and not last["scheduled"] and one["scheduled"]
small = R.read(doc, some[0][2])                                      # the office's own parameter, by its name
assert small.rating == u"FRR" and small.doors[0]["rating"] == u"HW-01"
bare = R.read(doc)                                                   # no schedule: marks and ratings only
assert bare.columns == [] and bare.rating is None and bare.doors[0]["rating"] == u"45 min" and all(d["scheduled"] for d in bare.doors)
assert bare.notes == [u"2 doors are left out: the model says they are demolished."] and len(bare.doors) == 9
print("READING PASSED")

# ---- what it says ----
d = C.Desk(got.doors, got.columns, got.rating, got.spelled)
assert [(x.Text, x.State) for x in d.kinds()] == [
    (u"Everything", u"5"), (u"Empty fields", u"2"), (u"No mark", u"1"), (u"Mark used twice", u"2"), (u"Door or wall has no rating", u"2"),
    (u"Written two ways", u"1"), (u"Not in the schedule", u"1")], [(x.Text, x.State) for x in d.kinds()]
assert [(x.Text, x.State, x.Mark) for x in d.ticks()][0] == (u"Width", u"2 empty", u"on")
assert [(x.Kind, x.Code, x.Text) for x in d.lines()] == [
    (u"head", u"", u"Level 1"), (u"door", u"5", u"Lobby 100"), (u"head", u"", u"Level 2"), (u"door", u"None", u"No room"),
    (u"door", u"5", u"Lobby 100"), (u"door", u"7", u"Lobby 100"), (u"door", u"8", u"Lobby 100")]
assert d.lines()[3].State == (u"Width, Material (Door Material), Hardware set, To and Material (Frame Material) are empty\nNo mark\n"
                              u"Wall says 1 h, door has no fire rating"), d.lines()[3].State
for c in list(d.ticked):
    d.tick(c)
assert d.count[None] == 5 and u"Empty fields" not in [x.Text for x in d.kinds()] and set(d.kept.values()) == set([False])
d.tick(u"Width")
d.kind = C.EMPTY
assert [x.State for x in d.lines() if x.Kind == u"door"] == [u"Width is empty"] * 2 and len(d.rows()) == 2
d.tick(u"Width")
assert d.kind is None                                                # nothing of that kind any more
d.search = u"glass"
assert d.lines() == []
d.search = u"RATED 7"
assert [x.Code for x in d.lines()] == [u"", u"7"]
print("DESK PASSED")

work = tempfile.mkdtemp()
try:
    m = C.Memory(os.path.join(work, u"doors", u"projects.json"))
    m.keep(u"a", schedule=u"x", ticks={u"Largeur \u00e9": True})
    m.keep(u"a", kind=None)
    assert C.Memory(m.path).get(u"a") == {u"schedule": u"x", u"ticks": {u"Largeur \u00e9": True}, u"kind": None}
    for wrong in (u"[]", u"not json"):
        with io.open(m.path, "w", encoding="utf-8") as f:
            f.write(wrong)
        assert C.Memory(m.path).get(u"a") == {}
finally:
    shutil.rmtree(work)
print("MEMORY PASSED")

if CLI:
    import time
    many = [dict(got.doors[i % 9], id=u"d%d" % i, mark=u"%d" % i) for i in range(3000)]
    began = time.time()
    C.Desk(many, got.columns, got.rating, got.spelled).lines()
    print("3,000 DOORS: %.1f s for each tick" % (time.time() - began))
    sys.stdout.flush()
    os._exit(0)                                                      # what follows needs Python 3

# ---- the window and the button, with stand-in controls ----------------------------------------------
Plain = T.El


class Control(Plain):
    """also lists that take their lines from the script."""
    def __init__(self, node):
        Plain.__init__(self, node)
        self._one = None

    @property
    def ItemsSource(self):
        return self.Items

    @ItemsSource.setter
    def ItemsSource(self, lines):
        self.Items, had, self._one = list(lines), self._one, None
        if had is not None:
            self.SelectionChanged.fire(self, None)

    @property
    def SelectedItem(self):
        return self._one

    @SelectedItem.setter
    def SelectedItem(self, item):
        assert item is None or item in self.Items
        if item is not self._one:
            self._one = item
            self.SelectionChanged.fire(self, None)


import poche_dialogs as D                 # noqa: E402
import poche_doors_window as W            # noqa: E402
import poche_xlsx as X                    # noqa: E402


def seen(el):
    return el.Visibility == T.Vis.Visible


def choose(lb, **k):
    lb.SelectedItem = [x for x in lb.Items if all(getattr(x, a) == v for a, v in k.items())][0]


work = tempfile.mkdtemp()
os.environ["POCHE_EXCHANGE"] = work
log, opened = [], []
pyrevit.revit = types.SimpleNamespace(doc=doc, uidoc=u"the screen")
R.show = lambda uidoc, eid: log.append((uidoc, eid.Value))
os.startfile = opened.append
SCRIPT_FILE = os.path.join(HERE, "..", "Poche.tab", "Rooms.panel", "Door Check.pushbutton", "script.py")


def press(*steps):
    """presses the button. Each step is what the person does in the next window. Everything has to be used."""
    del log[:], opened[:]
    T.SCRIPT.extend(steps)
    with io.open(SCRIPT_FILE, encoding="utf-8") as f:
        exec(compile(f.read(), SCRIPT_FILE, "exec"), {"__file__": SCRIPT_FILE, "__name__": "button"})
    assert not T.SCRIPT, T.SCRIPT


def pick(name):
    def step(w):
        w.list_lb.SelectedItem = [i for i in w.list_lb.Items if name in w.texts[int(i.Tag)]][0]
        T.click(w.ok_b)
    return step


def first(w):
    assert u"9 doors in this model, compared with the schedule Door Schedule. 5 need a look." in ABOUT[-1], ABOUT
    assert not seen(w.door_p) and seen(w.pick_tb) and not w.show_b.IsEnabled and seen(w.schedule_b) and not seen(w.none_tb)
    assert len(w.doors_lb.Items) == 7 and u"building code" in w.notes_tb.Text and u"Revit works them out" in w.notes_tb.Text
    choose(w.doors_lb, Code=u"None")
    assert seen(w.door_p) and w.door_tb.Text == u"Door with no mark" and w.place_tb.Text == u"No room, Level 2" and w.show_b.IsEnabled
    assert len(w.said_ic.Items) == 3 and [(x.Code, x.Text, x.Mark) for x in w.fields_ic.Items][:2] == [
        (u"Type", u"Single", u""), (u"Width", u"Empty", u"check")] and w.fields_ic.Items[-1].Text == u"Stud wall, 1 h"
    choose(w.ticks_lb, Text=u"Width")
    assert [(x.Code, x.Mark) for x in w.fields_ic.Items][1] == (u"Width", u"none") and w.door_tb.Text == u"Door with no mark"
    choose(w.ticks_lb, Text=u"Width")                       # the same line again
    assert w.ticks_lb.Items[0].Mark == u"on"
    choose(w.ticks_lb, Text=u"To")
    choose(w.kinds_lb, Text=u"Mark used twice")
    assert [x.Code for x in w.doors_lb.Items] == [u"", u"5", u"", u"5"] and not seen(w.door_p) and not w.show_b.IsEnabled
    T.click(w.show_b)
    assert not w.closed
    w.search_tb.Text = u"level 2"
    assert len(w.doors_lb.Items) == 2 and not seen(w.hint_tb)
    T.click(w.excel_b)
    assert w.foot_tb.Text.startswith(u"Saved and opened: Door check made up 20"), w.foot_tb.Text
    assert X.read_table(opened[0])[1][0][:3] == [u"5", u"Level 2", u"Lobby 100"], X.read_table(opened[0])
    w.search_tb.Text = u"nothing like this"
    assert seen(w.none_tb) and w.none_tb.Text.startswith(u"Nothing here") and not w.excel_b.IsEnabled
    w.search_tb.Text = u""
    w.save = lambda rows: 1 / 0
    T.click(w.excel_b)
    assert w.foot_tb.Text.startswith(u"The list was not saved") and not w.closed
    choose(w.doors_lb, Kind=u"door")
    w.doors_lb.MouseDoubleClick.fire(w.doors_lb, types.SimpleNamespace(OriginalSource=object()))
    assert not w.closed                                     # the scroll bar
    line = w.doors_lb.SelectedItem
    w.doors_lb.MouseDoubleClick.fire(w.doors_lb, types.SimpleNamespace(OriginalSource=types.SimpleNamespace(DataContext=line)))
    assert w.closed


ABOUT, real = [], W.show


def spy(desk, about, save, more=False):
    ABOUT.append(about)
    was, T.El = T.El, Control
    try:
        return real(desk, about, save, more)
    finally:
        T.El = was


W.show = spy
try:
    press(pick(u"door schedule"), first)
    assert log == [(u"the screen", doc.doors[4].Id.Value)], log

    def second(w):                                          # no question, and it opens where it was left
        assert w.kinds_lb.SelectedItem.Text == u"Mark used twice" and w.door_tb.Text == u"Door 5"
        assert [x.Mark for x in w.ticks_lb.Items if x.Text == u"To"] == [u""]
        T.click(w.schedule_b)
    press(second, pick(u"smaller"), lambda w: T.press(w, T.Key.Escape))
    assert not log and u"A smaller one" in ABOUT[-1]
    press(lambda w: T.click(w.schedule_b), lambda w: T.press(w, T.Key.Escape))       # changed their mind
    doc.schedules = [s for s in doc.schedules if s.UniqueId != some[0][0]]
    press(lambda w: seen(w.schedule_b) and 1 / 0 or T.press(w, T.Key.Escape))        # one is left: not asked
    doc.schedules = []
    press(lambda w: (seen(w.columns_p) and 1 / 0, T.press(w, T.Key.Escape)))
    assert u"has no door schedule" in ABOUT[-1]
    with io.open(os.path.join(work, u"doors", u"projects.json"), "w", encoding="utf-8") as f:
        f.write(u"[]")
    doc.doors = doc.doors[:4]                               # nothing wrong at all
    press(lambda w: (seen(w.none_tb) or 1 / 0, seen(w.pick_tb) and 1 / 0, T.press(w, T.Key.Escape)))
    assert ABOUT[-1].endswith(u"Nothing needs a look."), ABOUT[-1]
    doc.doors = []
    press(lambda w: T.click(w.ok_b))
    doc.IsFamilyDocument = True
    press(lambda w: T.click(w.ok_b))
    print("WINDOW AND BUTTON PASSED")
finally:
    shutil.rmtree(work)

sys.path.insert(0, os.path.join(HERE, "simulator"))
import subprocess                         # noqa: E402
import in_ironpython                      # noqa: E402
if in_ironpython.console() is None:
    print("IronPython skipped: no .NET here")
else:
    for test in ("test_doors.py", os.path.basename(__file__)):
        done = subprocess.run(["dotnet", in_ironpython.console(), os.path.join(HERE, test)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True)
        print("\n".join("IronPython: " + x for x in done.stdout.strip().splitlines()))
        assert done.returncode == 0
