# -*- coding: utf-8 -*-
"""The keynote Excel: read it closed, and change single cells of it through the Excel on this computer.

    read(path) -> Book                 sheet, rows with their row numbers. Reads the file itself, so Excel isn't needed
    save(path, sheet, changes, ...)    backup, open, check nobody changed those rows, write, read back, save

Excel makes the change, as if someone typed it, so the macro, the folding, the formats and the formulas stay. It is a
hidden Excel of our own. One that someone has open is never touched, so a workbook that is open anywhere is refused.

Revit 2025 runs on .NET 8, which has no Marshal.GetActiveObject and can't load Excel's interop library by name. So
every call goes by name through Type.InvokeMember, in English, which needs neither.
  https://learn.microsoft.com/office/client-developer/outlook/pia/using-late-binding-if-depending-on-multiple-versions-of-outlook
  https://learn.microsoft.com/office/vba/api/excel.application.automationsecurity   (3: no macro runs while we work)
"""
import os
import re
import shutil
import time
import zipfile
from xml.etree import ElementTree as ET

import poche_keynotes as K
import poche_xlsx as X

LETTERS = {1: u"A", 2: u"B", 3: u"C"}
NO_MACROS, SHIFT_DOWN = 3, -4121
BACKUPS = u"Keynote backups"
WAY = 2                    # raise it when the steps in save() change, so every computer tries them on a copy again


class Stop(Exception):
    """nothing was changed, and the words say why."""


# ---- read, without Excel ------------------------------------------------------------------
class Book(object):
    def __init__(self, sheet, rows, written=u"", text=u""):
        # written: fingerprint of the last text file, text: where the button in the Excel puts it
        self.sheet, self.rows, self.written, self.text = sheet, rows, written, text


def _grid(xml, shared):
    """{row number: {column: text}} of one sheet."""
    out = {}
    for row in ET.fromstring(xml).iter("{%s}row" % X.NS):
        cells = {}
        for c in row.findall("{%s}c" % X.NS):
            v, kind = c.find("{%s}v" % X.NS), c.get("t")
            if kind == "inlineStr":
                cells[X._col_index(c.get("r"))] = X._text(c.find("{%s}is" % X.NS))
            elif v is not None and v.text is not None:
                cells[X._col_index(c.get("r"))] = shared[int(v.text)] if kind == "s" else X._u(v.text)
        out[int(row.get("r"))] = cells
    return out


def _folds(path, sheet):
    """{code: level of its row's fold} from the file."""
    levels = {}
    book = read(path, levels)
    return dict((r.code, levels.get(r.place, 0)) for r in reversed(book.rows)) if book.sheet == sheet else {}


def _shared(root):
    """the texts, without the reading aids that Excel adds to some languages."""
    return [u"".join(X._u(t.text) for t in si.iter("{%s}t" % X.NS)) for si in root.findall("{%s}si" % X.NS)]


def read(path, levels=None):
    """levels: a dictionary that gets {row number: level of its fold}."""
    z = zipfile.ZipFile(path, "r")
    try:
        shared = _shared(ET.fromstring(z.read("xl/sharedStrings.xml"))) if "xl/sharedStrings.xml" in z.namelist() else []
        links = dict((r.get("Id"), r.get("Target")) for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")))
        best, written, text = None, u"", u""
        for sheet in ET.fromstring(z.read("xl/workbook.xml")).findall("{%s}sheets/{%s}sheet" % (X.NS, X.NS)):
            target = links.get(sheet.get("{%s}id" % X.RNS), u"").lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            if target not in z.namelist():
                continue
            name, grid = X._u(sheet.get("name")), _grid(z.read(target), shared)
            if name == u"Settings":
                written, text = grid.get(1, {}).get(1, u""), grid.get(2, {}).get(1, u"")
            if sheet.get("state") in ("hidden", "veryHidden"):
                continue
            rows = K.listed([K.Row(c.get(0), c.get(1), c.get(2), n) for n, c in sorted(grid.items())])
            codes = set(r.code for r in rows)
            score = len([r for r in rows if r.under and r.under in codes])
            if score and (best is None or score > best[0]):          # the first of two equal ones: the list itself
                best = score, name, rows
                if levels is not None:
                    levels.clear()
                    levels.update((int(row.get("r")), int(row.get("outlineLevel") or 0))
                                  for row in ET.fromstring(z.read(target)).iter("{%s}row" % X.NS))
    finally:
        z.close()
    if best is None:
        raise Stop(u"No sheet in this Excel has a code, a note and the title it belongs to in its first three columns.")
    return Book(best[1], best[2], written, text)


# ---- Excel, by name -----------------------------------------------------------------------
class Com(object):
    """one of Excel's objects. get, put and call take the names in Excel's own reference."""
    def __init__(self, thing, kept):
        self.thing, self.kept = thing, kept
        kept.append(thing)

    def _do(self, name, how, values):
        from System import Array, Object
        from System.Globalization import CultureInfo
        from System.Reflection import BindingFlags, TargetInvocationException
        from System.Runtime.InteropServices import Marshal
        for turn in range(40):
            try:
                out = Object.GetType(self.thing).InvokeMember(
                    name, getattr(BindingFlags, how), None, self.thing, Array[Object](list(values)), None,
                    CultureInfo("en-US"), None)
                return Com(out, self.kept) if out is not None and Marshal.IsComObject(out) else out
            except TargetInvocationException as ex:
                inner = ex.InnerException or ex
                if turn < 39 and inner.HResult & 0xFFFFFFFF in (0x80010001, 0x8001010A):   # busy: ask again
                    time.sleep(0.25)
                    continue
                raise Exception(u"Excel, %s: %s" % (name, inner.Message))

    def get(self, name, *values):
        return self._do(name, "GetProperty", values)

    def put(self, name, value):
        self._do(name, "SetProperty", (value,))

    def call(self, name, *values):
        return self._do(name, "InvokeMethod", values)


def start_excel(kept):
    from System import Activator, Type
    kind = Type.GetTypeFromProgID("Excel.Application")
    if kind is None:
        raise Stop(u"Excel isn't installed on this computer, so Poché can't change the Excel file.")
    return Com(Activator.CreateInstance(kind), kept)


def _nothing():
    from System import Type
    return Type.Missing


def let_go(kept):
    """gives every object back, or the hidden Excel would stay open."""
    from System import GC
    from System.Runtime.InteropServices import Marshal
    for thing in reversed(kept):
        try:
            if Marshal.IsComObject(thing):
                Marshal.FinalReleaseComObject(thing)
        except Exception:
            continue
    del kept[:]
    GC.Collect()
    GC.WaitForPendingFinalizers()


def _new_one(before, after):
    """the process id of the Excel we just started, or None when it isn't certain which one that is."""
    new = [i for i, title in after or [] if not title and i not in [b for b, _ in before or []]]
    return new[0] if before is not None and len(new) == 1 else None


def _make_sure(ours, wait=10):
    """our own hidden Excel must be gone, or it would keep the file. One that a person sees is never ended."""
    if ours is None:
        return
    for _ in range(wait * 4):
        if ours not in [i for i, _ in excels() or []]:
            return
        time.sleep(0.25)
    if (ours, u"") in (excels() or []):
        try:
            from System.Diagnostics import Process
            Process.GetProcessById(ours).Kill()
        except Exception:
            return


# ---- files ----------------------------------------------------------------------------------
def busy(path):
    """None when nobody has the file open, else who does as far as Excel says: a name, or an empty text."""
    try:
        with open(path, "r+b"):
            pass
        locked = False
    except (IOError, OSError):
        locked = True
    note = os.path.join(os.path.dirname(path), u"~$" + os.path.basename(path))
    if not locked and not os.path.isfile(note):
        return None
    try:
        with open(note, "rb") as f:
            data = bytearray(f.read(55))
        name = bytes(data[1:1 + data[0]]).decode("cp1252").strip()
    except Exception:
        name = u""
    return name if locked or name else None


def excels():
    """[(process id, window title)] of every Excel on this computer, an empty title for one without a window. None when
    that can't be told."""
    try:
        import clr
        clr.AddReference("System.Diagnostics.Process")               # .NET 8 keeps it in a file of its own
        from System.Diagnostics import Process
        return [(p.Id, u"%s" % (p.MainWindowTitle or u"")) for p in Process.GetProcessesByName("EXCEL")]
    except Exception:
        return None


def from_web(path):
    """True when Windows still marks the file as a download."""
    try:
        with open(path + u":Zone.Identifier", "rb") as f:
            return len(f.read(20)) > 0
    except Exception:
        return False


def why_not(path, look=excels):
    """None when the file can be changed, else the reason in words, and what to do."""
    who = busy(path)
    if who is None:
        return None
    name, stem = os.path.basename(path), os.path.splitext(os.path.basename(path))[0].lower()
    if os.path.isfile(path) and not os.stat(path).st_mode & 0o200:
        return (u"%s is marked read-only. In File Explorer, right-click it, choose Properties, untick Read-only and "
                u"press OK. Then save again." % name)
    note = os.path.isfile(os.path.join(os.path.dirname(path), u"~$" + os.path.basename(path)))
    here = look()
    titled = [t for _, t in here or [] if t]
    if [t for t in titled if stem in t.lower()]:
        return u"%s is open in Excel on this computer. Close it there, then save again." % name
    if who:
        return (u"%s has %s open%s. Save again when it is closed." % (
            who, name, u", maybe in an Excel window on this computer" if titled else u" on another computer" if here == [] else u""))
    if titled:
        return (u"%s is in use, and Excel is running on this computer. Look through your Excel windows and close this file. "
                u"If it isn't there, someone else has it open." % name)
    if here:
        return (u"%s is in use, and an Excel without a window is running on this computer. It may hold the file. Restart "
                u"the computer, or end Microsoft Excel in Task Manager, then save again." % name)
    if note:
        return u"Someone else has %s open. Save again when it is closed." % name
    return (u"Windows won't let Poch\u00e9 change %s. Another program may be using it, such as OneDrive, or you may only "
            u"be allowed to read this folder." % name)


def back_up(path):
    """a copy in the folder beside the file. Returns where."""
    folder = os.path.join(os.path.dirname(path), BACKUPS)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    name, kind = os.path.splitext(os.path.basename(path))
    stamp, n = time.strftime("%Y-%m-%d %H-%M-%S"), 1
    to = os.path.join(folder, u"%s %s%s" % (name, stamp, kind))
    while os.path.exists(to):
        n += 1
        to = os.path.join(folder, u"%s %s (%d)%s" % (name, stamp, n, kind))
    shutil.copyfile(path, to)
    return to


def write_text(path, text_file):
    """beside the old file first and read back, so a failure never leaves half a file."""
    draft, data = path + u".new", text_file.data()
    with open(draft, "wb") as f:
        f.write(data)
    with open(draft, "rb") as f:
        if f.read() != data:
            raise Exception(u"the new text file did not read back the same")
    shutil.copyfile(draft, path)
    os.remove(draft)


# ---- change the Excel -------------------------------------------------------------------------
def _value(v):
    if v is None:
        return u""
    if isinstance(v, bool):
        return u"TRUE" if v else u"FALSE"
    if isinstance(v, float):
        return u"%d" % v if v == int(v) else u"%s" % v
    return u"#ERROR" if isinstance(v, int) else u"%s" % v              # Excel hands an error over as a whole number


def _rows(sheet):
    used = sheet.get("UsedRange")
    last = used.get("Row") + used.get("Rows").get("Count") - 1
    cells = sheet.get("Range", u"A1:C%d" % max(last, 2)).get("Value2")
    return K.listed([K.Row(*([_value(cells.GetValue(r, c)) for c in (1, 2, 3)] + [r])) for r in range(1, max(last, 2) + 1)])


def _put(sheet, row, column, text):
    cell = sheet.get("Range", u"%s%d" % (LETTERS[column], row))
    if text == u"":
        cell.call("ClearContents")
        return
    if cell.get("NumberFormat") != u"@":
        if column != 2:
            cell.put("NumberFormat", u"@")                           # or 05049 would lose its zero
        elif text[0] in u"=+-@'" or re.match(u"^[0-9./: -]+%?$", text):
            text = u"'" + text                                       # or Excel would read a formula, a number or a date
    cell.put("Value2", text)


def _row(sheet, row):
    """a whole row. Excel gives the level of a fold only for Rows(5): for Range("5:5") it answered with an error
    (first run in Revit, 26 Dec 2026)."""
    return sheet.get("Rows").get("Item", row)


def _entire_row(sheet, row):
    return sheet.get("Range", u"A%d" % row).get("EntireRow")


def _insert(sheet, after, values, like, said):
    """a new row that looks like the note in row like, with its formulas. said: gets what Excel complained about."""
    row = after + 1
    sheet.get("Range", u"%d:%d" % (row, row)).call("Insert", SHIFT_DOWN)
    like = like + 1 if like >= row else like
    sheet.get("Range", u"%d:%d" % (like, like)).call("Copy", sheet.get("Range", u"%d:%d" % (row, row)).thing)
    for whole in (_row, _entire_row):
        try:
            level = whole(sheet, like).get("OutlineLevel")
            if whole(sheet, row).get("OutlineLevel") != level:
                whole(sheet, row).put("OutlineLevel", level)
            break
        except Exception as ex:                                      # the note counts more than its fold. save() looks
            said.append(u"%s" % ex)                                  # in the file whether the row folds
    used = sheet.get("UsedRange")
    for column in range(4, used.get("Column") + used.get("Columns").get("Count")):
        cell = sheet.get("Range", u"%s%d" % (X.col_letter(column - 1), row))
        if not cell.get("HasFormula"):
            cell.call("ClearContents")                               # a remark beside the other note isn't ours to copy
    for column, text in enumerate(values, 1):
        _put(sheet, row, column, text)


class Saved(object):
    """what happened: conflicts (then nothing was written), the backup, the rows as they are in the Excel now, and what
    the change could not keep."""
    def __init__(self):
        self.conflicts, self.backup, self.rows, self.lost = [], None, [], []


def save(path, sheet, changes, written=None, start=start_excel, release=let_go, missing=_nothing):
    """puts the changes in the Excel. written: the fingerprint of the text file, when that is written right after,
    or what works it out from the rows as they are now."""
    reason = why_not(path)
    if reason:
        raise Stop(reason)
    before = excels()
    out, kept, app, book, saved, twins, said = Saved(), [], None, None, False, [], []
    ours = None
    try:
        app = start(kept)
        ours = _new_one(before, excels())
        app.put("Visible", False)
        app.put("DisplayAlerts", False)
        app.put("EnableEvents", False)
        app.put("AutomationSecurity", NO_MACROS)
        no = missing()
        # file, links, read only, format, password, write password, ignore "read only recommended", ..., tell me later
        book = app.get("Workbooks").call("Open", path, 0, False, no, u"", u"", True, no, no, no, False)
        if book.get("ReadOnly"):
            raise Stop(why_not(path) or (
                u"Windows marks this Excel as a download, so it only opens to read. Right-click the file, choose Properties, "
                u"tick Unblock and press OK. Then save again." if from_web(path) else
                u"Excel could only open the file to read. Someone else may have it open."))
        tab = book.get("Worksheets").get("Item", sheet)
        if tab.get("ProtectContents"):
            raise Stop(u"The sheet %s is protected, so nothing was changed." % sheet)
        rows = _rows(tab)
        plan = K.plan(rows, changes)
        out.conflicts, out.rows = plan.conflicts, rows
        if plan.conflicts:
            return out
        out.backup = back_up(path)
        for row, column, text in plan.sets:
            _put(tab, row, column, text)
        parents = K.titles(rows)
        notes = [(r.place, r.code) for r in rows if r.under and r.code not in parents]
        for after, values in plan.inserts:
            near, code = min(notes, key=lambda n: abs(n[0] - after)) if notes else (after, None)
            _insert(tab, after, values, near, said)
            twins.append((values[0], code))
            notes = [(n + 1 if n > after else n, c) for n, c in notes]
        out.rows = _rows(tab)
        wrong = _missed(out.rows, changes)
        if wrong or len([r for r in out.rows if r.text]) != _expected(rows, changes):
            raise Exception(u"the Excel did not read back as it should%s, so it was not saved"
                            % (u" (%s)" % wrong if wrong else u""))
        if written:
            _remember(book, written(out.rows) if callable(written) else written)
        book.call("Save")                                            # it raises an error when it can't
        saved = True
    finally:
        for thing, name, values in ((book, "Close", (False,)), (app, "Quit", ())):
            try:
                if thing is not None:
                    thing.call(name, *values)
            except Exception:
                continue
        book = app = tab = None
        release(kept)
        _make_sure(ours)
    if saved:
        _check_file(path, sheet, changes, out)
        fold = _folds(path, sheet)
        for new, like in twins:
            if like is not None and fold.get(new, 0) != fold.get(like, 0):
                out.lost.append(u"%s doesn't fold with its group%s" % (new, u" (%s)" % said[0] if said else u""))
    return out


def _check_file(path, sheet, changes, out):
    """reads the saved file itself. Excel's own Saved says no as soon as a formula works itself out again."""
    try:
        book = read(path)
        good = book.sheet == sheet and [r.code for r in book.rows] == [r.code for r in out.rows] and \
            _missed(book.rows, changes) is None
    except Exception:
        good = False
    if not good:
        shutil.copyfile(out.backup, path)
        raise Exception(u"the saved Excel did not read back as it should, so the backup was put back")


def _missed(rows, changes):
    now = dict((r.code, r) for r in reversed(rows))
    for c in changes:
        there = now.get(c.code)
        theirs = (there.text, there.under) if there is not None and there.text else None
        if theirs != c.now:
            return c.code
    return None


def _expected(rows, changes):
    return len([r for r in rows if r.text]) + len([c for c in changes if c.kind == K.ADDED]) \
        - len([c for c in changes if c.kind == K.REMOVED])


def _remember(book, written):
    """the button in our own Excel compares this to tell whether someone else changed the text file."""
    sheets = book.get("Worksheets")
    names = [sheets.get("Item", i).get("Name") for i in range(1, sheets.get("Count") + 1)]
    if u"Settings" not in names:
        return
    tab = sheets.get("Item", u"Settings")
    if tab.get("Range", u"A1").get("Value2") == u"Last text file written":
        tab.get("Range", u"B1").put("NumberFormat", u"@")
        tab.get("Range", u"B1").put("Value2", written)
        tab.get("Range", u"B3").put("Value2", time.strftime("%Y-%m-%d %H:%M"))
