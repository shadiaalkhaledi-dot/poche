# -*- coding: utf-8 -*-
"""What the Keynotes window knows and does, without a window, Revit or Excel.

    Desk(rows, uses, bank, page, speller)    the list, the filters, the note that is open, undo, what will change
    Memory(path)                       which Excel belongs to which model, on this computer
    beside(text)                       the Excel that most likely writes this text file
    page_notes(folders), bank_notes(folders)    notes saved from the keynotes page, and the bank

uses: {code: [tag]}, and a tag is [(kind of view, sheet number or empty)]: a legend can be on many sheets. Runs on IronPython 2.7 and CPython 3.
"""
import glob
import io
import json
import os
import re

import poche_keynotes as K

ALL, FIX, SPELL, CHANGED, PAGE = u"all", u"fix", u"spell", u"changed", u"page"
ANY, USED, UNUSED = u"Any", u"Used", u"Not used"


def natural(text):
    """202 before 1001, and TL2 before TL10."""
    return [(0, int(x), u"") if x.isdigit() else (1, 0, x) for x in re.findall(u"[0-9]+|[^0-9]+", text.upper())]


SHORT = {u"SPECIFICATIONS": u"Specs", u"SHEET NOTES": u"Drawings", u"FINISHES": u"Materials"}


def section_name(row):
    """what a section is called in the window."""
    return SHORT.get(row.text.upper(), row.text if row.text != row.text.upper() else row.text[:1] + row.text[1:].lower())


class Line(object):
    """one line on the screen. The window reads these names, so they are plain texts."""
    def __init__(self, kind, code=u"", text=u"", state=u"", mark=u"", key=None):
        self.Kind, self.Code, self.Text, self.State, self.Mark, self.key = kind, code, text, state, mark, key


class Desk(object):
    def __init__(self, rows, uses=None, bank=(), page=(), speller=None):
        self.speller = speller
        if speller:
            speller.learn(r.text for r in rows)
        have = set(r.text.upper() for r in rows)
        self.rows, self.uses, self.bank = rows, uses or {}, list(bank)
        self.page = [n for n in page if n[u"text"].upper() not in have]          # not the ones added before
        self.group, self.search, self.view, self.sheet, self.used, self.show = u"", u"", ANY, ANY, ANY, ALL
        self.open, self._undo, self._typing = None, [], None
        self.look()

    def look(self):
        """works the faults out again."""
        self.faults, found = {}, K.faults(self.rows, speller=self.speller)
        for i in found:
            self.faults[self.rows[i]] = found[i]

    # ---- titles ----
    def titles(self):
        """[(depth, row)] in the order of the list."""
        parents, by, out = K.titles(self.rows), {}, []
        for r in self.rows:
            if r.text and not r.gone:
                by.setdefault(r.code, r)
        for r in self.rows:
            if by.get(r.code) is r and r.code in parents:
                depth, up, seen = 0, r.under, set()
                while up in by and up not in seen:
                    seen.add(up)
                    depth, up = depth + 1, by[up].under
                out.append((depth, r))
        return out

    def groups(self):
        """the titles a note can go under: not the ones that only hold other titles."""
        parents = K.titles(self.rows)
        holds = set(r.under for r in self.rows if r.code in parents and r.under and not r.gone)
        plain = set(r.under for r in self.rows if r.code not in parents and not r.gone)
        return [r for _, r in self.titles() if r.code not in holds or r.code in plain]

    def sections(self):
        """the first step of a new note: the titles that hold other titles. Empty when this project has none."""
        parents = K.titles(self.rows)
        holds = set(r.under for r in self.rows if r.code in parents and r.under and not r.gone)
        return [r for depth, r in self.titles() if not depth and r.code in holds]

    def section_of(self, row):
        """the section a note is in, or None."""
        for s in self.sections():
            if row.under in self.family(s.code):
                return s
        return None

    def groups_in(self, section):
        """the second step: the titles of one section. Without a section, the ones that are in none."""
        if section is not None:
            family = self.family(section.code)
            return [g for g in self.groups() if g.code in family]
        inside = set()
        for s in self.sections():
            inside |= self.family(s.code)
        return [g for g in self.groups() if g.code not in inside]

    def family(self, code):
        """the title and every title under it."""
        out, more = set([code]), True
        while more:
            more = set(r.code for _, r in self.titles() if r.under in out) - out
            out |= more
        return out

    # ---- what shows ----
    def notes(self):
        parents = K.titles(self.rows)
        return [r for r in self.rows if r.code not in parents and (r.text or r.gone or r.was is None or r is self.open)]

    def views(self):
        return [ANY] + sorted(set(v for u in self.uses.values() for tag in u for v, _ in tag if v))

    def sheets(self):
        return [ANY] + sorted(set(s for u in self.uses.values() for tag in u for _, s in tag if s), key=natural)

    def filtered(self):
        return bool(self.group or self.search.strip() or self.show != ALL or
                    [x for x in (self.view, self.sheet, self.used) if x != ANY])

    def clear(self):
        self.group, self.search, self.view, self.sheet, self.used, self.show = u"", u"", ANY, ANY, ANY, ALL

    def shown(self):
        """[(title row, [note rows])], and how many were found only by meaning or a slip in typing."""
        family, soft, by = self.family(self.group) if self.group else None, 0, {}
        names = dict((r.code, r.text) for _, r in self.titles())
        for r in self.notes():
            uses = self.uses.get(r.code, ())
            if family is not None and r.under not in family:
                continue
            if self.show == FIX and r not in self.faults or self.show == CHANGED and not r.change() or (
                    self.show == SPELL and not self.misspelled(r)):
                continue
            if self.used != ANY and bool(uses) != (self.used == USED):
                continue
            if (self.view, self.sheet) != (ANY, ANY) and not [
                    1 for tag in uses for v, s in tag if self.view in (ANY, v) and self.sheet in (ANY, s)]:
                continue
            if self.search.strip():
                hit = K.finds(self.search, u"%s %s %s" % (r.code, r.text, names.get(r.under, u"")))
                if not hit:
                    continue
                soft += hit == 1
            by.setdefault(r.under, []).append(r)
        out = [(t, by.pop(t.code)) for _, t in self.titles() if t.code in by]
        return out + [(None, by[code]) for code in sorted(by)], soft

    def lines(self):
        """the list as it shows: a line for each title, then its notes."""
        out = []
        if self.show == PAGE:
            return [Line(u"page", u"", n[u"text"], u"add", u"", i) for i, n in enumerate(self.page)]
        for title, rows in self.shown()[0]:
            out.append(Line(u"head", u"", u"%s   %s" % (title.code, title.text) if title else u"Under no title"))
            out += [self.line(r) for r in rows]
        return out

    def line(self, r, into=None):
        """how a note shows. into: the line that is already on the screen."""
        change, faults = r.change(), self.faults.get(r, ())
        tags = len(self.uses.get(r.code, ()))
        if r.gone:
            state, mark = u"removed", u"gone"
        elif change:
            state, mark = u"new" if change.kind == K.ADDED else u"changed", u"changed"
        elif not r.text:
            state, mark = u"empty", u""
        else:
            state, mark = u"%d tag%s" % (tags, u"" if tags == 1 else u"s") if tags else u"not used", u"ok" if tags else u""
        if faults and not r.gone:
            stop = [f for f in faults if f.level == K.STOP]
            state, mark = (u"must fix", u"stop") if stop else (state if change else u"check", u"check")
        into = into or Line(u"note", key=r)
        into.Code, into.Text, into.State, into.Mark = r.code, r.text or u"No text yet", state, mark
        return into

    def side(self):
        """All notes, then the titles, with how many notes each holds."""
        notes = [r for r in self.notes() if not r.gone and r.text]
        out = [Line(u"sec", u"", u"All notes", u"%d" % len(notes), key=u"")]
        for depth, t in self.titles():
            family = self.family(t.code)
            out.append(Line(u"grp" if depth else u"sec", t.code, u"%s   %s" % (t.code, t.text) if depth else section_name(t),
                            u"%d" % len([r for r in notes if r.under in family]), key=t.code))
        return out

    def misspelled(self, r):
        return [f for f in self.faults.get(r, ()) if f.word]

    def to_spell(self):
        return len([r for r in self.notes() if self.misspelled(r)])

    def know(self, word):
        """this word is right, in every project from now on."""
        self.speller.know(word)
        self.look()

    def to_fix(self):
        return len([r for r in self.notes() if r in self.faults])

    # ---- change ----
    def changes(self):
        return K.changes(self.rows)

    def _keep(self):
        self._undo = (self._undo + [(list(self.rows), [(r.code, r.text, r.under, r.gone) for r in self.rows],
                                     list(self.page), self.open)])[-60:]

    def undo(self):
        if self._undo:
            rows, was, self.page, self.open = self._undo.pop()
            self.rows, self._typing = rows, None
            for r, (code, text, under, gone) in zip(rows, was):
                r.code, r.text, r.under, r.gone = code, text, under, gone
            self.look()

    def can_undo(self):
        return bool(self._undo)

    def pick(self, row):
        """opens a note. A new one that stayed empty goes away."""
        left = self.open
        self.open, self._typing = row, None
        if left is not None and left is not row and left.was is None and not left.text and left in self.rows:
            self.rows = [r for r in self.rows if r is not left]
            self.look()

    def write(self, text):
        """the note as it is typed. One undo takes a whole stretch of typing back."""
        r, text = self.open, K.clean(re.sub(u"[\\t\\r\\n]+", u" ", text))
        if r is None or r.text == text:
            return
        if self._typing is not r:
            self._keep()
            self._typing = r
        r.text = text
        self.look()

    def new(self, group=None, text=u""):
        """a new note in the title that is open, with the next free code. None without any title."""
        groups = self.groups()
        if not groups:
            return None
        near = self.open.under if self.open is not None else u""
        for code in (group, self.group, near):
            if code in [g.code for g in groups]:
                break
        else:
            inside = [g for g in groups if g.code in self.family(self.group)] if self.group else groups
            code = (inside or groups)[0].code
        self.pick(None)
        self._keep()
        self._place(code, text)
        return self.open

    def _place(self, group, text, code=None):
        code = code or K.free_code(self.rows, group)
        free = [r for r in self.rows if r.code == code and not r.text and r.under == group]
        if free:
            row = free[0]
            row.gone = False
        else:
            row = K.Row(code, u"", group, new=True)
            last = K.last_of(self.rows, group)
            self.rows = self.rows[:last + 1] + [row] + self.rows[last + 1:]
        row.text, row.under = K.clean(text), group
        self.open, self._typing = row, None
        self.look()

    def is_new(self, row):
        return row.was is None or not row.was[0]

    def move(self, group):
        """under another title. A new note gets that title's next code, any other keeps its own: tags hold it."""
        r = self.open
        if r is None or r.under == group or not group:
            return
        self._keep()
        self._typing = None
        if self.is_new(r):
            text = r.text
            self._lift(r)
            self._place(group, text)
        else:
            r.under = group
            self.look()

    def _lift(self, r):
        """takes a new note off its row, which goes away or waits for a note again."""
        if r.was is None:
            self.rows = [x for x in self.rows if x is not r]
        else:
            r.text, r.under = r.was

    def recode(self, typed):
        """the third step: a code of their own for a new note, kept as typed. Returns what to say about it, and a code to offer.
        A note keeps the code it had when the typed one is taken."""
        r = self.open
        text, group, before = r.text, r.under, r.code
        if self._typing != u"code":
            self._keep()
        self._lift(r)
        code, said, offer = K.own_code(self.rows, group, typed)
        self._place(group, text, code or before)
        self._typing = u"code"
        return said if code else u"%s This note still has %s." % (said, before), offer

    def fix(self, fault):
        self._keep()
        self._typing = None
        self.open.text = fault.fix
        self.look()

    def use(self, text):
        """another note's wording."""
        self._typing = None
        self.write(text)
        self._typing = None

    def remove(self):
        """takes the open note out, or brings it back."""
        r = self.open
        self._keep()
        self._typing = None
        if r.was is None:
            self.rows, self.open = [x for x in self.rows if x is not r], None
        elif not r.was[0]:
            r.text, r.under = r.was
            self.open = None
        else:
            r.gone = not r.gone
        self.look()

    def add_page(self, i):
        """a note from the keynotes page, under the title that fits its division or series."""
        n = self.page[i]
        want = n.get(u"group")
        group = [g.code for g in self.groups() if want and (g.code == want or want in re.findall(u"[0-9]+", g.code))]
        self.new(group[0] if group else None, n[u"text"])
        if self.open is not None and n.get(u"prefix"):
            self._typing = u"code"                                   # one undo takes both back
            _, offer = self.recode(n[u"prefix"])
            if self.open.code.upper() != n[u"prefix"].upper() and offer:
                self.recode(offer)                                   # AHU is taken, so AHU1
            self._typing = None
        self.page = [x for j, x in enumerate(self.page) if j != i]

    def nearest(self):
        """[(in words, note, row or None)] for the note that is open."""
        r = self.open
        if r is None or not r.text or r.gone:
            return []
        parents = K.titles(self.rows)
        pool = [(x, x.text) for x in self.rows if x is not r and x.text and not x.gone and x.code not in parents]
        have = set(t.upper() for _, t in pool)
        pool += [(None, t) for t in self.bank if t.upper() not in have and t.upper() != r.text.upper()]
        return [(u"%s, %s" % (say, u"in this project as %s" % row.code if row is not None else u"in the bank"), text, row)
                for _, say, row, text in K.closest(r.text, pool)]

    def where(self, row, most=6):
        """where the model shows it, in words."""
        uses = self.uses.get(row.code, ())
        if not uses:
            return u"No tag in this model uses it."
        places = sorted(set((s, v) for tag in uses for v, s in tag if s), key=lambda p: natural(p[0]))
        words = u"%d tag%s" % (len(uses), u"" if len(uses) == 1 else u"s")
        if not places:
            return words + u", none on a sheet."
        return u"%s, on %s%s." % (words, u", ".join(u"%s (%s)" % (s, v.lower()) if v else s for s, v in places[:most]),
                                  u" and %d more" % (len(places) - most) if len(places) > most else u"")

    # ---- save ----
    def stopped(self):
        """codes of changed notes that can't be written like this. A code that is used twice names no single row."""
        count = {}
        for r in self.rows:
            if r.text and r.code:
                count[r.code] = count.get(r.code, 0) + 1
        out = []
        for r in self.rows:
            if r.change() and count.get(r.code, 0) > 1:
                out.append(u"%s (used twice, so give one of them another code in the file itself)" % r.code)
            elif r.change() and not r.gone and [f for f in self.faults.get(r, ()) if f.level == K.STOP]:
                out.append(r.code or u"a note without a code")
        return out

    def settle(self, conflict, mine):
        """someone else changed the same note: keep theirs, or write ours over it."""
        mark = [r for r in self.rows if r.code == conflict.code and r.change()][0]
        if mine:
            if conflict.theirs is None and mark.gone:
                self.rows = [r for r in self.rows if r is not mark]
            mark.was = conflict.theirs or ((u"", mark.under) if mark.was is not None else None)
        elif conflict.theirs is None:
            self.rows = [r for r in self.rows if r is not mark]
        else:
            mark.text, mark.under = mark.was = conflict.theirs
            mark.gone = False
        if self.open not in self.rows:
            self.open = None
        self._undo = []
        self.look()


# ---- files ------------------------------------------------------------------------------
class Memory(object):
    """{model: {"excel": path, "text": path}} and what was tried on this computer, in a small file."""
    def __init__(self, path):
        self.path, self.data = path, {}
        try:
            with io.open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (IOError, OSError, ValueError):
            pass

    def get(self, model):
        return self.data.get(u"models", {}).get(model, {})

    def keep(self, model, **what):
        self.data.setdefault(u"models", {}).setdefault(model, {}).update(what)
        self._save()

    def tried(self, stamp=None):
        """the version of the way of writing that passed its test on a copy. With a stamp: remembers it."""
        if stamp is not None:
            self.data[u"tried"] = stamp
            self._save()
        return self.data.get(u"tried")

    def _save(self):
        if not os.path.isdir(os.path.dirname(self.path)):
            os.makedirs(os.path.dirname(self.path))
        with io.open(self.path, "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps(self.data, indent=1, sort_keys=True))


def beside(text):
    """the Excel next to the text file: the one with the same name, else the only one with "keynote" in its name."""
    folder, name = os.path.split(text)
    try:
        books = [f for f in sorted(os.listdir(folder)) if re.search(u"(?i)\\.xls[mx]$", f) and not f.startswith(u"~$")]
    except (IOError, OSError):
        return None
    same = [f for f in books if os.path.splitext(f)[0].lower() == os.path.splitext(name)[0].lower()]
    keynote = [f for f in books if u"keynote" in f.lower()]
    pick = same[0] if same else keynote[0] if len(keynote) == 1 else None
    return os.path.join(folder, pick) if pick else None


def _newest(folders, pattern):
    found = [p for d in folders for p in glob.glob(os.path.join(d, pattern))]
    for path in sorted(found, key=os.path.getmtime, reverse=True):
        try:
            with io.open(path, encoding="utf-8-sig") as f:
                yield json.load(f)
        except (IOError, OSError, ValueError):
            continue


def page_notes(folders):
    """[{"text", "group", "prefix"}] from the newest file the keynotes page saved."""
    for data in _newest(folders, u"Poche keynotes*.json"):
        if isinstance(data, dict) and data.get(u"format") == u"poche-keynotes":
            return [{u"text": K.clean(n.get(u"text")), u"group": u"%s" % (n.get(u"group") or u""),
                     u"prefix": K.clean(n.get(u"prefix"))}
                    for n in data.get(u"notes", []) if K.clean(n.get(u"text"))]
    return []


def bank_notes(folders):
    """[note] from the newest bank file."""
    for data in _newest(folders, u"keynote bank*.json"):
        if isinstance(data, dict) and isinstance(data.get(u"notes"), list):
            return [K.clean(n.get(u"t")) for n in data[u"notes"] if K.clean(n.get(u"t"))]
    return []
