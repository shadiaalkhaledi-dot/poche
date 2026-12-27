# -*- coding: utf-8 -*-
"""Tries the way Keynotes changes an Excel, on a copy it makes itself. The Excel you pick is only read.

    run(path, folder) -> Report        lines: [(state, what, more)], state True, False or None (not tried)
"""
import hashlib
import os
import shutil
import time
import zipfile
from xml.etree import ElementTree as ET

import poche_keynotes as K
import poche_keynotes_excel as E
import poche_xlsx as X


class Report(object):
    def __init__(self):
        self.lines, self.folder, self.seconds = [], None, 0

    def add(self, state, what, more=u""):
        self.lines.append((state, what, more))

    def good(self):
        return bool(self.lines) and all(s for s, _, _ in self.lines)

    def as_text(self):
        return u"\r\n".join([u"KEYNOTES, TEST ON A COPY", time.strftime("%Y-%m-%d %H:%M"), u"%d seconds" % self.seconds,
                             u""] + [u"%-10s %s%s" % (
                                 u"PASS" if s else u"NOT TRIED" if s is None else u"FAIL", w, u": " + m if m else u"")
                                 for s, w, m in self.lines]) + u"\r\n"


def mark(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def running():
    """how many Excels run on this computer, or None when that can't be told."""
    try:
        import clr
        clr.AddReference("System.Diagnostics.Process")               # .NET 8 keeps it in a file of its own
        from System.Diagnostics import Process
        return len(Process.GetProcessesByName("EXCEL"))
    except Exception:
        return None


def insides(path):
    """what a change to some notes must leave alone."""
    z = zipfile.ZipFile(path, "r")
    try:
        names = z.namelist()
        out = {u"macro": "xl/vbaProject.bin" in names and len(z.read("xl/vbaProject.bin")) > 0,
               u"buttons": sorted(s.get("macro").split(u"!")[-1] for n in names if n.startswith("xl/drawings/drawing")
                                  for s in ET.fromstring(z.read(n)).iter() if s.get("macro"))}
        links = dict((r.get("Id"), r.get("Target")) for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")))
        out[u"sheets"], per = [], {}
        for s in ET.fromstring(z.read("xl/workbook.xml")).findall("{%s}sheets/{%s}sheet" % (X.NS, X.NS)):
            name = X._u(s.get("name"))
            out[u"sheets"].append((name, s.get("state") or "visible"))
            target = links.get(s.get("{%s}id" % X.RNS), u"").lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            if target not in names:
                continue
            root = ET.fromstring(z.read(target))

            def count(tag, test=lambda e: True):
                return len([e for e in root.iter("{%s}%s" % (X.NS, tag)) if test(e)])
            per[name] = {u"formulas": count("f"), u"colour rules": count("cfRule"), u"folded rows": count("row", lambda e: e.get("outlineLevel")),
                         u"merged cells": count("mergeCell"), u"frozen titles": count("pane")}
        out[u"per sheet"] = per
        return out
    finally:
        z.close()


def pick_changes(rows):
    """one free code to fill, one note to change, one new row. Returns the changes, in words too."""
    parents, wanted, words = K.titles(rows), [], []
    notes = [r for r in rows if r.under and r.text and r.code not in parents]
    free = [r for r in rows if r.under and r.code and not r.text and r.code not in parents]
    if free:
        wanted.append(K.Change(K.ADDED, free[0].code, None, (u"TEST NOTE, FILLED IN BY POCHÉ", free[0].under)))
        words.append((u"A note beside the free code %s" % free[0].code, free[0].code))
    if notes:
        n = notes[-1]
        wanted.append(K.Change(K.CHANGED, n.code, (n.text, n.under), (n.text + u", TEST", n.under)))
        words.append((u"New wording for %s" % n.code, n.code))
        code = n.code + u"-TEST"
        wanted.append(K.Change(K.ADDED, code, None, (u"TEST NOTE, IN A NEW ROW", n.under)))
        words.append((u"A new row, %s" % code, code))
    return wanted, words


def run(path, home, save=E.save):
    out, began = Report(), time.time()
    out.folder = os.path.join(home, u"test %s" % time.strftime("%Y-%m-%d %H%M%S"))
    os.makedirs(out.folder)
    try:
        _run(path, out, save)
    except Exception as ex:
        out.add(False, u"It stopped", u"%s" % ex)
    out.seconds = time.time() - began
    return out


def _run(path, out, save):
    first = mark(path)
    copy = os.path.join(out.folder, os.path.basename(path))
    shutil.copyfile(path, copy)
    book = E.read(copy)
    out.add(True, u"Read the Excel", u"%d rows on the sheet %s" % (len(book.rows), book.sheet))
    before = insides(copy)
    wanted, words = pick_changes(book.rows)
    if not wanted:
        out.add(False, u"Found a note to change")
        return

    # a file someone has open must be refused
    with open(copy, "r+b") as f:
        note = os.path.join(out.folder, u"~$" + os.path.basename(copy))
        with open(note, "wb") as lock:
            lock.write(b"\x09Colleague" + b" " * 45)
        try:
            save(copy, book.sheet, wanted)
            out.add(False, u"Refused while a colleague has it open")
        except E.Stop as ex:
            out.add(True, u"Refused while a colleague has it open", u"%s" % ex)
        finally:
            os.remove(note)

    text = K.new_text([r for r in book.rows])
    after_text = text.change(wanted)
    excels = running()
    done = save(copy, book.sheet, wanted, written=K.fingerprint(after_text.text))
    out.add(True, u"Excel opened the copy, saved it and closed")
    for what in done.lost:
        out.add(False, u"Everything about the new row kept", what)
    if excels is not None:
        for _ in range(20):                                          # it takes a moment to close
            if running() <= excels:
                break
            time.sleep(0.5)
        out.add(running() <= excels, u"No hidden Excel was left running")
    out.add(bool(done.backup) and os.path.isfile(done.backup), u"Kept a backup first")
    again = E.read(copy)
    now = dict((r.code, r) for r in again.rows)
    for (what, code), change in zip(words, wanted):
        r = now.get(code)
        out.add(r is not None and (r.text, r.under) == change.now, what, r.text if r is not None else u"not there")
    touched = set(c.code for c in wanted)
    old = [(r.code, r.text, r.under) for r in book.rows if r.code not in touched]
    new = [(r.code, r.text, r.under) for r in again.rows if r.code not in touched]
    out.add(old == new, u"Every other row is the same", u"%d rows" % len(old))
    out.add([r.code for r in again.rows if r.text] == [r.code for r in after_text.rows()], u"The text file gets the same order")

    after = insides(copy)
    out.add(after[u"macro"] == before[u"macro"], u"The macro is still there", u"" if before[u"macro"] else u"this Excel had none")
    out.add(after[u"buttons"] == before[u"buttons"], u"The button still runs it", u", ".join(after[u"buttons"]))
    out.add(after[u"sheets"] == before[u"sheets"], u"The same sheets", u", ".join(n for n, _ in after[u"sheets"]))
    lost = [u"%s, %s: %d before, %d now" % (name, k, v, after[u"per sheet"].get(name, {}).get(k, 0))
            for name, had in sorted(before[u"per sheet"].items()) for k, v in sorted(had.items())
            if k != u"colour rules" and after[u"per sheet"].get(name, {}).get(k, 0) < v
            or k == u"colour rules" and v and not after[u"per sheet"].get(name, {}).get(k, 0)]
    out.add(not lost, u"Formulas, colours and folding kept", u"; ".join(lost))

    target = os.path.splitext(copy)[0] + u".txt"
    E.write_text(target, after_text)
    with open(target, "rb") as f:
        out.add(K.read_text(f.read()).conflicts(wanted) == [], u"Wrote a text file beside the copy", os.path.basename(target))
    out.add(mark(path) == first, u"The Excel you picked is untouched")
