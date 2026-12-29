# -*- coding: utf-8 -*-
"""The Family Library without Revit: reading a made-up .rfa, what is said about every family, the window with stand-in
controls, and the button on a fake project.
Run: python tests/test_family_library.py     The part without a window runs again in IronPython when .NET is there."""
from __future__ import print_function
import io
import os
import shutil
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_family_file as F         # noqa: E402
import poche_family_library as L      # noqa: E402

FREE, END, TABLE = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD
PNG = F.PNG + b"made up picture" * 400 + F.PNG_END


def atom(line=None, title=u"Fin"):
    own = u'<Poche_Version displayName="Poche Version" type="user" typeOfParameter="Text">%s</Poche_Version>' % line if line else u""
    return (u'<?xml version="1.0"?><entry xmlns="http://www.w3.org/2005/Atom" xmlns:A="urn:schemas-autodesk-com:partatom"><title>%s</title>'
            u'<category><term>23.25</term><scheme>std:oc1</scheme></category><category><term>Generic Models</term><scheme>adsk:revit:grouping</scheme></category>'
            u'<A:family type="user"><A:part type="user"><title>Flat \u00e9</title><Fin_Width displayName="Fin Width" type="custom" units="mm">150</Fin_Width>%s'
            u'<Empty type="custom"></Empty></A:part></A:family></entry>\r\n' % (title, own)).encode("utf-8")


def fill(data, size, how=b"\0"):
    return data + how * (size - len(data))              # IronPython's bytes have an odd ljust


def compound(streams):
    """a small compound file. A stream under 4096 bytes goes in the shared short one, as Revit's own files do."""
    sectors, fat, small, small_fat, entries = [], [], b"", [], []

    def put(data):
        if not data:
            return END
        first, n = len(sectors), (len(data) + 511) // 512
        for i in range(n):
            sectors.append(fill(data[i * 512:(i + 1) * 512], 512))
            fat.append(first + i + 1 if i < n - 1 else END)
        return first

    for name, data in streams:
        if len(data) >= 4096:
            entries.append((name, 2, put(data), len(data)))
        else:
            first, n = len(small_fat), (len(data) + 63) // 64
            small_fat += [first + i + 1 for i in range(n - 1)] + [END]
            small += fill(data, n * 64)
            entries.append((name, 2, first, len(data)))
    entries.insert(0, (u"Root Entry", 5, put(small), len(small)))
    listing = b""
    for name, kind, start, size in entries:
        e = (name + u"\0").encode("utf-16-le")
        listing += fill(e, 64) + struct.pack("<HBB", len(e), kind, 1) + b"\xff" * 12 + b"\0" * 36 + struct.pack("<III", start, size, 0)
    where = put(listing)
    short = put(fill(b"".join(struct.pack("<I", x) for x in small_fat), 512, b"\xff")) if small_fat else END
    fat.append(TABLE)
    table = len(sectors)
    sectors.append(fill(b"".join(struct.pack("<I", x) for x in fat), 512, b"\xff"))
    assert len(fat) <= 128
    head = F.MAGIC + b"\0" * 16 + struct.pack("<HHHHH", 62, 3, 0xFFFE, 9, 6) + b"\0" * 10 + struct.pack(
        "<IIIIIIII", 1, where, 0, 4096, short, 1 if small_fat else 0, END, 0) + struct.pack("<109I", *([table] + [FREE] * 108))
    assert len(head) == 512
    return head + b"".join(sectors)


work = tempfile.mkdtemp()


def put(path, line=None, when=None, streams=None):
    path = os.path.join(work, path)
    if not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path))
    with io.open(path, "wb") as f:
        f.write(compound(streams or [(F.PICTURE, b"\1\2\3" + PNG + b"\0\0"), (F.ATOM, atom(line))]))
    if when:
        os.utime(path, (L.clock(when), L.clock(when)))
    return path


# ---- one file -------------------------------------------------------------------------------
r = F.read(put(u"one/GEN_Fin.rfa", u"glass-fin v11 aaaaaaaa"))
assert r["picture"] == PNG and r["title"] == u"Fin" and r["category"] == u"Generic Models"
assert r["types"][0]["name"] == u"Flat \u00e9" and r["types"][0]["values"][u"Fin Width"] == u"150" and u"Empty" not in r["types"][0]["values"]
assert F.value(r, u"Poche Version") == u"glass-fin v11 aaaaaaaa" and F.value(r, u"Nothing") is None
assert F.read(put(u"one/none.rfa", streams=[(u"Other", b"x" * 100)])) is None
no_picture = F.read(put(u"one/bare.rfa", streams=[(F.ATOM, b"<entry broken")]))
assert no_picture["picture"] is None and no_picture["types"] == []
for bad in (b"", b"not a family", F.MAGIC + b"\0" * 504, compound([(F.ATOM, atom())])[:900], F.MAGIC + b"\x09" * 3000):
    with io.open(os.path.join(work, u"bad.rfa"), "wb") as f:
        f.write(bad)
    assert F.read(os.path.join(work, u"bad.rfa")) is None or not F.read(os.path.join(work, u"bad.rfa"))["types"]
assert F.read(os.path.join(work, u"gone.rfa")) is None
print("ONE FILE PASSED")

# ---- finding them -------------------------------------------------------------------------------
shutil.rmtree(work)
BUILT, MINE = os.path.join(work, u"built"), os.path.join(work, u"mine")
A, B = u"a" * 8, u"b" * 8
put(u"built/timber-door-base v8/DET_Leaf.rfa", u"timber-door-base v8 " + A, "2026-12-28 23:09")
put(u"built/timber-door-base v6/DET_Leaf.rfa", None, "2026-12-28 22:53")
put(u"mine/GEN_Fin.rfa", u"glass-fin v11 " + A, "2026-12-27 00:10")
put(u"mine/deep/GEN_Fin.rfa", u"glass-fin v10 " + B, "2026-12-28 10:00")       # newer file, older version
put(u"mine/GEN_Fin.0001.rfa", None, "2026-12-29 10:00")
put(u"mine/GEN_Clamp.rfa", None, "2026-12-27 10:00")                            # no line: saved after its test
put(u"mine/DET_Base.rfa", None, "2026-12-20 10:00")                             # no line: saved before its test
put(u"mine/GEN_Old.rfa", None, "2026-12-01 10:00")
put(u"mine/GEN_Kept.rfa", u"shelf-unit v2 " + A, "2026-12-01 10:00")
flat = L.find([(MINE, False)])
assert len(flat) == 5 and not [p for p in flat if u"0001" in p]
paths = L.find([(BUILT, True), (MINE, True), (MINE, True), (os.path.join(work, u"gone"), True)])
assert len(paths) == 8, paths
files = L.look(paths)
assert [f["line"][1] for f in files[u"GEN_Fin"]] == [10, 11] and files[u"GEN_Old"][0]["picture"] == PNG
cloud = L.look(paths, lambda p: u"GEN_Old" not in p)
assert cloud[u"GEN_Old"][0]["picture"] is None and cloud[u"GEN_Fin"][0]["picture"] == PNG


def said(recipe, version, result=u"PASS", when="2026-12-26 23:44", whole=None, sizes=(9, 9), **more):
    return dict({"recipe": recipe, "version": version, "result": result, "when": when, "whole": whole, "sizes": list(sizes)}, **more)


RECORD = {u"GEN_Fin": said(u"glass-fin", 11, whole=u"sha256:" + A * 8, sizes=(112, 112)), u"GEN_Clamp": said(u"glass-fin-clamps", 4),
          u"DET_Base": said(u"timber-door-base", 8, when="2026-12-28 23:15"), u"DET_Leaf": said(u"timber-door-base", 8, when="2026-12-28 23:09", whole=A),
          u"DET_Bolt": said(u"bolt-button-head", 1, u"INCOMPLETE", left=False), u"DET_Tie": said(u"glass-fin", 11, u"INCOMPLETE", left=True),
          u"Opening trial": said(u"trial", 1, u"INCOMPLETE"), u"DET_Jamb": said(u"timber-door-jamb", 3, u"FAIL", sizes=(3, 9))}
PROJECT = {u"GEN_Fin": {"line": u"glass-fin v10 " + B, "placed": 24}, u"GEN_Clamp": {"line": None, "placed": 1}, u"GEN_Old": {"line": None, "placed": 2},
           u"DET_Leaf": {"line": u"timber-door-header v7 " + A, "placed": 3}}
rows = L.rows(RECORD, files, PROJECT, [BUILT])
by = dict((r.name, r) for r in rows)
assert dict((n, r.state) for n, r in by.items()) == {
    u"GEN_Fin": u"Older in this %s", u"GEN_Clamp": u"Passed, file found", u"DET_Base": u"Passed, older file saved", u"DET_Leaf": u"Passed and saved",
    u"DET_Bolt": u"Passed, file not found", u"DET_Tie": u"One step left", u"DET_Jamb": u"Didn't pass", u"GEN_Old": u"Not made with Poch\u00e9",
    u"GEN_Kept": u"No test report here"}
assert dict((n, r.here) for n, r in by.items() if r.here) == {u"GEN_Fin": u"older", u"GEN_Clamp": u"unknown", u"GEN_Old": u"unknown", u"DET_Leaf": u"same"}
assert by[u"GEN_Fin"].file["path"].endswith(os.path.join(u"mine", u"GEN_Fin.rfa")) and by[u"GEN_Fin"].version == 11 and by[u"GEN_Kept"].version == 2
assert [r.name for r in rows if r.small] == [u"DET_Leaf"]
assert [r.group for r in rows] == [u"Bolt Button Head"] + [u"Glass Fin"] * 3 + [u"Shelf Unit"] + [u"Timber Door"] * 3 + [L.OTHER]
assert rows[7].name == u"DET_Leaf"                          # small parts come last in their group
for here, line in ((u"other", u"glass-fin v11 " + B), (u"newer", u"glass-fin v12 " + B), (u"other", u"fin-two v1 " + B), (u"same", u"x v1 " + A), (u"unknown", u"v11")):
    assert L.Row(u"GEN_Fin", RECORD[u"GEN_Fin"], files[u"GEN_Fin"], {"line": line, "placed": 0}, False).here == here, line
assert L.Row(u"C", RECORD[u"GEN_Clamp"], [], {"line": u"glass-fin-clamps v3 " + B, "placed": 0}, False).here == u"older"
assert L.Row(u"C", RECORD[u"GEN_Clamp"], [], {"line": u"glass-fin-clamps v4 " + B, "placed": 0}, False).here == u"same"
names = lambda some: [r.name for r in some]
assert names(L.shown(rows, L.OLDER)) == [u"GEN_Fin"] and len(L.shown(rows, L.HERE)) == 4
assert names(L.shown(rows, L.UNSAVED)) == [u"DET_Bolt", u"DET_Base"] and names(L.shown(rows, L.ALL, u"timber leaf")) == [u"DET_Leaf"]
own = dict(RECORD[u"GEN_Clamp"], saved=True, file=files[u"GEN_Clamp"][0]["path"], when="2026-12-28 10:00")
assert L.Row(u"GEN_Clamp", own, files[u"GEN_Clamp"], None, False).state == u"Passed and saved"       # the record is sure, so the time doesn't count
assert u"can't say its version" in L.facts(by[u"GEN_Clamp"], None)[2][2]
print("WHAT IS THERE PASSED")

facts = L.facts(by[u"GEN_Fin"], u"project")
assert [f[2] for f in facts] == [u"Version 11", u"Passed, 112 sizes, 26 Dec 2026", u"Saved 27 Dec 2026", u"Version 10, placed 24 times"], facts
assert L.facts(by[u"DET_Jamb"], u"project")[1][2] == u"Didn't pass, 3 of 9 sizes, 26 Dec 2026" and len(L.facts(by[u"GEN_Old"], None)) == 3
assert u"with a step by hand" in L.facts(by[u"DET_Bolt"], None)[1][2]
assert u"older" not in L.top(rows, None) and L.top(rows, u"project").endswith(u"another version of 1.") and L.top([], None)
assert L.steps(by[u"GEN_Fin"], u"project")[0] == u"To update this project" and L.steps(by[u"DET_Bolt"], None)[0] == u"To save it"
assert L.steps(by[u"DET_Leaf"], u"project") is None and L.steps(by[u"GEN_Clamp"], u"project") and L.steps(by[u"GEN_Old"], u"project") is None
kept = os.path.join(work, u"new", u"library folders.txt")
assert L.folders(kept) == []
for folder in (u"C:\\Famili\u00e9s", u"D:\\Other", u"D:\\Other"):
    L.add_folder(kept, folder)
assert L.folders(kept) == [u"C:\\Famili\u00e9s", u"D:\\Other"]
print("WORDS PASSED")
if sys.version_info[0] == 2:
    shutil.rmtree(work)
    sys.stdout.flush()
    os._exit(0)                                             # what follows needs Python 3

# ---- the window, with stand-in controls ------------------------------------------------------------
import types                          # noqa: E402
import test_dialogs as T              # noqa: E402   (runs its own tests first)
import poche_family_library_window as W   # noqa: E402
W.brush = lambda colour: colour
W.image = lambda png: png
copied = []
sys.modules["System.Windows"].Clipboard = types.SimpleNamespace(SetText=copied.append)
seen = lambda w, n: getattr(w, n).Visibility == T.Vis.Visible
at = dict((r.name, i) for i, r in enumerate(rows))


def look_round(w):
    tiles = lambda: [rows[i].name for i in range(len(rows)) if seen(w, "tile_%d" % i)
                     and seen(w, "group_%d" % [g for g, (_, some) in enumerate(w.groups) if i in some][0])]
    assert rows[w.open].name == u"GEN_Fin" and w.name_tb.Text == u"GEN_Fin" and seen(w, "do_g") and w.big_im.Source == PNG
    assert w.fact_t_3.Text == u"Version 10, placed 24 times" and w.fact_d_3.Foreground == W.DOTS[L.LOOK] and not seen(w, "fact_d_0")
    assert u"Also in 1 other folder." in w.path_tb.Text and seen(w, "empty_0") and not seen(w, "empty_%d" % at[u"GEN_Fin"])
    assert u"DET_Leaf" not in tiles() and len(tiles()) == 8 and w.all_b.Content == u"All 9" and w.all_b.Tag == u"on"
    more = w.more_3
    assert more.Content == u"Show 1 small part" and not seen(w, "more_0")
    T.click(more)
    assert u"DET_Leaf" in tiles() and more.Content == u"Hide the small parts"
    T.click(more)
    w.search_tb.Text = u"leaf"
    assert tiles() == [u"DET_Leaf"] and not seen(w, "hint_tb")
    w.search_tb.Text = u"zzz"
    assert tiles() == [] and w.none_tb.Text
    w.search_tb.Text = u""
    T.click(w.older_b)
    assert tiles() == [u"GEN_Fin"] and w.older_b.Tag == u"on" and w.all_b.Tag == u""
    T.click(w.here_b)
    assert len(tiles()) == 4
    T.click(getattr(w, "tile_%d" % at[u"DET_Tie"]))
    assert not w.open_b.IsEnabled and w.path_tb.Text == u"" and not seen(w, "do_g")
    T.click(w.open_b)
    T.press(w, T.Key.Enter)
    assert not w.closed
    T.click(getattr(w, "tile_%d" % at[u"GEN_Old"]))
    T.click(w.copy_b)
    assert copied == [u"GEN_Old"] and w.open_b.IsEnabled
    T.click(w.open_b)


T.SCRIPT.append(look_round)
assert W.show(rows, u"project") == (W.OPEN, by[u"GEN_Old"].file["path"]) and T.SHOWN[-1].closed
plain = L.rows(RECORD, files, None, [BUILT])
T.SCRIPT.append(lambda w: (None if not seen(w, "here_b") and not seen(w, "older_b") and not seen(w, "fact_3") else 1 / 0, T.press(w, T.Key.Escape)))
assert W.show(plain, None) == (None, None)
T.SCRIPT.append(lambda w: (None if seen(w, "pick_tb") and w.none_tb.Text and not w.open_b.IsEnabled else 1 / 0, T.click(w.folder_b)))
assert W.show([], u"project") == (W.FOLDER, None)
assert u'Text="{}{odd} &amp; name"' in W.tile(0, L.Row(u"{odd} & name", None, [], None, False), None)
print("WINDOW PASSED")

# ---- the button, on a fake project --------------------------------------------------------------------
home = os.path.join(work, u"exchange")
BUTTON = os.path.join(HERE, "..", "Poche.tab", "Families.panel", "Family Builder.pulldown", "Family Library.pushbutton", "script.py")
put(u"exchange/families/built/timber-door-base v8/DET_Leaf.rfa", u"timber-door-base v8 " + A)
put(u"docs/GEN_Fin.rfa", u"glass-fin v11 " + A)
put(u"docs/inside/GEN_Hidden.rfa")
put(u"more/GEN_Added.rfa")
os.environ["POCHE_EXCHANGE"] = home
S = types.SimpleNamespace


class Family(object):
    def __init__(self, name, line, placed):
        self.Name, self.line, self.placed = name, line, placed

    def GetFamilySymbolIds(self):
        return [self]

    def LookupParameter(self, name):
        return S(StorageType="String", AsString=lambda: self.line) if self.line and name == L.LINE else None


def filtered(doc):
    return S(OfClass=lambda c: doc.families, WherePasses=lambda f: S(GetElementCount=lambda: f.placed))


def model(family=False):
    return S(IsFamilyDocument=family, GetElement=lambda i: i, families=[Family(u"GEN_Fin", u"glass-fin v10 " + B, 5), Family(u"Desk", None, 900)])


started, picked = [], [os.path.join(work, u"more")]
sys.modules["pyrevit"].DB = S(FilteredElementCollector=filtered, FamilyInstanceFilter=lambda doc, i: i, Family=Family, StorageType=S(String="String"))
sys.modules["pyrevit"].script = S(exit=lambda: 1 / 0)
sys.modules["pyrevit"].forms.pick_folder = lambda title=None: picked.pop(0)
system = sys.modules["System"]
system.Environment = S(GetFolderPath=lambda x: os.path.join(work, u"docs"), SpecialFolder=S(MyDocuments=5))
sys.modules["System.IO"] = S(File=S(GetAttributes=lambda p: 0x20))
sys.modules["clr"] = S(AddReference=lambda name: None)
sys.modules["System.Diagnostics"] = S(Process=S(Start=lambda *a: started.append(a)))
import json                           # noqa: E402
import poche_family_record as record  # noqa: E402


def report(name, recipe, version, line, where=u"revit", result=u"PASS", own=None):
    r = {"format": u"dlg-report/1", "family_file": own, "job": name, "where": where, "result": result, "when": u"2026-12-26 23:44", "versions": {"engine": u"20"}, "refused": [],
         "cases": [{"name": u"A", "faults": []}, {"name": u"B", "faults": [], "skipped": u"why"}],
         "recipe": {"id": recipe, "version": version, "family": name, "part": u"sha256:p", "whole": u"sha256:" + line * 8}}
    path = os.path.join(home, "families", "reports", u"%s v%d %s.json" % (name, version, where))
    if not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path))
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps(r))


report(u"GEN_Fin", u"glass-fin", 11, A)
report(u"GEN_Fin", u"glass-fin", 12, B, u"simulator")       # only Revit counts
other = put(u"elsewhere/GEN_Else.rfa")                      # built in a file no folder here knows, and saved after its report
report(u"GEN_Else", u"shelf-unit", 1, B, own=other)
os.utime(other, (time.time() + 60, time.time() + 60))
looked, real = [], record.files_in
record.files_in = lambda places: looked.append(places) or real(places)


def run(doc):
    sys.modules["pyrevit"].revit = S(doc=doc)
    with io.open(BUTTON, encoding="utf-8") as f:
        exec(compile(f.read(), BUTTON, "exec"), {"__file__": BUTTON, "__name__": "__main__"})


def first(w):
    assert [r.name for r in w.rows] == [u"GEN_Fin", u"GEN_Else", u"DET_Leaf"], [r.name for r in w.rows]
    assert w.rows[1].state == u"Passed and saved" and w.rows[1].file["path"].endswith(os.path.join(u"elsewhere", u"GEN_Else.rfa"))
    assert w.rows[0].version == 11 and w.rows[0].state == u"Older in this %s" and w.fact_t_1.Text == u"Passed, 1 size, 26 Dec 2026"
    assert w.rows[0].here == u"older" and w.rows[0].there["placed"] == 5
    T.click(w.folder_b)


def second(w):
    assert [r.name for r in w.rows][-1] == u"GEN_Added"
    T.click(w.open_b)


T.SCRIPT += [first, second]
run(model())
assert started == [(u"explorer.exe", u'/select,"%s"' % os.path.join(work, u"docs", u"GEN_Fin.rfa"))]
assert looked[0] == [os.path.join(home, "families", n) for n in ("built", "main")]       # never the whole of Documents
T.SCRIPT.append(lambda w: (None if w.kind == u"family" else 1 / 0, T.click(w.close_b)))
run(model(True))
T.SCRIPT.append(lambda w: (None if w.kind is None else 1 / 0, T.click(w.close_b)))
run(None)
picked.append(None)
T.SCRIPT += [lambda w: T.click(w.folder_b), lambda w: T.click(w.close_b)]
run(model())
assert len(started) == 1
sys.modules["System.Diagnostics"], os.startfile = S(), started.append                # no Process: the plain way
T.SCRIPT.append(lambda w: T.click(w.open_b))
run(model())
assert started[-1] == os.path.join(work, u"docs")
shutil.rmtree(work)
print("BUTTON PASSED")

# ---- the first part again, in the Python Poché has inside Revit -------------------------------------------
sys.path.insert(0, os.path.join(HERE, "simulator"))
import subprocess                     # noqa: E402
import in_ironpython                  # noqa: E402
console = in_ironpython.console()
if console is None:
    print("NOT TRIED IN IRONPYTHON: .NET is not installed here")
else:
    done = subprocess.run(["dotnet", console, os.path.abspath(__file__)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    assert done.returncode == 0 and "WORDS PASSED" in done.stdout, done.stdout[-3000:]
    print("THE SAME IN IRONPYTHON PASSED")
