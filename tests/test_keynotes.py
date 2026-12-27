# -*- coding: utf-8 -*-
"""Keynotes without Revit or Excel: the text file, the faults, what is written where, and the steps in a stand-in Excel.
The stand-in answers the names Excel answers. Whether the real Excel does, only a run in Revit shows.
Run: python tests/test_keynotes.py     It runs itself again in IronPython when .NET is there."""
from __future__ import print_function
import io
import os
import re
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_keynotes as K            # noqa: E402
import poche_keynotes_excel as E      # noqa: E402
import poche_xlsx as X                # noqa: E402

TEXT = (u"PROJECT KEYNOTES\t\t\r\nHow to use this file\t\t\r\n"
        u"1\tSPECIFICATIONS\t\r\nDiv 07\tTHERMAL AND MOISTURE\t1\r\n"
        u"07001\tAIR AND VAPOUR MEMBRANE\tDiv 07\r\n07002\t\"FLASHING, PREFINISHED\"\tDiv 07\r\n"
        u"07005\tMINERAL WOOL INSULATION, 50mm\tDiv 07\r\nDiv 09\tFINISHES\t1\r\n09001\tX\tDiv 09\r\n"
        u"2\tSHEET NOTES\t\r\n200\tPLAN NOTES\t2\r\n201\tEMERENCY SHOWER.\t200\r\n")


def by(rows, code):
    return [r for r in rows if r.code == code][0]


# ---- the text file -------------------------------------------------------------------
f = K.read_text(TEXT.encode("cp1252"))
rows = f.rows()
assert [r.code for r in rows][:3] == [u"1", u"Div 07", u"07001"] and len(rows) == 10          # not the two lines above
assert by(rows, u"07002").text == u"FLASHING, PREFINISHED"
assert f.data() == TEXT.encode("cp1252") and K.changes(rows) == []
by(rows, u"07002").text = u"FLASHING, PREFINISHED, COLOUR AS NOTED"
by(rows, u"09001").gone = True
code = K.free_code(rows, u"Div 07")
assert code == u"07006", code
rows.append(K.Row(code, u"SEALANT, 10\xb0 JOINT", u"Div 07", new=True))
wanted = K.changes(rows)
assert sorted(c.kind for c in wanted) == [K.ADDED, K.CHANGED, K.REMOVED]
assert f.conflicts(wanted) == []
new = f.change(wanted).data().decode("cp1252")
want = TEXT.replace(u'"FLASHING, PREFINISHED"', u'"FLASHING, PREFINISHED, COLOUR AS NOTED"') \
    .replace(u"09001\tX\tDiv 09\r\n", u"").replace(u"Div 09\tF", u"07006\tSEALANT, 10\xb0 JOINT\tDiv 07\r\nDiv 09\tF")
assert new == want, new
other = K.read_text(TEXT.replace(u'"FLASHING, PREFINISHED"', u"SOMEONE ELSE").encode("cp1252"))
assert [(c.code, c.theirs[0]) for c in other.conflicts(wanted)] == [(u"07002", u"SOMEONE ELSE")]
short = K.read_text(b"W\tWalls\t\nW-01\tPainted\tW")                                          # no line break at the end
assert short.change([K.Change(K.ADDED, u"W-02", None, (u"Tile", u"W"))]).text == u"W\tWalls\t\nW-01\tPainted\tW\nW-02\tTile\tW\n"
assert K.free_code(short.rows(), u"W") == u"W-02"
assert K.read_text(u"A\t\u2192\t".encode("utf-8")).encoding == "utf-8" and K.read_text(b"A\t\xb0\t").encoding == "cp1252"
assert K.read_text(u"A\tB\t\r\n".encode("utf-16")).text == u"A\tB\t\r\n" and K.read_text(b"").rows() == []
assert K.fingerprint(u"AB\r\n") == K.fingerprint(u"AB") == u"2-132-198"
print("TEXT FILE PASSED")

# ---- codes, faults, wording ------------------------------------------------------------
R = K.Row
assert K.free_code([R(u"Div 08", u"OPENINGS", u"")], u"Div 08") == u"08001"
assert K.free_code([R(u"300", u"CEILINGS", u"")], u"300") == u"301"
assert K.free_code([R(u"ITL", u"TILE", u""), R(u"ITL1", u"", u"ITL")], u"ITL") == u"ITL1"      # a free one waits
found = K.faults([R(u"1", u"A TITLE", u""), R(u"2", u"TWICE", u"1"), R(u"2", u"AGAIN", u"1"), R(u"", u"NO CODE", u"1"),
                  R(u"4", u"LOST", u"9"), R(u"5", u"ALONE", u""), R(u"6", u"ARROW \u2192", u"1"), R(u"7", u"", u"1")])
assert sorted(found) == [1, 2, 3, 4, 5, 6] and all(x[0].level == K.STOP for x in found.values())
says = K.faults(K.read_text(TEXT.encode("cp1252")).rows())
shower = [x for x in says.values() if u"EMERENCY" in x[-1].text or u"EMERENCY" in x[0].text][0]
assert [x.fix for x in shower] == [u"EMERENCY SHOWER", u"EMERGENCY SHOWER."]
for text, right in ((u"ROOF HATCH", None), (u"STUDS AT 400mm O.C.", None), (u"GUARD (TYP.)", None), (u"DOOR.", u"DOOR"),
                    (u"INFILL WALL. MATCH EXISTING", u"INFILL WALL. MATCH EXISTING."), (u"INFILL WALL. MATCH IT.", None)):
    assert K.full_stop(text) == (right or text), text
print("FAULTS PASSED")

# ---- close notes and search ---------------------------------------------------------------
close = K.closest(u"MINERAL WOOL INSULATION, 75mm", [(1, u"MINERAL WOOL INSULATION, 50mm"), (2, u"DOOR FRAME")])
assert [(c[1], c[2]) for c in close] == [(u"Only the size differs", 1)]
assert K.finds(u"caulking", u"SEALANT, CONTINUOUS") == 1 and K.finds(u"flashng", u"FLASHING") == 1
assert K.finds(u"wool 50", u"MINERAL WOOL, 50mm") == 2 and K.finds(u"tile", u"DOOR") == 0
assert dict(K.habits(rows))[u"Repeats"] == u"None."
print("SEARCH PASSED")


# ---- a stand-in Excel -----------------------------------------------------------------------
class Cells(object):
    """whole: it came from Rows. Only then does Excel know the level of a fold."""
    def __init__(self, sheet, address, whole=False):
        self.sheet, self.address = sheet, address
        m = re.match(u"^([A-Z]+)?([0-9]+)(?::([A-Z]+)?([0-9]+))?$", address)
        self.col, self.row, self.last = m.group(1), int(m.group(2)), int(m.group(4) or m.group(2))
        self.thing, self.whole = self, whole

    def at(self):
        return self.sheet.rows.setdefault(self.row, {}).setdefault(self.col, {})

    def get(self, name, *_):
        if name == "Value2" and u":" in self.address:
            sheet = self.sheet

            class Block(object):
                def GetValue(self, r, c):
                    return sheet.rows.get(r, {}).get(u"ABC"[c - 1], {}).get("v")
            return Block()
        if name == "EntireRow":
            return Cells(self.sheet, u"%d:%d" % (self.row, self.row), whole=self.sheet.no_folds is False)
        if name == "OutlineLevel":
            if not self.whole:
                raise Exception("Unable to get the OutlineLevel property of the Range class")
            return self.sheet.levels.get(self.row, 1)
        return {"Value2": self.at().get("v"), "NumberFormat": self.at().get("f", u"General"),
                "HasFormula": bool(self.at().get("formula"))}[name]

    def put(self, name, value):
        if name == "OutlineLevel":
            assert self.whole
            self.sheet.levels[self.row] = value
        elif name == "NumberFormat":
            self.at()["f"] = value
        else:
            if value[:1] == u"'":
                value = value[1:]
            elif self.at().get("f") != u"@" and re.match(u"^[0-9]+$", value):
                value = float(value)                                                 # what Excel does to 05049
            if self.sheet.stubborn and self.col == u"B":
                return
            self.at()["v"] = value

    def call(self, name, *values):
        rows = self.sheet.rows
        if name == "Insert":
            for some in (rows, self.sheet.levels):
                for n in sorted(some, reverse=True):
                    if n >= self.row:
                        some[n + 1] = some.pop(n)
        elif name == "Copy":
            rows[values[0].row] = dict((c, dict(v)) for c, v in rows[self.row].items())
        elif name == "ClearContents":
            self.at().pop("v", None)


class Plain(object):
    def __init__(self, **k):
        self.k = k

    def get(self, name, *values):
        v = self.k[name]
        return v(*values) if callable(v) else v

    def put(self, name, value):
        self.k[name] = value

    def call(self, name, *values):
        return self.get(name, *values)


class Sheet(object):
    def __init__(self, rows, stubborn=False, no_folds=False, spoiled=False):
        self.rows, self.levels, self.stubborn, self.no_folds, self.spoiled = {}, {}, stubborn, no_folds, spoiled
        for n, (a, b, c) in enumerate(rows, 6):
            self.rows[n] = {u"A": {"v": a, "f": u"@"}, u"B": {"v": b}, u"C": {"v": c, "f": u"@"},
                            u"D": {"formula": True}, u"E": {"v": u"a remark"}}
            self.levels[n] = 2

    def get(self, name, *values):
        if name == "Range":
            return Cells(self, values[0])
        if name == "Rows":
            return Plain(Item=lambda n: Cells(self, u"%d:%d" % (n, n), whole=not self.no_folds))
        if name == "UsedRange":
            count = max(self.rows) - min(self.rows) + 1
            return Plain(Row=min(self.rows), Rows=Plain(Count=count), Column=1, Columns=Plain(Count=5))
        return {"ProtectContents": False, "Name": u"Keynotes"}[name]

    def save(self, log):
        """a real file, so what is read back afterwards is really read."""
        log["saved"] = True
        some = self.list()[:-1] if self.spoiled else self.list()
        X.write_tables(path, [{"name": n, "headers": [u"", u"", u""], "rows": some} for n in (u"Keynotes", u"Copy")])
        with zipfile.ZipFile(path) as z:
            parts = [(n, z.read(n)) for n in z.namelist()]
        level = dict((i, self.levels.get(n, 0)) for i, n in enumerate(sorted(self.rows), 2))
        with zipfile.ZipFile(path, "w") as z:
            for name, data in parts:
                if name.endswith("sheet1.xml"):
                    data = re.sub(u'<row r="([0-9]+)"', lambda m: u'%s outlineLevel="%d"' % (
                        m.group(0), level.get(int(m.group(1)), 0)), data.decode("utf-8")).encode("utf-8")
                z.writestr(name, data)

    def list(self):
        return [tuple(self.rows[n].get(c, {}).get("v") or u"" for c in u"ABC") for n in sorted(self.rows)]


def excel(sheet, log, read_only=False):
    class Settings(object):
        def get(self, name, *values):
            return u"Settings" if name == "Name" else log.setdefault(values[0], Plain(Value2=u"Last text file written"))
    book = Plain(ReadOnly=read_only, Saved=False, Save=lambda: sheet.save(log), Close=lambda keep: log.update(closed=keep),
                 Worksheets=Plain(Count=2, Item=lambda k: Settings() if k in (2, u"Settings") else sheet))
    app = Plain(Workbooks=Plain(Open=lambda *a: log.update(open=a) or book), Quit=lambda: log.update(quit=True))
    log["app"] = app
    return lambda kept: app


def run(sheet, wanted, **k):
    log = {}
    out = E.save(path, u"Keynotes", wanted, start=excel(sheet, log, **k), release=lambda kept: None, missing=lambda: None,
                 written=u"5-1-1")
    assert log["quit"] and log["closed"] is False and log["app"].k["AutomationSecurity"] == 3
    return out, log


LIST = [(u"1", u"SPECIFICATIONS", u""), (u"Div 05", u"METALS", u"1"), (u"05048", u"STEEL ANGLE", u"Div 05"),
        (u"05049", u"", u"Div 05"), (u"Div 06", u"WOOD", u"1"), (u"06001", u"PLYWOOD", u"Div 06")]
work = tempfile.mkdtemp()
try:
    path = os.path.join(work, u"Keynotes.xlsm")
    X.write_tables(path, [{"name": u"Keynotes", "headers": [u"", u"", u""], "rows": LIST},
                          {"name": u"Copy", "headers": [u"", u"", u""], "rows": LIST}])
    book = E.read(path)
    assert (book.sheet, len(book.rows), book.rows[0].place) == (u"Keynotes", 6, 2)
    rows = [K.Row(a, b, c) for a, b, c in LIST]
    by(rows, u"05049").text = u"=NOT A FORMULA"
    by(rows, u"05048").text = u"STEEL ANGLE, 50mm"
    by(rows, u"06001").gone = True
    rows += [K.Row(u"05050", u"GRATING", u"Div 05", new=True), K.Row(u"AHU", u"PLATE", u"Div 05", new=True),
             K.Row(u"Div 07", u"THERMAL", u"1", new=True), K.Row(u"07001", u"MEMBRANE", u"Div 07", new=True)]
    sheet = Sheet(LIST)
    out, log = run(sheet, K.changes(rows))
    assert out.conflicts == [] and log["saved"] and os.path.isfile(out.backup) and log[u"B1"].k["Value2"] == u"5-1-1"
    assert sheet.list() == [
        LIST[0], LIST[1], (u"05048", u"STEEL ANGLE, 50mm", u"Div 05"), (u"05049", u"=NOT A FORMULA", u"Div 05"),
        (u"05050", u"GRATING", u"Div 05"), (u"AHU", u"PLATE", u"Div 05"), LIST[4], (u"06001", u"", u"Div 06"),
        (u"Div 07", u"THERMAL", u"1"), (u"07001", u"MEMBRANE", u"Div 07")], sheet.list()
    assert sheet.rows[10][u"D"]["formula"] and "v" not in sheet.rows[10][u"E"] and sheet.levels[10] == 2
    assert out.lost == [] and E._folds(path, u"Keynotes")[u"05050"] == 2

    def fresh():
        X.write_tables(path, [{"name": n, "headers": [u"", u"", u""], "rows": LIST} for n in (u"Keynotes", u"Copy")])
    fresh()
    out, log = run(Sheet(LIST, no_folds=True), K.changes(rows))      # Excel won't talk about folds: the notes are kept
    assert log["saved"] and len(out.lost) == 4 and u"05050 doesn't fold with its group (Unable" in u" ".join(out.lost), out.lost
    fresh()
    first = E.read(path).rows
    try:
        run(Sheet(LIST, spoiled=True), K.changes(rows))
        raise AssertionError("no error")
    except Exception as ex:
        assert u"the backup was put back" in u"%s" % ex, ex
    assert [(r.code, r.text) for r in E.read(path).rows] == [(r.code, r.text) for r in first]
    print("EXCEL WRITE PASSED")

    # why a file can't be changed
    assert E.why_not(path) is None
    real, who = E.busy, [u""]
    E.busy = lambda _: who[0]
    for name, here, words in (
            (u"", [(1, u"Keynotes.xlsm - Excel")], u"is open in Excel on this computer. Close it there"),
            (u"Dana", [(1, u"Keynotes - Excel")], u"is open in Excel on this computer"), (u"Dana", [], u"Dana has Keynotes.xlsm open on another"),
            (u"Dana", [(1, u"Budget - Excel")], u"maybe in an Excel window"), (u"", [(1, u"Budget - Excel")], u"your Excel windows"),
            (u"", [(1, u"")], u"without a window"), (u"", [], u"Windows won't let"), (u"", None, u"Windows won't let")):
        who[0] = name
        assert words in E.why_not(path, look=lambda: here), (name, here, E.why_not(path, look=lambda: here))
    os.chmod(path, 0o444)
    assert u"marked read-only" in E.why_not(path, look=lambda: [])
    os.chmod(path, 0o644)
    E.busy = real
    # the hidden Excel we started, and only that one, is ended when it stays
    assert E._new_one([(1, u"Mine")], [(1, u"Mine"), (2, u"")]) == 2 and E._new_one(None, [(2, u"")]) is None
    assert E._new_one([], [(2, u""), (3, u"")]) is None and E._new_one([], [(2, u"Book1")]) is None
    print("WHY NOT PASSED")

    theirs = [x if x[0] != u"05048" else (u"05048", u"SOMEONE ELSE", u"Div 05") for x in LIST]
    sheet = Sheet(theirs)
    out, log = run(sheet, K.changes(rows))
    assert [c.code for c in out.conflicts] == [u"05048"] and sheet.list() == theirs and "saved" not in log and not out.backup

    def refuses(text, **k):
        try:
            run(k.pop("sheet", Sheet(LIST)), K.changes(rows), **k)
        except Exception as ex:
            assert text in u"%s" % ex, ex
        else:
            raise AssertionError(text)
    refuses(u"only open the file to read", read_only=True)
    refuses(u"did not read back", sheet=Sheet(LIST, stubborn=True))
    with open(os.path.join(work, u"~$Keynotes.xlsm"), "wb") as f:
        f.write(b"\x03Ann" + b" " * 60)
    refuses(u"Ann has Keynotes.xlsm open")
    text = os.path.join(work, u"Keynotes.txt")
    with open(text, "wb") as f:
        f.write(TEXT.encode("cp1252"))
    kept = E.back_up(text), E.back_up(text)
    E.write_text(text, K.new_text(rows))
    with open(text, "rb") as f:
        assert f.read().split(b"\r\n")[1] == b"Div 05\tMETALS\t1"
    assert kept[0] != kept[1] and not os.path.exists(text + u".new") and E.busy(text) is None
    print("CONFLICTS AND FILES PASSED")
finally:
    shutil.rmtree(work)

# ---- the test on a copy: with a save that writes a plain Excel, so the comparing is really done ------------
import poche_keynotes_try as T        # noqa: E402


def plain_save(copy, sheet, wanted, written=None):
    if E.busy(copy) is not None:
        raise E.Stop(u"open")
    out, was = E.Saved(), E.read(copy).rows
    out.backup = E.back_up(copy)
    text = K.new_text(was).change(wanted).rows()
    rest = [r for r in was if not r.text and r.code not in [c.code for c in wanted]]
    X.write_tables(copy, [{"name": n, "headers": [u"", u"", u""], "rows": [(r.code, r.text, r.under) for r in text + rest]}
                          for n in (u"Keynotes", u"Copy")])
    return out


work = tempfile.mkdtemp()
try:
    path = os.path.join(work, u"Keynotes.xlsx")
    X.write_tables(path, [{"name": n, "headers": [u"", u"", u""], "rows": LIST[:3] + LIST[4:] + [LIST[3]]}
                          for n in (u"Keynotes", u"Copy")])
    report = T.run(path, work, save=plain_save)
    assert report.good() and len(report.lines) == (16 if sys.platform == "cli" else 15), report.as_text()
    lazy = T.run(path, work + u"/b", save=lambda *a, **k: E.Saved())
    assert not lazy.good() and u"FAIL       Refused while" in lazy.as_text() and u"FAIL       A new row" in lazy.as_text()
    assert u"FAIL       It stopped: no Excel" in T.run(path, work + u"/c", save=lambda *a, **k: 1 / 0).as_text().replace(
        u"division by zero", u"no Excel").replace(u"Attempted to divide by zero.", u"no Excel")
    print("TEST ON A COPY PASSED")
finally:
    shutil.rmtree(work)

# ---- the same in IronPython, with .NET's own call by name --------------------------------------
if sys.platform == "cli":
    from System import Array, Object
    from System.Text import StringBuilder
    b = E.Com(StringBuilder(), [])
    b.call("Append", u"abc")
    b.put("Length", 2)
    assert b.get("Length") == 2 and b.thing.ToString() == u"ab"
    try:
        b.put("Length", -1)
        raise AssertionError("no error")
    except Exception as ex:
        assert u"Excel, Length: " in u"%s" % ex, ex
    print("CALL BY NAME PASSED")
else:
    sys.path.insert(0, os.path.join(HERE, "simulator"))
    import subprocess
    import in_ironpython
    if in_ironpython.console() is None:
        print("IronPython skipped: no .NET here")
    else:
        done = subprocess.run(["dotnet", in_ironpython.console(), os.path.abspath(__file__)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True)
        print("\n".join("IronPython: " + x for x in done.stdout.strip().splitlines()))
        assert done.returncode == 0
