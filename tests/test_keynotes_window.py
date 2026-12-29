# -*- coding: utf-8 -*-
"""The Keynotes window without Revit: what the desk does, the real window's XAML with stand-in controls, and saving
to made-up files, with and without an Excel.
Run: python tests/test_keynotes_window.py     The part without a window runs again in IronPython when .NET is there."""
from __future__ import print_function
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_keynotes as K            # noqa: E402
import poche_keynotes_desk as N       # noqa: E402
import poche_keynotes_excel as E      # noqa: E402
import poche_keynotes_project as P    # noqa: E402
import poche_xlsx as X                # noqa: E402

LIST = [(u"1", u"SPECIFICATIONS", u""), (u"Div 05", u"METALS", u"1"), (u"05048", u"STEEL ANGLE", u"Div 05"),
        (u"05049", u"", u"Div 05"), (u"Div 07", u"THERMAL", u"1"), (u"07001", u"VAPOUR MEMBRANE", u"Div 07"),
        (u"07002", u"CONTINUOUS SEALANT.", u"Div 07"), (u"2", u"SHEET NOTES", u""), (u"200", u"PLAN NOTES", u"2"),
        (u"201", u"EMERENCY SHOWER", u"200"), (u"202", u"LINE OF FLOOR ABOVE", u"200")]
USES = {u"07001": [[(u"Detail", u"A5.01")], [(u"Elevation", u"A3.01")]], u"201": [[(u"Plan", u"A1.10"), (u"Plan", u"A1.2")]],
        u"202": [[(u"Plan", u"")]]}
PAGE = [{u"text": u"SILICONE SEALANT AT STONE JOINT", u"group": u"07"}, {u"text": u"VAPOUR MEMBRANE", u"group": u"07"},
        {u"text": u"ALIGN WITH WALL BELOW", u"group": u"200"}]
BANK = [u"STEEL ANGLE, GALVANIZED", u"STEEL ANGLE"]


def rows(source=LIST):
    return [K.Row(a, b, c, i) for i, (a, b, c) in enumerate(source)]


def desk(speller=None):
    return N.Desk(rows(), USES, BANK, PAGE, speller)


def at(d, code):
    return [r for r in d.rows if r.code == code][0]


def codes(d):
    return [r.code for _, some in d.shown()[0] for r in some]


# ---- the desk ------------------------------------------------------------------------------
d = desk()
assert codes(d) == [u"05048", u"07001", u"07002", u"201", u"202"]
assert [(x.Kind, x.Text, x.State) for x in d.side()] == [
    (u"sec", u"All notes", u"5"), (u"sec", u"Specs", u"3"), (u"grp", u"Div 05   METALS", u"1"),
    (u"grp", u"Div 07   THERMAL", u"2"), (u"sec", u"Drawings", u"2"), (u"grp", u"200   PLAN NOTES", u"2")]
assert d.views() == [N.ANY, u"Detail", u"Elevation", u"Plan"] and d.sheets() == [N.ANY, u"A1.2", u"A1.10", u"A3.01", u"A5.01"]
assert [(x.Code, x.State, x.Mark) for x in d.lines() if x.Kind == u"note"] == [
    (u"05048", u"not used", u""), (u"07001", u"2 tags", u"ok"), (u"07002", u"check", u"check"), (u"201", u"check", u"check"),
    (u"202", u"1 tag", u"ok")]
for name, value, want in (("group", u"1", [u"05048", u"07001", u"07002"]), ("view", u"Elevation", [u"07001"]),
                          ("sheet", u"A1.2", [u"201"]), ("show", N.UNUSED, [u"05048", u"07002"]),
                          ("show", N.FIX, [u"07002", u"201"]), ("show", N.CHANGED, []), ("search", u"caulking", [u"07002"]),
                          ("search", u"plan line", [u"202"])):
    d.clear()
    setattr(d, name, value)
    assert codes(d) == want and d.filtered(), (name, value, codes(d))
d.view, d.group, d.search = u"Detail", u"Div 07", u"membrane"
assert codes(d) == [u"07001"]
d.view, d.sheet = u"Detail", u"A3.01"                       # one tag must fit both, not one each
assert codes(d) == []
assert d.where(at(d, u"201")) == u"1 tag, on A1.2 (plan), A1.10 (plan)." and u"none on a sheet" in d.where(at(d, u"202"))
print("FILTERS PASSED")

d = desk()
d.pick(at(d, u"07001"))
for text in (u"V", u"VAPOUR", u"VAPOUR MEMBRANE, SELF ADHERED "):
    d.write(text)
assert [(c.kind, c.now[0]) for c in d.changes()] == [(K.CHANGED, u"VAPOUR MEMBRANE, SELF ADHERED")]
d.undo()                                                    # the whole stretch of typing
assert not d.changes() and not d.can_undo() and at(d, u"07001").text == u"VAPOUR MEMBRANE"
d.pick(at(d, u"07002"))
d.fix(d.faults[d.open][0])
assert d.open.text == u"CONTINUOUS SEALANT" and d.open not in d.faults
d.move(u"Div 05")
assert d.open.code == u"07002" and d.open.under == u"Div 05"
new = d.new()                                               # the free code first, then a row of its own
assert new.code == u"05049" and new in d.notes()
d.write(u"STEEL ANGLE, 50mm")
assert [x[0] for x in d.nearest()][:1] == [u"Only the size differs, in this project as 05048"], d.nearest()
d.move(u"200")
assert d.open.code == u"203" and d.open.text == u"STEEL ANGLE, 50mm" and at(d, u"05049").text == u""
assert d.rows.index(d.open) == d.rows.index(at(d, u"202")) + 1
d.new(u"Div 05")
assert d.open.code == u"05049"
d.write(u"X ")
d.remove()
assert d.open is None and at(d, u"05049").text == u""
count = len(d.rows)
d.new(u"200")
assert d.open.code == u"204" and len(d.rows) == count + 1
d.pick(at(d, u"201"))
assert len(d.rows) == count                                 # it stayed empty, so it went
d.remove()
assert d.open.gone and d.changes()[-1].kind in (K.REMOVED, K.ADDED) and u"201" in codes(d)
d.remove()
assert not d.open.gone
assert [n[u"text"] for n in d.page] == [PAGE[0][u"text"], PAGE[2][u"text"]]     # one is in the project already
d.add_page(0)
assert (d.open.code, d.open.under) == (u"07003", u"Div 07") and len(d.page) == 1
d.undo()
assert len(d.page) == 2 and not [r for r in d.rows if r.code == u"07003"]
d.add_page(1)
assert d.open.under == u"200"
twice = N.Desk(rows(LIST + [(u"201", u"ANOTHER", u"200")]))
twice.pick(at(twice, u"201"))
twice.write(u"CHANGED")
assert len(twice.stopped()) == 1 and u"used twice" in twice.stopped()[0]
assert N.Desk([]).new() is None
other = N.Desk(rows(LIST + [(u"IG1", u"GLASS", u"200")]), {u"ig1": [[(u"Plan", u"A1")]]})
other.write_missing(u"ig1")
other.write(u"CLEAR GLASS")
assert other.stopped() == [u"ig1 (the list also has IG1, so use one way of writing it)"]
print("WRITING PASSED")

# ---- section, title, code ----
GLASS = LIST + [(u"3", u"FINISHES", u""), (u"IGL", u"GLASS", u"3"), (u"IGL1", u"", u"IGL"), (u"IGL2", u"", u"IGL"), (u"IFL", u"FLOORS", u"3"),
                (u"GL3", u"OLD GLASS", u"IFL"), (u"W-07", u"WALL", u"IFL")]
d = N.Desk(rows(GLASS), {}, [], [{u"text": u"MIRROR", u"group": u"IGL", u"prefix": u"gl"}])
assert [N.section_name(s) for s in d.sections()] == [u"Specs", u"Drawings", u"Materials"]
assert [g.code for g in d.groups_in(d.sections()[2])] == [u"IGL", u"IFL"] and d.groups_in(None) == []
d.new(u"IGL")
d.write(u"GLASS, CLEAR")
assert d.open.code == u"IGL1" and d.section_of(d.open).code == u"3"
for typed, code, words, offer in (
        (u"AHU", u"AHU", u"AHU is free.", u"AHU1"), (u"G", u"G", u"free", u"G1"), (u"GL", u"GL", u"GL is free.", u"GL4"),
        (u"GL3", u"GL", u"GL3 is taken by OLD GLASS. This note still has GL.", u"GL4"), (u"gl9", u"gl9", u"free", None),
        (u"IGL2", u"IGL2", u"free", None), (u"igl", u"IGL2", u"IGL is taken by GLASS", u"IGL1"), (u"201", u"IGL2", u"taken by EMERENCY", u"IGL1"),
        (u"w-", u"w-", u"free", u"W-08"), (u"", u"IGL1", u"next free", None), (u"GL4", u"GL4", u"free", None)):
    said, more = d.recode(typed)
    assert (d.open.code, more) == (code, offer) and words in said, (typed, d.open.code, said, more)
    assert d.open.text == u"GLASS, CLEAR" and d.open.under == u"IGL"
assert [(c.kind, c.code) for c in d.changes()] == [(K.ADDED, u"GL4")] and not d.stopped()
assert [r.code for r in d.rows if r.under == u"IGL"] == [u"IGL1", u"IGL2", u"GL4"]
d.pick(None)
assert d.new(u"IGL").code == u"GL5"                         # the team's own prefix goes on
d.add_page(0)
assert (d.open.code, d.open.text) == (u"gl", u"MIRROR")     # as typed on the page, and the empty one before it is gone
d.undo()
assert len(d.page) == 1
d.new(u"IGL")
d.write(u"AIR UNIT")
d.recode(u"GL")
d.pick(None)
d.add_page(0)
assert d.open.code == u"GL5"                                # GL is taken by now
d.pick(None)
assert d.new(u"IGL").code == u"GL6"
back = K.read_text(K.new_text(d.rows).data()).rows()        # a code without a number, in the file and back
assert [(r.code, r.text, r.under) for r in back if r.code == u"GL"] == [(u"GL", u"AIR UNIT", u"IGL")]
assert u"GL" not in [g.code for g in N.Desk(rows([(r.code, r.text, r.under) for r in back])).groups()]
flat = N.Desk(rows([(u"W", u"Walls", u""), (u"W-01", u"Tile", u"W"), (u"D", u"Doors", u""), (u"D-01", u"Door", u"D")]))
assert flat.sections() == [] and [g.code for g in flat.groups_in(None)] == [u"W", u"D"] and flat.new(u"D").code == u"D-02"
flat.recode(u"X-")
assert flat.open.code == u"X-" and flat.recode(flat.open.code)[1] == u"X-01"
print("SECTION, TITLE AND CODE PASSED")

# ---- tags with no note, notes nobody uses ----
ASKS = dict(USES)
ASKS.update({u"07012": [[(u"Detail", u"A5.02")], [(u"Detail", u"A4.01")], [(u"Detail", u"")]], u"IGL2": [[(u"Elevation", u"A6.10")]],
             u"": [[(u"Plan", u"A1.2")]], u"07003": [[(u"Plan", u"A1.2")]]})
d = N.Desk(rows(GLASS), ASKS, types={u"05048": 2})
assert d.missing() == [u"07003", u"07012", u"IGL2", u""] and [d.why_missing(c)[0] for c in d.missing()] == [
    u"Not in the list", u"Not in the list", u"In the list, but it has no text yet", u"No code"]
assert d.why_missing(u"07012")[1] == u"3 tags in this model ask for 07012, and the list has no such note."
assert d.places(u"07012") == u"3 tags, on A4.01 (detail), A5.02 (detail)."
d.show = N.LOST
assert [(x.Kind, x.Code, x.State, x.key) for x in d.lines()][1:] == [
    (u"lost", u"07012", u"3 tags", u"07012"), (u"lost", u"IGL2", u"1 tag", u"IGL2"), (u"lost", u"No code", u"1 tag", u"")]
d.sheet = u"A6.10"
assert d.missing() == [u"IGL2"]
d.clear()
d.show = N.UNUSED                                           # 05048 is in two types
assert codes(d) == [u"07002", u"GL3", u"W-07"] and d.not_used() == 3
assert u"2 types or materials hold its code" in d.where(at(d, u"05048")) and u"Another model" in d.where(at(d, u"07002"))
assert d.new(u"Div 07").code == u"07004"                    # never a code that tags ask for already
d.write_missing(u"07012")
assert (d.open.code, d.open.under) == (u"07012", u"Div 07") and u"07012" in d.missing()     # no text yet
d.write(u"FLASHING, PREFINISHED")
assert u"07012" not in d.missing() and [c.code for c in d.changes()] == [u"07012"]
d.move(u"Div 05")
assert (d.open.code, d.open.under) == (u"07012", u"Div 05")
d.write_missing(u"IGL2")
assert d.open is at(d, u"IGL2") and d.open.under == u"IGL"
d.pick(at(d, u"07001"))
d.remove()
assert u"07001" in d.missing() and d.was_removed(u"07001") and u"you removed that note" in d.why_missing(u"07001")[1]
d.write_missing(u"07001")
assert not at(d, u"07001").gone and u"07001" not in d.missing() and len([r for r in d.rows if r.code == u"07001"]) == 1
d.new(u"Div 07")
assert u"1 tag in this model already asks for it" in d.recode(u"07003")[0] and d.open.code == u"07003"
print("TAGS AND UNUSED NOTES PASSED")

# ---- the finishes of the project ----


def finish(code, note, group, status=u"spec", **more):
    return dict(more, code=code, note=note, group=group, status=status, section=u"09 30 13", material=u"09_Tile")


FIN = [finish(u"IGL1", u"GLASS, CLEAR", u"Glass"), finish(u"TL4", u"TILE, MATTE", u"Floors"), finish(u"GL3", u"OLD GLASS, TINTED", u"Glass", u"open"),
       finish(u"W-07", u"wall.", u"Walls", u"off"), finish(u"W-08", u"NEVER", u"Walls", u"off"), finish(u"EP1", u"PAINT", u"Paint"),
       finish(u"EP1", u"PANEL", u"Exterior")]
d = N.Desk(rows(GLASS))
assert d.to_add() == [] and d.to_fix() == 2
d.use_library(u"Sample", FIN)
assert [f[u"code"] for f in d.to_add()] == [u"IGL1", u"TL4", u"EP1"]
assert [[f.text for f in d.faults[at(d, c)]] for c in (u"GL3", u"W-07")] == [
    [u"The finishes library says: OLD GLASS, TINTED"], [u"The finishes library marks this finish as not used"]]
assert u"being worked out, section 09 30 13, material 09_Tile" in d.where(at(d, u"GL3")) and not d.stopped()
d.pick(at(d, u"GL3"))
d.fix(d.faults[d.open][0])
assert d.open.text == u"OLD GLASS, TINTED" and d.open not in d.faults
assert d.new(u"IGL").code not in (u"IGL1", u"TL4")          # a finish waits for that code
d.show = N.FINISH
assert [(x.Kind, x.Code or x.Text, x.State) for x in d.lines()][:3] == [
    (u"head", u"Glass", u""), (u"finish", u"IGL1", u"in the spec"), (u"head", u"Floors", u"")]
d.add_finish(FIN[1])
assert (d.open.code, d.open.text, d.open.under) == (u"TL4", u"TILE, MATTE", u"IFL")
d.move(u"IGL")
assert (d.open.code, d.open.under) == (u"TL4", u"IGL")      # its code stays
d.add_finishes()
assert d.to_add() == [] and at(d, u"IGL1").text == u"GLASS, CLEAR" and [f.text for f in d.faults[at(d, u"EP1")]] == [
    u"The finishes library uses this code for 2 finishes"]
d.undo()
assert len(d.to_add()) == 2 and at(d, u"IGL1").text == u""
d.use_library(u"", [])
assert d.to_add() == [] and not d.stopped()
d.want([{u"text": u"Old glass, tinted."}, {u"text": u"PIVOT", u"group": u"05"}, {u"text": u"pivot."}])     # for another tool
assert d.open is None and not d.can_undo() and len([r for r in d.rows if r.asked]) == 1
d.pick([r for r in d.rows if r.asked][0])
d.write(u"PIVOT, FLOOR")
d.recode(u"PV")
d.move(u"IGL")
while d.can_undo():                                         # undo keeps what was asked, whatever was done to the note
    assert u"PIVOT" in d.wanted([{u"text": u"PIVOT"}])
    d.undo()
assert d.wanted([{u"text": u"PIVOT"}, {u"text": u"NOT HERE"}]) == {u"PIVOT": [r for r in d.rows if r.asked][0].code}
d.pick([r for r in d.rows if r.asked][0])
d.write(u"PIVOT, FLOOR")
assert d.wanted([{u"text": u"PIVOT"}, {u"text": u"NOT HERE"}]) == {u"PIVOT": d.open.code} and d.open.text == u"PIVOT, FLOOR"
print("FINISHES PASSED")

# ---- spelling ----
import poche_spelling as S           # noqa: E402
known = os.path.join(tempfile.mkdtemp(), "keynotes", "known words.txt")
sp = S.open_speller(known)
for text, wrong in (
        (u"FLASHNG, PREFINISHED, COLOR TO MATCH CLADDING", [(u"FLASHNG", u"FLASHING"), (u"COLOR", u"COLOUR")]),
        (u"GWB ON HSS, EPDM, ACM PANEL, 19MM O.C. AT GL3 AND TL-4, U.N.O.", []), (u"ALUMINUM LOUVRE, GALVANIZED, CENTRED", []),
        (u"Shedule of flashng", [(u"Shedule", u"Schedule"), (u"flashng", u"flashing")]), (u"DOOR'S CAN'T", []),
        (u"STEELANGLE, INTUMESENT PAINT", [(u"STEELANGLE", u"STEEL ANGLE"), (u"INTUMESENT", u"INTUMESCENT")]),
        (u"INSULATOIN, MEMBRNE, SEALENT", [(u"INSULATOIN", u"INSULATION"), (u"MEMBRNE", u"MEMBRANE"), (u"SEALENT", u"SEALANT")]),
        (u"KLORVEX PANEL", [(u"KLORVEX", None)])):
    assert sp.check(text) == wrong, sp.check(text)
sp.know(u"Klorvex")
assert sp.check(u"KLORVEX PANEL") == [] and S.open_speller(known).check(u"KLORVEX") == []
d = N.Desk(rows(), USES, BANK, PAGE, sp)
d.show = N.SPELL
assert [r.code for _, some in d.shown()[0] for r in some] == [u"201"] and d.to_spell() == 1 and not d.stopped()
d.pick(at(d, u"201"))
d.fix(d.misspelled(d.open)[0])
assert d.open.text == u"EMERGENCY SHOWER" and d.to_spell() == 0
print("SPELLING PASSED")

d = desk()
for code, text in ((u"05048", u"OURS"), (u"07001", u"OURS TOO"), (u"202", u"AND THIS")):
    d.pick(at(d, code))
    d.write(text)
three = [K.Conflict(c, t) for c, t in zip(d.changes(), ((u"THEIRS", u"Div 05"), (u"THEIRS", u"Div 07"), None))]
d.settle(three[0], False)
d.settle(three[1], True)
d.settle(three[2], True)
assert [(c.kind, c.code, c.was) for c in d.changes()] == [(K.CHANGED, u"07001", (u"THEIRS", u"Div 07")),
                                                          (K.ADDED, u"202", (u"", u"200"))]
assert at(d, u"05048").text == u"THEIRS"
print("CONFLICTS PASSED")

# ---- the files -------------------------------------------------------------------------------
work = tempfile.mkdtemp()


def write(name, data):
    path = os.path.join(work, name)
    with open(path, "wb") as f:
        f.write(data)
    return path


def text_of(source):
    return u"".join(u"\t".join(r) + u"\r\n" for r in source if r[1]).encode("cp1252")


def read(path):
    with open(path, "rb") as f:
        return f.read()


def excel(name, source):
    path = os.path.join(work, name)
    X.write_tables(path, [{"name": n, "headers": [u"", u"", u""], "rows": source} for n in (u"Keynotes", u"Copy")])
    return path


def plain_save(path, sheet, wanted, written=None):
    """a save without Excel: it writes a plain workbook, so the rest is really done."""
    out, now = E.Saved(), E.read(path).rows
    plan = K.plan(now, wanted)
    out.conflicts, out.rows = plan.conflicts, now
    if out.conflicts:
        return out
    out.backup = E.back_up(path)
    again = [K.Row(r.code, r.text, r.under) for r in now]
    for row, column, text in plan.sets:
        r = again[[x.place for x in now].index(row)]
        r.text, r.under = (text, r.under) if column == 2 else (r.text, text)
    for after, values in plan.inserts:
        again.insert([x.place for x in now].index(after) + 1, K.Row(*values))
    excel(os.path.basename(path), [(r.code, r.text, r.under) for r in again])
    out.rows = E.read(path).rows
    if written:
        written(out.rows)
    return out


try:
    # no Excel: only the changed lines of the team's own file move
    team = u"Notes of this team\t\t\nW\tWalls\t\nW-01\tGypsum board, painted\tW\nW-02\tTile\tW\n"
    path = write(u"team.txt", team.encode("ascii"))
    p = P.Project(path, None)
    d = N.Desk(p.rows())
    assert p.target == u"text file" and u"no Excel" in p.about() and p.extra(d) == []
    d.new()
    assert d.open.code == u"W-03"
    d.write(u"Steel stud")
    out = p.save(d, True)
    assert read(path).decode("ascii") == team + u"W-03\tSteel stud\tW\n" and out.wrote_text and not out.conflicts
    assert len(os.listdir(os.path.join(work, E.BACKUPS))) == 1
    p = P.Project(path, None)
    d = N.Desk(p.rows())
    d.pick(at(d, u"W-02"))
    d.write(u"Tile, full height")
    write(u"team.txt", team.replace(u"Tile", u"Stone").encode("ascii"))
    out = p.save(d, True)
    assert [c.theirs[0] for c in out.conflicts] == [u"Stone"] and b"Stone" in read(path)
    d.settle(out.conflicts[0], True)
    assert not p.save(d, True).conflicts and b"Tile, full height" in read(path)
    try:
        P.Project(write(u"empty.txt", b"nothing here"), None)
        raise AssertionError("no stop")
    except E.Stop:
        pass
    print("TEXT FILE PASSED")

    # an Excel that is one note ahead of its text file
    book, text = excel(u"Keynotes.xlsx", LIST), write(u"Keynotes.txt", text_of(LIST[:5] + LIST[6:]))
    p = P.Project(text, book)
    d = N.Desk(p.rows(), USES)
    assert p.target == u"Excel" and [(c.kind, c.code) for c in p.extra(d)] == [(K.ADDED, u"07001")]
    d.new(u"Div 05")
    d.write(u"STEEL PLATE")
    out = p.save(d, True, write=plain_save)
    want = [x if x[0] != u"05049" else (u"05049", u"STEEL PLATE", u"Div 05") for x in LIST]
    assert sorted(read(text).splitlines()) == sorted(text_of(want).splitlines()) and out.wrote_text and not out.problem
    assert [r.text for r in E.read(book).rows if r.code == u"05049"] == [u"STEEL PLATE"]
    p = P.Project(text, book)
    d = N.Desk(p.rows())
    d.pick(at(d, u"202"))
    d.write(u"LINE OF ROOF ABOVE")
    before = read(text)
    assert not p.save(d, False, write=plain_save).wrote_text and read(text) == before     # the Excel alone
    p = P.Project(text, book)
    d = N.Desk(p.rows())
    assert [c.code for c in p.extra(d)] == [u"202"] and p.save(d, True).wrote_text and b"ROOF" in read(text)
    write(u"Keynotes.txt", before)
    try:
        p.save(d, True)
        raise AssertionError("no stop")
    except E.Stop as ex:
        assert u"Someone changed the text file" in u"%s" % ex and read(text) == before
    os.remove(text)                                          # none yet: the whole list
    p = P.Project(None, book)
    assert p.text == text and p.save(N.Desk(p.rows()), True).wrote_text and read(text).count(b"\r\n") == 11
    print("EXCEL AND TEXT FILE PASSED")

    assert N.beside(text) == book and N.beside(path) == book and N.beside(os.path.join(work, u"none", u"a.txt")) is None
    excel(u"Old keynotes.xlsx", LIST)
    assert N.beside(path) is None and N.beside(text) == book  # two could be it: ask
    m = N.Memory(os.path.join(work, u"poche", u"projects.json"))
    m.keep(u"a model", text=text, excel=u"")
    m.tried(1)
    m.keep(u"mod\u00e8le", text=u"C:/\u00c9tude/a.txt")     # IronPython's json stops on an accent unless it is told not to
    m = N.Memory(m.path)
    assert m.get(u"a model") == {u"text": text, u"excel": u""} and m.tried() == 1 and m.get(u"other") == {} and u"\u00c9tude" in m.get(u"mod\u00e8le")[u"text"]
    for name, data in ((u"Poche keynotes 1.json", {u"format": u"poche-keynotes", u"notes": [{u"text": u" A  B ", u"group": u"07"}, {}]}),
                       (u"keynote bank v1.json", {u"notes": [{u"t": u"ONE"}, {u"t": u""}]})):
        with io.open(os.path.join(work, name), "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps(data, ensure_ascii=False))
    write(u"Poche keynotes 2.json", b"not json")
    assert N.page_notes([work]) == [{u"text": u"A B", u"group": u"07", u"prefix": u""}] and N.bank_notes([work]) == [u"ONE"]
    wanted = {u"format": u"poche-keynotes", u"model": u"m1", u"notes": [{u"text": u"a b."}, {u"text": u"PIVOT", u"group": u"08"}]}
    lib = {u"format": u"poche-finishes", u"project": u"Sample: one", u"made": u"2026-12-01", u"finishes": [{u"code": u"TL1", u"note": u"OLD"}]}
    for name, data in ((u"Poche wanted notes m1.json", wanted), (u"Poche finishes a.json", dict(lib, made=u"2026-12-02", finishes=[
            {u"code": u"TL1", u"note": u" TILE  ONE \u00c9", u"status": u"spec", u"to_settle": u""}, {u"code": u"TL2"}])), (u"Poche finishes b.json", lib)):
        with io.open(os.path.join(work, name), "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps(data, ensure_ascii=False))
    assert [n[u"text"] for n in N.page_notes([work], u"m1")] == [u"A B", u"PIVOT"] and len(N.page_notes([work], u"m2")) == 1
    found = N.libraries([work])
    assert list(found) == [u"Sample: one"] and [(f[u"code"], f[u"note"]) for f in found[u"Sample: one"][u"finishes"]] == [(u"TL1", u"TILE ONE \u00c9")]
    N.keep_library(os.path.join(work, u"kept"), found[u"Sample: one"])
    assert N.libraries([os.path.join(work, u"kept")]) == found
    print("FINDING FILES PASSED")
finally:
    shutil.rmtree(work)

if sys.platform == "cli":
    import time
    big = [(u"1", u"SPEC", u"")] + [(u"G%d" % (i // 40), u"GROUP %d" % (i // 40), u"1") if i % 40 == 0 else
                                    (u"%05d" % i, u"STEEL PLATE %d WITH SEALANT AT WALL TYPE %d" % (i, i % 7), u"G%d" % (i // 40))
                                    for i in range(900)]
    d, began = N.Desk(rows(big), {}, [u"NOTE %d OF THE BANK, PAINTED" % i for i in range(575)]), time.time()
    d.pick(at(d, u"00005"))
    d.nearest()
    began = time.time()
    for i in range(5):
        d.write(u"STEEL PLATE, NUMBER %d" % i)
        d.nearest()
        d.lines()
        d.side()
    print("900 NOTES: %d ms for each stop in typing" % ((time.time() - began) * 200))
    sys.stdout.flush()
    os._exit(0)                                              # what follows needs Python 3

# ---- the window, with stand-in controls ------------------------------------------------------------
import test_dialogs as T              # noqa: E402   (runs its own tests first)
import poche_dialogs as D             # noqa: E402


class List(list):
    def Refresh(self):
        self.refreshed = getattr(self, "refreshed", 0) + 1


Plain = T.El


class Control(Plain):
    """also lists that take their lines from the script."""
    def __init__(self, node):
        Plain.__init__(self, node)
        self._one, self.IsChecked, self.IsDropDownOpen, self.IsKeyboardFocused = None, False, False, False
        self.DropDownClosed, self.LostFocus = T.Event(), T.Event()

    @property
    def ItemsSource(self):
        return self.Items

    @ItemsSource.setter
    def ItemsSource(self, some):
        self.Items, had, self._one = List(some), self._one, None
        if had is not None:
            self.SelectionChanged.fire(self, None)

    @property
    def SelectedItem(self):
        return self._one

    @SelectedItem.setter
    def SelectedItem(self, item):
        assert item is None or item in self.Items, item
        if item is not self._one:
            self._one = item
            self.SelectionChanged.fire(self, None)

    @property
    def SelectedIndex(self):
        return self.Items.index(self._one) if self._one is not None else -1

    @SelectedIndex.setter
    def SelectedIndex(self, i):
        self.SelectedItem = self.Items[i] if i >= 0 else None


T.El = Control
import poche_keynotes_window as W     # noqa: E402


def seen(el):
    return el.Visibility == T.Vis.Visible


def choose(w, code):
    w.list_lb.SelectedItem = [x for x in w.list_lb.Items if x.Code == code][0]


def type_in(w, text):
    w.note_tb.Text = text
    assert w.timer.on
    w.timer.Tick.fire()


def use(w):
    assert seen(w.none_tb) and not seen(w.edit_p) and w.save_b.IsEnabled and u"behind the Excel by 1" in w.foot_tb.Text
    assert w.fix_b.Content == u"To fix 2" and w.page_b.Content == u"From your page 2" and w.sum_tb.Text == u"5 notes"
    choose(w, u"07001")
    assert seen(w.edit_p) and w.code_tb.Text == u"07001" and w.note_tb.Text == u"VAPOUR MEMBRANE"
    assert w.group_cb.Items[w.group_cb.SelectedIndex] == u"Div 07   THERMAL" and u"A5.01 (detail)" in w.where_tb.Text
    assert w.fault_t_0.Text == u"No faults found" and not seen(w.fault_1)
    type_in(w, u"VAPOUR MEMBRANE, SELF ADHERED.")
    assert w.fault_t_0.Text == u"Ends with a full stop" and seen(w.fault_f_0) and w.foot_tb.Text.startswith(u"1 change waiting")
    assert [x.State for x in w.list_lb.Items if x.Code == u"07001"] == [u"changed"] and w.list_lb.Items.refreshed
    T.click(w.fault_f_0)
    assert w.note_tb.Text == u"VAPOUR MEMBRANE, SELF ADHERED" and w.fault_t_0.Text == u"No faults found"
    w.search_tb.Text = u"caulking"
    assert [x.Code for x in w.list_lb.Items] == [u"", u"07002"] and u"by meaning" in w.sum_tb.Text and seen(w.clear_b)
    T.click(w.new_b)
    assert w.search_tb.Text == u"" and w.code_tb.Text == u"07003" and w.note_tb.Text == u""
    type_in(w, u"STEEL ANGLE")
    assert u"05048" in w.near_s_0.Text and seen(w.near_o_0) and u"galvanized" in w.near_t_1.Text.lower() and not seen(w.near_o_1)
    T.click(w.near_u_1)
    assert w.note_tb.Text == u"STEEL ANGLE, GALVANIZED"
    assert w.what_tb.Text == u"New note" and w.code_tb.IsEnabled and [w.section_0.Content, w.section_0.Tag, w.section_1.Content] == [
        u"Specs", u"on", u"Drawings"] and not seen(w.section_2)
    assert w.group_cb.Items == [u"Div 05   METALS", u"Div 07   THERMAL"]
    assert not seen(w.code_u)
    w.code_tb.Text = u"AH"
    w.code_tb.Text = u"AHU"
    w.timer.Tick.fire()
    w.code_tb.LostFocus.fire()                               # what they typed stays, the number is an offer
    assert w.desk.open.code == u"AHU" and w.code_tb.Text == u"AHU" and w.code_s.Text == u"AHU is free." and w.code_u.Content == u"Use AHU1"
    assert [x.Code for x in w.list_lb.Items if x.key is w.desk.open] == [u"AHU"] and seen(w.code_u)
    T.click(w.code_u)
    assert w.desk.open.code == u"AHU1" and w.code_tb.Text == u"AHU1" and not seen(w.code_u) and not w.timer.on
    w.note_tb.IsKeyboardFocused = True
    type_in(w, u"STEEL FLASHNG ANGLE, GALVANIZD")            # not the word they are in the middle of
    assert w.fault_t_0.Text == u"Is FLASHNG meant to be FLASHING?" and not seen(w.fault_1) and seen(w.fault_k_0)
    w.note_tb.IsKeyboardFocused = False
    w.note_tb.LostFocus.fire()
    assert seen(w.fault_1) and w.spell_b.Content == u"Spelling 2" and seen(w.spell_b)
    T.click(w.fault_f_1)
    T.click(w.fault_k_0)
    assert w.note_tb.Text == u"STEEL FLASHNG ANGLE, GALVANIZED" and w.fault_t_0.Text == u"No faults found" and not seen(w.fault_k_0)
    type_in(w, u"STEEL ANGLE, GALVANIZED")
    w.code_tb.Text = u"05048"                                # used already, and the person goes straight on
    w.code_tb.LostFocus.fire()
    assert w.code_tb.Text == u"AHU1" and w.code_u.Content == u"Use 07003" and u"05048 is taken by STEEL ANGLE" in w.code_s.Text and w.note_tb.Text == u"STEEL ANGLE, GALVANIZED"
    T.click(w.section_1)                                     # one title there: no second step
    assert w.desk.open.under == u"200" and w.code_tb.Text == u"203" and w.section_1.Tag == u"on"
    T.click(w.section_0)
    assert w.group_cb.IsDropDownOpen and w.group_cb.SelectedIndex == -1 and w.desk.open.under == u"200"
    w.group_cb.DropDownClosed.fire()                         # no title chosen: back to where it is
    assert w.section_1.Tag == u"on" and w.group_cb.SelectedIndex == 0
    T.click(w.section_0)
    w.group_cb.SelectedIndex = 0
    assert w.code_tb.Text == u"05049" and w.desk.open.under == u"Div 05"
    T.click(w.near_o_0)
    assert w.code_tb.Text == u"05048" and not w.code_tb.IsEnabled and w.what_tb.Text == u"05048"
    w.side_lb.SelectedItem = [x for x in w.side_lb.Items if x.key == u"2"][0]
    assert [x.Code for x in w.list_lb.Items] == [u"", u"201", u"202"]
    w.view_cb.SelectedItem = u"Detail"
    assert w.sum_tb.Text.startswith(u"Nothing here")
    T.click(w.clear_b)
    assert w.view_cb.SelectedItem == N.ANY and len(w.list_lb.Items) == 9, len(w.list_lb.Items)
    T.click(w.page_b)
    assert w.page_b.Tag == u"on" and [x.Kind for x in w.list_lb.Items] == [u"page", u"page"]
    w.list_lb.SelectedItem = w.list_lb.Items[0]
    assert w.code_tb.Text == u"07003" and w.page_b.Content == u"From your page 1" and w.desk.show == N.ALL
    T.click(w.undo_b)
    assert w.page_b.Content == u"From your page 2"
    choose(w, u"202")
    T.click(w.remove_b)
    assert w.remove_b.Content == u"Bring it back" and not w.note_tb.IsEnabled
    T.SCRIPT.append(lambda n: T.click(n.ok_b))
    T.click(w.how_b)
    T.SCRIPT.append(lambda n: T.click(n.no_b))
    T.press(w, T.Key.Escape)
    assert not w.closed
    T.click(w.save_b)
    assert seen(w.review_g) and not seen(w.desk_g) and [(x.Code, x.State) for x in w.diff_lb.Items] == [
        (u"05049", u"New"), (u"07001", u"Changed"), (u"202", u"Removed"), (u"9", u"In the Excel already. New in the text file")]
    T.press(w, T.Key.Escape)                                 # one step back, not out
    assert seen(w.desk_g) and not w.closed
    T.click(w.save_b)
    w.text_ck.IsChecked = False
    T.click(w.save_b)
    assert w.closed


def lists(w):
    """the new lists: tags with no note, notes nobody uses, finishes."""
    assert [seen(b) for b in (w.lost_b, w.unused_b, w.finish_b)] == [True, True, False] and not seen(w.lost_p)
    T.click(w.unused_b)
    assert [x.Code for x in w.list_lb.Items if x.Code] == [u"07002", u"GL3", u"W-07"] and w.unused_b.Content == u"Not used 3"
    assert w.sum_tb.Text == u"3 notes, but Poch\u00e9 couldn't read 2 tags. Check before you remove one."
    T.click(w.lost_b)
    assert w.lost_b.Content == u"Tags with no note 4" and w.sum_tb.Text == u"4 to look at. Poch\u00e9 couldn't read 2 more tags."
    w.list_lb.SelectedItem = w.list_lb.Items[3]
    assert seen(w.lost_p) and not seen(w.edit_p) and not seen(w.none_tb) and not seen(w.fill_b) and w.lost_t.Text == u"No code"
    w.list_lb.SelectedItem = w.list_lb.Items[1]
    assert w.lost_t.Text == u"07012" and seen(w.fill_b) and w.tags_b.Content == u"Select the tags in Revit" and u"A5.02" in w.lost_w.Text
    T.click(w.fill_b)
    assert seen(w.edit_p) and not seen(w.lost_p) and w.code_tb.Text == u"07012" and w.desk.show == N.ALL
    type_in(w, u"FLASHING")
    assert w.lost_b.Content == u"Tags with no note 3"
    answers = [None, (u"Sample", FIN)]
    w.library = lambda: answers.pop(0)
    T.click(w.lib_b)
    assert not seen(w.finish_b)
    T.click(w.lib_b)
    assert w.desk.show == N.FINISH and w.finish_b.Content == u"Finishes to add 3" and seen(w.every_b) and w.every_b.Content == u"Add all 3"
    w.list_lb.SelectedItem = [x for x in w.list_lb.Items if x.Code == u"TL4"][0]
    assert w.code_tb.Text == u"TL4" and w.note_tb.Text == u"TILE, MATTE" and u"material 09_Tile" in w.where_tb.Text
    T.click(w.finish_b)
    T.click(w.every_b)
    assert w.desk.show == N.CHANGED and w.chg_b.Content == u"Changed 4" and not seen(w.finish_b) and not seen(w.every_b)
    T.click(w.lost_b)
    w.list_lb.SelectedItem = w.list_lb.Items[0]
    T.SCRIPT.append(lambda n: T.click(n.no_b))
    T.click(w.tags_b)                                        # changes are waiting, so it asks
    assert not w.closed
    T.SCRIPT.append(lambda n: T.click(n.ok_b))
    T.click(w.tags_b)
    assert w.closed


d = N.Desk(rows(GLASS), ASKS, types={u"05048": 2}, unread=2)
T.SCRIPT.append(lists)
assert W.show(d, u"about") == (W.SELECT, False) and d.lost == u"07003"


def no_titles(w):
    """a list without titles: every way to a new note says that it needs one, and nothing breaks."""
    said = []

    def told(n):
        said.append(n.title_tb.Text)
        T.click(n.ok_b)
    T.click(w.lost_b)
    w.list_lb.SelectedItem = w.list_lb.Items[0]
    for press in (lambda: T.click(w.fill_b), lambda: T.click(w.new_b), lambda: T.click(w.finish_b) or setattr(
            w.list_lb, "SelectedItem", w.list_lb.Items[1]), lambda: T.click(w.every_b)):
        T.SCRIPT.append(told)
        press()
    assert said == [u"This list needs a title first"] * 4 and w.list_lb.SelectedItem is None and not w.desk.changes(), said
    T.press(w, T.Key.Escape)


for flat in ([], [(u"A", u"HEADING", u"")]):
    d = N.Desk(rows(flat), {u"07012": [[(u"Plan", u"A1")]]})
    d.use_library(u"Sample", FIN)
    d.add_finish(FIN[0])
    d.add_finishes()
    d.write_missing(u"07012")
    assert d.open is None and not d.changes()
    T.SCRIPT.append(no_titles)
    assert W.show(d, u"about") == (None, False)

extra = [K.Change(K.ADDED, u"9", None, (u"NINE", u"200"))]
T.SCRIPT.append(use)
d = desk(S.open_speller(known))
assert W.show(d, u"about", habits=K.habits(d.rows), extra=lambda _: extra) == (W.SAVE, False)
assert [(c.kind, c.code) for c in d.changes()] == [(K.ADDED, u"05049"), (K.CHANGED, u"07001"), (K.REMOVED, u"202")]


def again(w):
    assert seen(w.review_g)
    T.click(w.back_b)
    T.SCRIPT.append(lambda n: T.click(n.ok_b))
    T.click(w.file_b)


T.SCRIPT.append(again)
assert W.show(d, u"about", review=True) == (W.FILES, False)
T.SCRIPT.append(lambda w: (seen(w.edit_p) or w.save_b.IsEnabled or w.foot_tb.Text != u"No changes") and 1 / 0 or T.press(w, T.Key.Escape))
assert W.show(N.Desk([]), u"about", target=u"text file") == (None, False)
assert not T.SCRIPT
print("WINDOW PASSED")

# ---- the button, in a stand-in Revit ----------------------------------------------------------------
import types                          # noqa: E402
NS = types.SimpleNamespace
log = []


class Id(object):
    InvalidElementId = None

    def __init__(self, n):
        self.n = n

    def ToString(self):
        return u"%s" % self.n


class Said(object):
    def __init__(self, text):
        self.text = text

    def ToString(self):
        return self.text


class Transaction(object):
    def __init__(self, doc, name):
        self.on = False

    def Start(self):
        self.on = True

    def Commit(self):
        log.append("commit")
        self.on = False
        return "Committed"

    def RollBack(self):
        log.append("rollback")

    def HasStarted(self):
        return True

    def HasEnded(self):
        return not self.on


class Sheet(object):
    ViewType, SheetNumber = Said("DrawingSheet"), u"A1.01"


class Collector(object):
    def __init__(self, doc):
        self.doc = doc

    def OfClass(self, kind):
        return self.doc.ports if kind == 1 else [holder(u"07002"), holder(None)]

    def WhereElementIsElementType(self):
        return [holder(u"07002"), NS(get_Parameter=lambda p: None)]

    def OfCategory(self, kind):
        return self

    def WhereElementIsNotElementType(self):
        return self.doc.tags


def holder(code):
    return NS(get_Parameter=lambda p: NS(AsString=lambda: code) if p == 2 else 1 / 0)


def tag(key, view, text=u""):
    return NS(Id=(key, view, text), get_Parameter=lambda p: NS(AsString=lambda: key), TagText=text, OwnerViewId=Id(view))


class Table(object):
    status = "Success"

    def __init__(self, path):
        self.path = path

    def IsExternalFileReference(self):
        return self.path is not None

    def GetExternalFileReference(self):
        return NS(GetAbsolutePath=lambda: self.path)

    def GetExternalResourceReferences(self):
        raise Exception("not linked")

    def Reload(self, results):
        log.append("reload")
        return Said(self.status)

    def LoadFrom(self, place, results):
        log.append(("link", place))
        return Said("Success")


def view(kind, primary=None):
    return NS(ViewType=Said(kind), GetPrimaryViewId=lambda: primary)


none = NS(GetFileReadErrors=list, GetFileSyntaxErrors=list, GetFailureMessages=lambda: [NS(GetDescriptionText=lambda: u"a warning")])
T.pyrevit.DB.__dict__.update(
    KeynoteTable=NS(GetKeynoteTable=lambda doc: doc.table), ElementId=Id, Transaction=Transaction, ViewSheet=Sheet, Viewport=1, Material=2,
    KeyBasedTreeEntriesLoadResults=lambda: none, FilteredElementCollector=Collector, BuiltInCategory=NS(OST_KeynoteTags=1),
    BuiltInParameter=NS(KEY_VALUE=1, KEYNOTE_PARAM=2), TransactionStatus=NS(Committed="Committed"), PathType=NS(Absolute=1),
    ModelPathUtils=NS(ConvertModelPathToUserVisiblePath=lambda p: p, ConvertUserVisiblePathToModelPath=lambda p: p),
    ExternalResourceTypes=NS(BuiltInExternalResourceTypes=NS(KeynoteTable=1)),
    ExternalResourceReference=NS(CreateLocalResource=lambda doc, kind, path, how: path))
picked = []
T.pyrevit.forms.pick_file = lambda **k: picked.pop(0)
T.pyrevit.script = NS()
work = tempfile.mkdtemp()
os.environ["POCHE_EXCHANGE"], os.environ["HOME"] = os.path.join(work, u"exchange"), work
book, text = excel(u"Keynotes.xlsx", LIST), write(u"Keynotes.txt", text_of(LIST))
views = {u"1": view("Detail"), u"2": view("FloorPlan"), u"3": view("FloorPlan", Id(2)), u"9": Sheet()}
doc = NS(IsFamilyDocument=False, IsModelInCloud=False, IsWorkshared=False, PathName=u"C:/model.rvt", Title=u"model", table=Table(text),
         GetElement=lambda i: views.get(i.ToString()), ports=[NS(SheetId=Id(9), ViewId=Id(1)), NS(SheetId=Id(9), ViewId=Id(3))],
         tags=[tag(u"07001", 1), tag(u"07001", 2), tag(None, 2, u"201"), tag(None, 1, u"SOME WORDS"), tag(u"202", 9)])
odd = [tag(u"07099", 1), tag(None, 1), tag(None, 2, u"?"), tag(None, 2, u"Steel angle"), tag(u"VAPOUR MEMBRANE", 1, u"STEEL ANGLE"), tag(u"07099", 1, u"STEEL ANGLE")]
T.pyrevit.revit = NS(doc=doc, uidoc=None)
import poche_keynotes_revit as R      # noqa: E402
NOTES = dict((x[0], x[1]) for x in LIST if x[1])
found = R.used(doc, NOTES)
assert found.unread == 1 and found.types == {u"07002": 2} and found.ids[u"202"] == [(u"202", 9, u"")] and found.uses == {
    u"07001": [[(u"Detail", u"A1.01")], [(u"Plan", u"A1.01")]], u"201": [[(u"Plan", u"A1.01")]], u"202": [[(u"Sheet", u"A1.01")]]}
doc.tags, plain_tags = odd, doc.tags
found = R.used(doc, NOTES)
assert sorted((c, len(found.ids[c])) for c in found.ids) == [(u"", 2), (u"05048", 1), (u"07001", 1), (u"07099", 2)] and not found.unread
doc.tags = plain_tags
assert R.linked_file(doc) == text and R.linked_file(NS(table=Table(None))) is None
SCRIPT_FILE = os.path.join(HERE, "..", "Poche.tab", "Sheets.panel", "Keynotes.pushbutton", "script.py")
E.save, tries = plain_save, []
import poche_keynotes_run as RUN      # noqa: E402
import poche_keynotes_add as ADD      # noqa: E402


def button(*steps, **more):
    """presses the button. Each step is what the person does in the next window. Everything has to be used."""
    del log[:]
    wanted = more.get("wanted")
    T.SCRIPT.extend(steps)
    with io.open(SCRIPT_FILE, encoding="utf-8") as f:
        source = f.read().split(u"\nmain()\n")[0]
    space = {"__file__": SCRIPT_FILE, "__name__": "button"}
    exec(compile(source, SCRIPT_FILE, "exec"), space)
    RUN.T = NS(run=lambda path, home: (tries.append(path), os.path.isdir(home) or os.makedirs(home),
                                            NS(folder=home, as_text=lambda: u"report", good=lambda: good[0], lines=[(False, u"A check", u"")]))[2])
    # its save was bound before the stand-in took Excel's place
    keep = P.Project.save
    P.Project.save = lambda self, desk, publish: keep(self, desk, publish, write=plain_save)
    try:
        return ADD.add(doc, os.path.join(work, u"exchange", u"keynotes"), wanted) if wanted else space["main"]()
    finally:
        P.Project.save = keep
        assert not T.SCRIPT and not picked, T.SCRIPT


def write_one(words):
    def step(w):
        T.click(w.new_b)
        type_in(w, words)
        T.click(w.save_b)
        T.click(w.save_b)
    return step


try:
    finished = []
    plain_notice = D.notice

    def notice(title, message=None, detail=None, **kw):
        finished.append(detail)
        plain_notice(title, message, detail=detail, **kw)
    D.notice = notice
    good, ok, no = [False], (lambda w: T.click(w.ok_b)), (lambda w: T.click(w.no_b))
    # confirm the Excel beside it, the test on a copy fails, then works, then it is saved
    button(lambda w: T.click(w.opt_0), write_one(u"STEEL PLATE"), ok, no,
           lambda w: (good.__setitem__(0, True), T.click(w.save_b)), ok, ok)
    assert log == ["reload", "commit"] and len(tries) == 2 and b"STEEL PLATE" in read(text), log
    assert [r.text for r in E.read(book).rows if r.code == u"05049"] == [u"STEEL PLATE"]
    # the files that were saved come first, by their full path, and the copies after them
    told = finished[-1].split(u"\n")
    assert told[0] == u"1 note saved in your Excel: %s" % book and told[1] == u"Text file saved: %s" % text, told
    assert told.index(u"") > 1 and len(told[told.index(u"") + 2:]) == 2 and u"Keynote backups" in told[-1]
    # the Excel is in use: said why, before the test on a copy, and nothing is written. Then it is closed
    real, was, answers = E.why_not, read(book), [u"It is open over there."]
    E.why_not = lambda path: answers.pop() if answers else None

    def refused(w):
        assert w.message_tb.Text == u"It is open over there." and read(book) == was and len(tries) == 2
        T.click(w.ok_b)
    button(write_one(u"STEEL ROD"), refused, lambda w: (T.click(w.back_b), T.click(w.back_b)), ok)
    assert not log and read(book) == was
    E.why_not = real
    # it remembers both answers. Revit refuses: said so, and rolled back
    doc.table.status = "Failure"
    button(write_one(u"STEEL TUBE"), ok)
    assert log == ["reload", "rollback"] and len(tries) == 2 and u"Revit could not reload" in T.SHOWN[-1].message_tb.Text
    doc.table.status = "Success"

    # a colleague changed the same note: ask, then review again
    def edit_one(w):
        choose(w, u"202")
        type_in(w, u"OURS")
        source = [(r.code, r.text if r.code != u"202" else u"THEIRS", r.under) for r in E.read(book).rows]
        excel(u"Keynotes.xlsx", source)
        T.click(w.save_b)
        T.click(w.save_b)
    button(edit_one, lambda w: T.click(w.opt_1), lambda w: T.click(w.save_b), ok)
    assert [r.text for r in E.read(book).rows if r.code == u"202"] == [u"OURS"] and b"OURS" in read(text)
    # another file: a text file only, not linked yet
    doc.table, team = Table(None), write(u"team.txt", b"W\tWalls\t\r\nW-01\tTile\tW\r\n")
    picked.append(team)
    button(lambda w: T.click(w.file_b), lambda w: T.click(w.opt_1), write_one(u"Stone"), ok)
    assert log == [("link", team), "commit"] and b"W-02\tStone\tW" in read(team), log
    doc.table = Table(os.path.join(work, u"gone.txt"))
    button(lambda w: T.press(w, T.Key.Escape))              # remembered, so it opens. Closed again: nothing happens
    assert not log
    # the finishes library is chosen once, and the tags without a note are shown in Revit
    doc.table = Table(text)
    with io.open(os.path.join(work, u"exchange", u"keynotes", u"Poche finishes s.json"), "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps({u"format": u"poche-finishes", u"project": u"Sample", u"made": u"2026-12-02", u"finishes": FIN}))
    shown, doc.tags = [], doc.tags + odd
    R.select = lambda uidoc, ids: shown.append(ids)

    def look(w):
        T.SCRIPT.append(lambda n: T.click(n.opt_0))
        T.click(w.lib_b)
        assert w.finish_b.Content == u"Finishes to add 4", w.finish_b.Content
        T.click(w.lost_b)
        choose(w, u"07099")
        T.click(w.tags_b)
    button(look)
    assert shown == [[(u"07099", 1, u""), (u"07099", 1, u"STEEL ANGLE")]] and not log
    button(lambda w: (w.finish_b.Content == u"Finishes to add 4" or 1 / 0) and T.press(w, T.Key.Escape))
    memory = N.Memory(os.path.join(work, u"exchange", u"keynotes", u"projects.json"))
    memory.keep(u"c:/model.rvt", excel=book)
    # another tool's notes: one is there, two are new, and one of them gets other words and another title in the window
    want = [{u"text": u"Vapour membrane."}, {u"text": u"STEEL PIVOT", u"group": u"05"}, {u"text": u"SILICONE SEALANT", u"group": u"", u"prefix": u"SE1"}]

    def review(w):
        assert seen(w.review_g) and not seen(w.text_ck) and [x.State for x in w.diff_lb.Items] == [u"New", u"New"]
        assert [x.Text.split(u"\n")[1] for x in w.diff_lb.Items] == [u"Under Div 05  METALS", u"Under Div 07  THERMAL"]
        T.click(w.back_b)
        choose(w, u"SE1")
        type_in(w, u"SEALANT AT PIVOT")
        w.group_cb.SelectedIndex = 0                         # moved, so it gets that title's next code
        T.click(w.save_b)
        T.click(w.save_b)
    codes_now = button(review, ok, wanted=want)
    back = dict((r.code, (r.text, r.under)) for r in E.read(book).rows if r.text)
    assert codes_now[u"Vapour membrane."] == u"07001" and log == ["reload", "commit"]
    assert back[codes_now[u"STEEL PIVOT"]] == (u"STEEL PIVOT", u"Div 05")
    assert back[codes_now[u"SILICONE SEALANT"]] == (u"SEALANT AT PIVOT", u"Div 05") and b"SEALANT AT PIVOT" in read(text)
    assert button(wanted=want[:2]) == {u"Vapour membrane.": u"07001", u"STEEL PIVOT": codes_now[u"STEEL PIVOT"]} and log == ["reload", "commit"]
    was = read(book)
    leave = lambda w: (T.click(w.back_b), T.SCRIPT.append(lambda n: T.click(n.ok_b)), T.click(w.back_b))    # noqa: E731
    assert button(leave, wanted=[{u"text": u"ONE MORE"}]) is None and read(book) == was and not log
    doc.table.status = "Failure"
    assert button(lambda w: T.click(w.save_b), ok, wanted=[{u"text": u"ONE MORE"}]) is None and log == ["reload", "rollback"]
    assert button(ok, wanted=[{u"text": u"ONE MORE"}]) is None
    doc.table.status = "Success"
    # the model reads another file, which can't be reached: never linked to ours without asking
    doc.table = Table(os.path.join(work, u"gone.txt"))
    assert button(no, wanted=want[:1]) is None and not log
    assert u"gone.txt" in T.SHOWN[-1].xaml and u"Keynotes.txt" in T.SHOWN[-1].xaml
    assert button(ok, wanted=want[:1]) == {u"Vapour membrane.": u"07001"} and log == [("link", text), "commit"]
    doc.table, flat = Table(write(u"flat.txt", b"A\tHeading\t\r\n")), []
    memory.keep(u"c:/model.rvt", excel=u"")
    assert button(ok, wanted=want) is None and not log and u"needs a title" in T.SHOWN[-1].title_tb.Text
    doc.IsFamilyDocument = True
    assert button(ok, wanted=want) is None
    button(ok)
    print("BUTTON PASSED")
finally:
    shutil.rmtree(work)

sys.path.insert(0, os.path.join(HERE, "simulator"))
import subprocess                     # noqa: E402
import in_ironpython                  # noqa: E402
if in_ironpython.console() is None:
    print("IronPython skipped: no .NET here")
else:
    done = subprocess.run(["dotnet", in_ironpython.console(), os.path.abspath(__file__)], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, universal_newlines=True)
    print("\n".join("IronPython: " + x for x in done.stdout.strip().splitlines()))
    assert done.returncode == 0
