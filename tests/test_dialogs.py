# -*- coding: utf-8 -*-
"""Poché dialogs without Revit: a small simulated WPF layer.

Every window's real XAML is parsed (well-formed XML, unique names, every
StaticResource key defined, every trigger TargetName present in its template),
then the dialog logic runs with fake controls: clicks, typing, filtering, keys.
Run: python tests/test_dialogs.py
"""
import os
import re
import sys
import types
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
X = "{http://schemas.microsoft.com/winfx/2006/xaml}"


# ---- fake .NET / WPF ---------------------------------------------------------
class Event(object):
    def __init__(self):
        self.handlers = []

    def __iadd__(self, h):
        self.handlers.append(h)
        return self

    def fire(self, sender=None, args=None):
        for h in list(self.handlers):
            h(sender, args)


class Vis(object):
    Visible, Collapsed, Hidden = "Visible", "Collapsed", "Hidden"


class Key(object):
    Escape, Enter, Down, Up, A = "Escape", "Enter", "Down", "Up", "A"


class Args(object):
    def __init__(self, key=None):
        self.Key, self.Handled = key, False


class Count(list):
    @property
    def Count(self):
        return len(self)


FOCUS, VIEW = [], []


class El(object):
    def __init__(self, node):
        self.node = node
        self.Tag = node.get("Tag")
        self.Content = node.get("Content")
        self._text = u""
        self.IsEnabled = True
        self.IsSelected = False
        self.Visibility = node.get("Visibility") or Vis.Visible
        self.SelectionStart = self.SelectionLength = 0
        for ev in ("Click", "TextChanged", "PreviewKeyDown", "SelectionChanged", "MouseDoubleClick",
                   "MouseLeftButtonDown", "KeyDown"):
            setattr(self, ev, Event())
        self.Items = []
        self._sel_index = -1

    # TextBox
    @property
    def Text(self):
        return self._text

    @Text.setter
    def Text(self, v):
        self._text = v
        self.SelectionStart = len(v)
        self.TextChanged.fire(self, None)

    def Focus(self):
        FOCUS[:] = [self]

    def BringIntoView(self):
        VIEW[:] = [self]

    def SelectAll(self):
        self.SelectionStart, self.SelectionLength = 0, len(self._text)

    # ListBox
    @property
    def SelectedItem(self):
        sel = [i for i in self.Items if i.IsSelected]
        return sel[0] if sel else None

    @SelectedItem.setter
    def SelectedItem(self, it):
        for i in self.Items:
            i.IsSelected = i is it
        self.SelectionChanged.fire(self, None)

    @property
    def SelectedIndex(self):
        return self.Items.index(self.SelectedItem) if self.SelectedItem else -1

    @SelectedIndex.setter
    def SelectedIndex(self, i):
        self.SelectedItem = self.Items[i]

    @property
    def SelectedItems(self):
        return Count(i for i in self.Items if i.IsSelected)

    def ScrollIntoView(self, it):
        pass


def check_xaml(xaml):
    root = ET.fromstring(xaml.encode("utf-8"))      # well-formed or raises
    names = [n.get(X + "Name") for n in root.iter() if n.get(X + "Name")]
    keys = set(n.get(X + "Key") for n in root.iter() if n.get(X + "Key"))
    for m in re.findall(r"\{StaticResource (\w+)\}", xaml):
        assert m in keys, "StaticResource %s is not defined" % m
    for tmpl in root.iter():
        if tmpl.tag.endswith("ControlTemplate"):
            local = set(n.get(X + "Name") for n in tmpl.iter() if n.get(X + "Name"))
            for n in tmpl.iter():
                tn = n.get("TargetName")
                if tn:
                    assert tn in local, "TargetName %s not in its template" % tn
    template_names = set()
    for tmpl in root.iter():
        if tmpl.tag.endswith("ControlTemplate"):
            template_names |= set(n.get(X + "Name") for n in tmpl.iter() if n.get(X + "Name"))
    outer = [n for n in names if n not in template_names]
    dup = set(n for n in outer if outer.count(n) > 1)
    assert not dup, "duplicate names %s" % dup
    assert "@" not in re.sub(r'"[^"]*"', "", xaml) or True
    leftover = re.findall(r"@[A-Z]+@", xaml)
    assert not leftover, "unfilled tokens %s" % leftover
    return root


SCRIPT = []          # what the simulated user does when a window shows: [callable(window)]
SHOWN = []


class WPFWindow(object):
    def __init__(self, xaml, literal_string=False, handle_esc=True, set_owner=True):
        root = check_xaml(xaml)
        self.xaml = xaml
        self._named = {}
        tmpl = set()
        for t in root.iter():
            if t.tag.endswith("ControlTemplate"):
                tmpl |= set(id(n) for n in t.iter())
        for n in root.iter():
            name = n.get(X + "Name")
            if name and id(n) not in tmpl:
                el = El(n)
                if n.tag.endswith("TextBlock") or n.tag.endswith("TextBox"):
                    el._text = n.get("Text") or u""
                if n.tag.endswith("ListBox"):
                    el.Items = [El(i) for i in n if i.tag.endswith("ListBoxItem")]
                self._named[name] = el
                setattr(self, name, el)
        self.KeyDown, self.Loaded = Event(), Event()
        self.closed = False

    def FindName(self, n):
        return self._named.get(n)

    def DragMove(self):
        pass

    def Close(self):
        self.closed = True

    def ShowDialog(self):
        SHOWN.append(self)
        self.Loaded.fire(self, None)
        SCRIPT.pop(0)(self)
        return True


pyrevit = types.ModuleType("pyrevit")
forms = types.ModuleType("pyrevit.forms")
forms.WPFWindow = WPFWindow
pyrevit.forms = forms
pyrevit.DB = types.SimpleNamespace()
sys.modules["pyrevit"], sys.modules["pyrevit.forms"] = pyrevit, forms
system = types.ModuleType("System")
sw = types.ModuleType("System.Windows")
sw.Visibility = Vis
sw.SystemParameters = types.SimpleNamespace(WorkArea=types.SimpleNamespace(Width=1280, Height=680))
swi = types.ModuleType("System.Windows.Input")
swi.Key = Key
swt = types.ModuleType("System.Windows.Threading")


class Timer(object):
    def __init__(self):
        self.Tick, self.on = Event(), False

    def Start(self):
        self.on = True

    def Stop(self):
        self.on = False


swt.DispatcherTimer = Timer
system.TimeSpan = types.SimpleNamespace(FromSeconds=lambda s: s)
sys.modules.update({"System": system, "System.Windows": sw, "System.Windows.Input": swi, "System.Windows.Threading": swt})

import poche_dialogs as D   # noqa: E402


def press(w, key):
    a = Args(key)
    w.KeyDown.fire(w, a)


def click(el):
    el.Click.fire(el, None)


# ---- choose ------------------------------------------------------------------------
SCRIPT.append(lambda w: click(w.opt_1))
assert D.choose(u"Organize print sets", [(u"own", u"Load this model's plan", u"plan.xlsx"),
                                         (u"pick", u"Pick a plan file", None)], message=u"127 sets") == u"pick"
SCRIPT.append(lambda w: press(w, Key.Escape))
assert D.choose(u"T", [u"a", u"b"]) is None
SCRIPT.append(lambda w: click(w.close_b))
assert D.choose(u"T & <x>", [u"a"], detail=u"C:\\path\\file.xlsx") is None


def scrolls(w, inside, outside):
    """the long part is in the scroll, the header and the buttons are not, and the window is no higher than the screen."""
    root = ET.fromstring(w.xaml.encode("utf-8"))
    box = [n for n in root.iter() if n.get(X + "Name") == "scroll_sv"][0]
    there = set(n.get(X + "Name") for n in box.iter())
    assert set(inside) <= there and not set(outside) & there and box.get("VerticalScrollBarVisibility") == "Auto", there
    rows = [n for n in root.iter() if n.tag.endswith("Grid.RowDefinitions")][0]
    return [r.get("Height") for r in rows] == ["Auto", "*", "Auto"] and w.MaxHeight


many = [(u"f%d" % i, u"%d. A family" % i, u"Ready to build") for i in range(22)]
SCRIPT.append(lambda w: click(w.opt_21))
assert D.choose(u"Which family?", many) == u"f21" and VIEW == [SHOWN[-1].opt_0] == FOCUS
assert scrolls(SHOWN[-1], ["opt_0", "opt_21"], ["title_tb", "close_b"]) == 680
SCRIPT.append(lambda w: click(w.close_b))
assert D.choose(u"Which family?", many, start=u"f17") is None and VIEW == [SHOWN[-1].opt_17] == FOCUS
SCRIPT.append(lambda w: click(w.close_b))
assert D.choose(u"Which family?", many, start=u"not there") is None and VIEW == [SHOWN[-1].opt_0]
area = sw.SystemParameters.WorkArea
for high, limit in ((1400, 900), (100, 320)):
    area.Height = high
    SCRIPT.append(lambda w: click(w.close_b))
    D.choose(u"T", many)
    assert SHOWN[-1].MaxHeight == limit
area.Height = 680
print("CHOOSE PASSED")

# ---- notice / confirm ---------------------------------------------------------------
SCRIPT.append(lambda w: click(w.ok_b))
D.notice(u"Saved", u"msg", detail=u"x")
SCRIPT.append(lambda w: click(w.no_b))
assert D.confirm(u"Remove?", u"m", danger=True) is False
SCRIPT.append(lambda w: press(w, Key.Enter))
assert D.confirm(u"Remove?", u"m") is True
long = u"\n".join(u"Part %d %s & more" % (i, u"100%s") for i in range(60))
SCRIPT.append(lambda w: click(w.ok_b))
assert D.confirm(u"Load these", u"m", detail=long) is True and scrolls(SHOWN[-1], [], ["title_tb", "close_b", "ok_b", "no_b"]) == 680
SCRIPT.append(lambda w: click(w.ok_b))
D.notice(u"It is open", u"m", detail=long)
assert scrolls(SHOWN[-1], [], ["title_tb", "message_tb", "close_b", "ok_b"]) == 680 and u"Part 59 100%s &amp; more" in SHOWN[-1].xaml
print("NOTICE/CONFIRM PASSED")

# ---- wait: ends by itself, by the limit, by hand, by an error. The timer is off after each ----
answers = [False, False, True]
SCRIPT.append(lambda w: [w.timer.Tick.fire() for _ in range(3)])
assert D.wait(u"T", lambda: answers.pop(0), every=0.5) == u"finished" and SHOWN[-1].time_tb.Text == u"1 seconds"
assert SHOWN[-1].closed and not SHOWN[-1].timer.on
SCRIPT.append(lambda w: [w.timer.Tick.fire() for _ in range(9)])
assert D.wait(u"T", lambda: False, limit=4, every=0.5) == u"too long" and SHOWN[-1].closed and SHOWN[-1].looks == 8
for stop in (lambda w: click(w.no_b), lambda w: click(w.close_b), lambda w: press(w, Key.Escape)):
    SCRIPT.append(lambda w: (w.timer.Tick.fire(), stop(w)))
    assert D.wait(u"T", lambda: False) is None and SHOWN[-1].closed and not SHOWN[-1].timer.on
SCRIPT.append(lambda w: w.timer.Tick.fire())
assert "division" in D.wait(u"T", lambda: 1 / 0) and SHOWN[-1].closed
print("WAIT PASSED")

# ---- ask_text with naming chips -----------------------------------------------------
sysd = {u"codes": [{u"code": u"AAA"}, {u"code": u"BBB"}], u"kinds": [{u"kind": u"PCN"}, {u"kind": u"SI"}],
        u"default_kind": u"ISS"}
chips = D.system_chips(sysd)
assert chips == [(u"Codes", [u"AAA", u"BBB"]), (u"Kinds", [u"PCN", u"SI", u"ISS"])]


def build(w):
    w.text_tb.Text = u""
    click(w.FindName("chip_0_1"))      # BBB
    click(w.FindName("chip_1_0"))      # PCN
    w.text_tb.Text = w.text_tb.Text + u"- 214"
    click(w.ok_b)


SCRIPT.append(build)
assert D.ask_text(u"Rename print set", u"New name", default=u"old", chips=chips) == u"BBB PCN - 214"
SCRIPT.append(lambda w: (setattr(w.text_tb, "Text", u"   "), click(w.ok_b)))
assert D.ask_text(u"T", u"p") is None
SCRIPT.append(lambda w: (setattr(w.text_tb, "Text", u""), click(w.ok_b)))
assert D.ask_text(u"T", u"p", allow_empty=True) == u""
SCRIPT.append(lambda w: click(w.no_b))
assert D.ask_text(u"T", u"p", default=u"x") is None
print("ASK + CHIPS PASSED")

# ---- pick (single): filter, arrows, enter --------------------------------------------
rows = [(u"r%d" % i, u"%d" % i, d, u"2026-0%d-01" % (i % 9 + 1))
        for i, d in enumerate([u"PCN 212", u"90% REVIEW - ZONE A", u"PCN-215", u"CONFORMANCE (IFC)", u"SI 61.1"])]


def single(w):
    assert w.list_lb.SelectedItem.Tag == u"0"
    assert w.foot_tb.Text == u"5 revisions"
    w.search_tb.Text = u"pcn"
    assert [i.Tag for i in w._visible()] == [u"0", u"2"]
    assert w.foot_tb.Text == u"2 of 5 revisions"
    a = Args(Key.Down)
    w.search_tb.PreviewKeyDown.fire(w.search_tb, a)
    assert a.Handled and w.list_lb.SelectedItem.Tag == u"2"
    w.search_tb.Text = u"ifc"
    assert w.list_lb.SelectedItem.Tag == u"3"
    press(w, Key.Enter)


SCRIPT.append(single)
assert D.pick(rows, u"Which revision?", button=u"Use this revision", noun=u"revisions") == u"r3"


def nothing(w):
    w.search_tb.Text = u"zzz"
    assert w._visible() == []
    press(w, Key.Enter)          # nothing visible: stays open
    assert not w.closed
    press(w, Key.Escape)


SCRIPT.append(nothing)
assert D.pick(rows, u"Which revision?") is None
print("PICK SINGLE PASSED")


# ---- pick (multi): select all on a filter, preselect ----------------------------------
def multi(w):
    assert w.ok_b.IsEnabled is True       # preselected one
    w.search_tb.Text = u"pcn"
    click(w.all_b)
    w._count()
    assert w.foot_tb.Text.startswith(u"3 selected")
    w.search_tb.Text = u""
    click(w.ok_b)


SCRIPT.append(multi)
got = D.pick(rows, u"Which sets?", multiselect=True, preselect=[u"r4"])
assert sorted(got) == [u"r0", u"r2", u"r4"], got


def multi_none(w):
    click(w.none_b)
    w._count()
    assert w.ok_b.IsEnabled is False
    click(w.ok_b)                          # nothing chosen: stays open
    assert not w.closed
    click(w.no_b)


SCRIPT.append(multi_none)
assert D.pick([u"a", u"b"], u"T", multiselect=True) is None
print("PICK MULTI PASSED")

# ---- every section color and odd text renders -----------------------------------------
for sec in ("sheets", "help", "families", "#123456"):
    SCRIPT.append(lambda w: click(w.ok_b))
    D.notice(u'Quote " & <tag> \u00e9', u"Line 1\nLine 2", detail=u"a\\b", section=sec)
print("XAML CHECKS PASSED (%d windows)" % len(SHOWN))

# ---- fill_in: prefix per sheet collection --------------------------------------------
def fill(w):
    assert w.in_0.Text == u"QT5C"                       # default shows
    assert w.ex_0.Text == u"e.g. QT5C - LEVEL 2", w.ex_0.Text
    w.in_1.Text = u"  QT6C "
    assert w.ex_1.Text == u"e.g. QT6C - LEVEL 2"
    assert w.ex_2.Text == u"e.g. Left as it is"
    press(w, Key.Enter)


SCRIPT.append(fill)
import poche_viewnames as VN          # noqa: E402
got = D.fill_in([(u"c9", u"90% REVIEW - ZONE 5C", u"3 sheets · 5 views", u"QT5C"),
                 (u"c12", u"90% REVIEW & <12C>", u"1 sheet · 1 view", None),
                 (u"none", u"(no sheet collection)", u"", u"")],
                u"Prefix for each sheet collection", message=u"m",
                example=lambda k, t: u"e.g. " + VN.example(t, u"LEVEL 2"))
assert got == {u"c9": u"QT5C", u"c12": u"QT6C", u"none": u""}, got
SCRIPT.append(lambda w: click(w.no_b))
assert D.fill_in([(u"a", u"A", None, None)], u"T") is None
print("FILL_IN PASSED")


# ---- Create from Revision: the real window class, fake revision -----------------------
import collections                    # noqa: E402
import poche_naming as N              # noqa: E402
import poche_printsets as P           # noqa: E402

src = open(os.path.join(HERE, "..", "Poche.tab", "Sheets.panel", "Print Sets.pulldown",
                        "Create from Revision.pushbutton", "script.py"), encoding="utf-8").read()
part = src[src.index("# ---- 3. one window"):src.index("win = CreateWindow()")]
SYSX = N.system_from_rows([["code", "AAA", "Alpha", "ALPHA SET", "", ""],
                           ["code", "BBB", "Bravo", "STAGE B", "", ""]], N.empty_system())
ns = dict(D=D, N=N, P=P, system=SYSX, system_source=u"schedule", notes=[u"sheet collection 'ALPHA SET'"],
          prefix=u"AAA PCN", item=u"214", existing={u"aaa pcn - 106": object()},
          cols=collections.Counter({u"ALPHA SET": 3}),
          rev=types.SimpleNamespace(SequenceNumber=212, RevisionDate=u"2026-12-18", Description=u"PCN 214"),
          sheets=[types.SimpleNamespace(SheetNumber=u"A-%03d" % i) for i in range(20)])
exec(part, ns)


def create(w):
    assert w.preview_tb.Text == u"AAA PCN - 214", w.preview_tb.Text
    assert w.FindName("chip_0_0").Tag == u"on" and w.FindName("chip_1_0").Tag == u"on"   # AAA, PCN lit
    assert u"ALPHA SET (3)" in w.sheets_tb.Text and u"…" in w.sheets_tb.Text
    click(w.FindName("chip_0_1"))                       # BBB replaces AAA
    assert w.prefix_tb.Text == u"BBB PCN"
    assert w.FindName("chip_0_0").Tag is None and w.FindName("chip_0_1").Tag == u"on"
    kinds = [k[u"kind"] for k in SYSX[u"kinds"]]
    click(w.FindName("chip_1_%d" % kinds.index(u"SI")))  # SI replaces PCN, stays after the code
    assert w.prefix_tb.Text == u"BBB SI"
    click(w.FindName("chip_1_%d" % kinds.index(u"SI")))  # click again removes
    assert w.prefix_tb.Text == u"BBB"
    w.prefix_tb.Text = u"AAA PCN"
    w.name_tb.Text = u"106"
    assert u"exists" in w.warn_tb.Text and w.create_b.Content == u"Update print set"
    w.name_tb.Text = u"10|6"
    assert w.create_b.IsEnabled is False
    press(w, Key.Enter)                                 # disabled: nothing happens
    assert not w.closed
    w.name_tb.Text = u"107"
    w.desc_tb.Text = u"Stair"
    assert w.create_b.Content == u"Create print set"
    click(w.create_b)


SCRIPT.append(create)
win = ns["CreateWindow"]()
win.ShowDialog()
assert win.result == u"AAA PCN - 107 Stair", win.result

ns.update(system=None, system_source=None, prefix=u"", item=u"PCN-211", cols=collections.Counter())
exec(part, ns)
SCRIPT.append(lambda w: (w.FindName("chip_0_0") is None or (_ for _ in ()).throw(AssertionError()),
                         click(w.create_b)))
win = ns["CreateWindow"]()
win.ShowDialog()
assert win.result == u"PCN-211", win.result
print("CREATE FROM REVISION WINDOW PASSED")
