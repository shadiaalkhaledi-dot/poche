# -*- coding: utf-8 -*-
"""One project's keynote files: the text file Revit reads, and the Excel that writes it when there is one.

    Project(text, excel)       reads both. rows() is the list to work on, extra(desk) what the text file misses
    Project.save(desk, ...)    -> Saved, with conflicts (then nothing was written) or what was done, in words

The Excel is the master when there is one. The text file follows it, line by line, so lines nobody changed stay as
they were. Runs on IronPython 2.7 and CPython 3, without Revit.
"""
import os

import poche_keynotes as K
import poche_keynotes_excel as E

MANY = 60                                             # more changes than this: write the whole list, as the button does


class Saved(object):
    def __init__(self):
        self.conflicts, self.said, self.wrote_text, self.problem = [], [], False, None
        self.kept = []                                               # the backups, said after what was saved


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


class Project(object):
    def __init__(self, text=None, excel=None):
        self.excel, self.book = excel or None, None
        if self.excel:
            self.book = E.read(self.excel)
            if not text:
                text = os.path.expandvars(self.book.text) if self.book.text else os.path.splitext(self.excel)[0] + u".txt"
        self.text = text
        self.read_text()
        if not self.excel and not self.rows():
            raise E.Stop(u"This text file has no keynotes that Poch\u00e9 can read: a code, a note and the title it belongs to, "
                         u"with a tab between them.")

    def read_text(self):
        """the text file as it is now. True when it changed since the last time."""
        before = getattr(self, "seen", None)
        self.seen = _bytes(self.text) if os.path.isfile(self.text) else b""
        self.file = K.read_text(self.seen)
        return before is not None and before != self.seen

    @property
    def target(self):
        return u"Excel" if self.excel else u"text file"

    def rows(self):
        """fresh rows, as the files say."""
        return [K.Row(r.code, r.text, r.under, r.place) for r in (self.book.rows if self.excel else self.file.rows())]

    def extra(self, desk):
        """what the text file misses besides the changes in the window, because the Excel is newer."""
        if not self.excel:
            return []
        mine = set(c.code for c in desk.changes())
        return [c for c in K.differences(self.file.rows(), self.book.rows) if c.code not in mine]

    def _text_for(self, rows):
        if not self.seen:
            return K.new_text(rows)
        need = K.differences(self.file.rows(), rows)
        return self.file.change(need) if len(need) <= MANY else K.new_text(rows)

    def about(self):
        """one or two lines on where the notes come from, for the top of the window."""
        name = os.path.basename
        if self.excel:
            who = E.busy(self.excel)
            line = u"%s, which writes %s." % (name(self.excel), name(self.text))
            if who is not None:
                line += u" %s has the Excel open, so you can read now and save when it is closed." % (who or u"Someone")
            return line
        return u"%s. There is no Excel, so changes go to the text file." % name(self.text)

    def save(self, desk, publish, write=E.save):
        """publish: also the text file, for an Excel. Raises E.Stop when nothing was changed."""
        out, wanted = Saved(), desk.changes()
        if self.excel:
            self._save_excel(out, wanted, publish, write)
        else:
            self._save_text(out, wanted)
        return out

    def _save_excel(self, out, wanted, publish, write):
        if publish and self.read_text():
            raise E.Stop(u"Someone changed the text file while this window was open. Look at what will change once more.")
        made = {}

        def fingerprint(rows):
            made[u"text"] = self._text_for(rows)
            return K.fingerprint(made[u"text"].text)
        rows = None
        if wanted:
            done = write(self.excel, self.book.sheet, wanted, written=fingerprint if publish else None)
            if done.conflicts:
                out.conflicts, self.book.rows = done.conflicts, done.rows
                return
            rows = done.rows
            out.said.append(u"%d note%s saved in your Excel: %s" % (
                len(wanted), u"" if len(wanted) == 1 else u"s", self.excel))
            out.kept.append(done.backup)
            out.said += done.lost
        if publish:
            try:
                self._write(out, made.get(u"text") or self._text_for(rows or E.read(self.excel).rows))
            except Exception as ex:
                out.problem = u"The text file could not be written: %s" % ex
                if not wanted:
                    raise

    def _save_text(self, out, wanted):
        self.read_text()
        out.conflicts = self.file.conflicts(wanted)
        if out.conflicts:
            return
        self._write(out, self.file.change(wanted))
        out.said.insert(0, u"%d note%s saved" % (len(wanted), u"" if len(wanted) == 1 else u"s"))

    def _write(self, out, new):
        try:
            data = new.data()
        except UnicodeError:
            raise E.Stop(u"A note has a character this text file can't hold, so the text file stays as it was.")
        if data == self.seen:
            out.said.append(u"The text file was right already")
        else:
            if self.seen:
                out.kept.append(E.back_up(self.text))
            E.write_text(self.text, new)
            out.said.append(u"Text file saved: %s" % self.text)
        self.seen, self.file, out.wrote_text = data, new, True
