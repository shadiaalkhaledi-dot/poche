# -*- coding: utf-8 -*-
"""What the Keynotes window knows and does, without a window, Revit or Excel.

    Desk(rows, uses, bank, page, speller, types, unread)    the list, the filters, the note that is open, undo, what will change
    Memory(path)                       which Excel belongs to which model, on this computer
    beside(text)                       the Excel that most likely writes this text file
    page_notes(folders, model), bank_notes(folders)    notes saved from the keynotes page or asked for by another tool, and the bank
    libraries(folders), keep_library(folder, library)    the finishes of each project, saved from the keynotes page

uses: {code: [tag]}, and a tag is [(kind of view, sheet number or empty)]: a legend can be on many sheets. The code is
empty for tags without one. types: {code: how many types and materials hold it}. Runs on IronPython 2.7 and CPython 3.
"""
import glob
import io
import json
import os
import re

import poche_keynotes as K

ALL, FIX, SPELL, CHANGED, PAGE = u"all", u"fix", u"spell", u"changed", u"page"
UNUSED, LOST, FINISH = u"unused", u"lost", u"finish"
ANY = u"Any"
STATUS = {u"spec": u"in the spec", u"open": u"being worked out", u"draw": u"colour on drawings", u"off": u"not used"}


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
    def __init__(self, rows, uses=None, bank=(), page=(), speller=None, types=None, unread=0):
        self.speller, self.types, self.unread = speller, types or {}, unread
        self.library, self.finishes, self.lost = u"", [], None
        if speller:
            speller.learn(r.text for r in rows)
        have = set(K.plain(r.text) for r in rows)
        self.rows, self.uses, self.bank = rows, uses or {}, list(bank)
        self.page = [n for n in page if K.plain(n[u"text"]) not in have]          # not the ones added before
        self.group, self.search, self.view, self.sheet, self.show = u"", u"", ANY, ANY, ALL
        self.open, self._undo, self._typing = None, [], None
        self.look()

    def look(self):
        """works the faults out again."""
        self.faults, found = {}, K.faults(self.rows, speller=self.speller)
        for i in found:
            self.faults[self.rows[i]] = found[i]
        parents = K.titles(self.rows)
        for r in self.rows if self.finishes else ():
            said = self._against(r) if r.text and not r.gone and r.code not in parents else []
            if said:
                self.faults[r] = self.faults.get(r, []) + said

    # ---- the project's finishes library ----
    def use_library(self, name, finishes):
        """finishes: [{"code", "note", "group", "section", "status", "material"}]. Empty for none."""
        self.library, self.finishes = name, finishes
        self.look()

    def finish_of(self, code):
        return [f for f in self.finishes if f[u"code"].upper() == code.upper()]

    def _against(self, r):
        """what the library says about a note with a finish code."""
        same = self.finish_of(r.code)
        if not same:
            return []
        out, notes = [], []
        for f in same:
            if K.plain(f[u"note"]) not in [K.plain(n) for n in notes]:
                notes.append(f[u"note"])
        if len(notes) > 1:
            out.append(K.Fault(K.CHECK, u"The finishes library uses this code for %d finishes" % len(notes)))
        elif K.plain(notes[0]) != K.plain(r.text):
            out.append(K.Fault(K.CHECK, u"The finishes library says: %s" % notes[0], notes[0]))
        if not [f for f in same if f[u"status"] != u"off"]:
            out.append(K.Fault(K.CHECK, u"The finishes library marks this finish as not used"))
        return out

    def to_add(self):
        """the finishes of the library that have no note yet. Not the ones that are marked as not used."""
        have, out = set(c.upper() for c in self._written()), []
        for f in self.finishes:
            if f[u"status"] != u"off" and f[u"code"].upper() not in have:
                have.add(f[u"code"].upper())
                out.append(f)
        return out

    def add_finish(self, f):
        if not self.groups():
            return
        self.pick(None)
        self._keep()
        self._add_finish(f)
        self.look()

    def add_finishes(self):
        """all of them. One undo takes them back."""
        some = self.to_add()
        if some and self.groups():
            self.pick(None)
            self._keep()
            for f in some:
                self._add_finish(f)
            self.open = None
            self.look()

    def _add_finish(self, f):
        waits = [r for r in self.rows if r.code.upper() == f[u"code"].upper()]
        code = waits[0].code if waits else f[u"code"]
        self._bring(code, f[u"group"])
        self.open.text = f[u"note"]

    # ---- tags with no note, notes nobody uses ----
    def _written(self):
        return set(r.code for r in self.rows if r.code and r.text and not r.gone)

    def missing(self):
        """the codes that tags ask for and the list has no note for. The tags without any code come last."""
        have = self._written()
        out = []
        for code in sorted((c for c in self.uses if c and c not in have), key=natural) + ([u""] if self.uses.get(u"") else []):
            if self._fits(self.uses[code]):
                out.append(code)
        return out

    def why_missing(self, code):
        """(in a few words, in full)"""
        n = len(self.uses[code])
        some = u"%d tag%s in this model" % (n, u"" if n == 1 else u"s")
        if not code:
            return u"No code", u"Poch\u00e9 finds no code in %s. Select %s in Revit to choose a note." % (some, u"it" if n == 1 else u"them")
        here = [r for r in self.rows if r.code == code]
        asks = u"%s ask%s for %s" % (some, u"s" if n == 1 else u"", code)
        if [r for r in here if r.gone]:
            return u"You removed its note", u"%s, and you removed that note." % asks
        if here:
            return u"In the list, but it has no text yet", u"%s, and its note has no text yet." % asks
        return u"Not in the list", u"%s, and the list has no such note." % asks

    def was_removed(self, code):
        return bool([r for r in self.rows if r.code == code and r.gone])

    def write_missing(self, code):
        """a note for the tags that ask for this code."""
        if not self.groups():
            return
        self.pick(None)
        self._keep()
        self._bring(code)
        self.look()

    def unused(self, r):
        """no tag shows it, and no type or material holds it. Never a note that was only just written."""
        return bool(r.text) and not r.gone and not self.is_new(r) and not self.uses.get(r.code) and not self.types.get(r.code)

    def not_used(self):
        return len([r for r in self.notes() if self.unused(r)])

    def _fits(self, uses):
        return (self.view, self.sheet) == (ANY, ANY) or bool([
            1 for tag in uses for v, s in tag if self.view in (ANY, v) and self.sheet in (ANY, s)])

    def _bring(self, code, words=u""):
        """opens a note with this code: the row that waits for it, the one that was removed, or a new one."""
        here = [r for r in self.rows if r.code == code]
        if here:
            here[0].gone = False
            self.open, self._typing = here[0], None
        else:
            self._place(self.home_of(code, words), u"", code, False)

    def home_of(self, code, words=u""):
        """the title a code most likely belongs under."""
        groups, prefix = self.groups(), K.prefix_of(code).upper()
        codes = [g.code for g in groups]
        for g in groups:
            if prefix and g.code.upper() == prefix:
                return g.code
        alike = [r for r in self.rows if r.under in codes and r.code and K.prefix_of(r.code).upper() == prefix]
        if prefix and alike:
            return alike[-1].under
        if not prefix:
            def near(r):
                n = 0
                while n < len(code) and r.code[n] == code[n]:
                    n += 1
                return n, -abs(int(r.code) - int(code))
            alike = [r for r in alike if len(r.code) == len(code)]
            best = max(alike, key=near) if alike else None
            if best is not None and near(best)[0] >= (2 if len(code) > 4 else 1):
                return best.under
            for g in groups:
                if len(code) > 4 and code[:2] in re.findall(u"[0-9]+", g.code):
                    return g.code
        finishes = [g for s in self.sections() if re.search(u"FINISH|MATERIAL", s.text.upper()) for g in self.groups_in(s)]
        wanted = [w.rstrip(u"S") for w in re.findall(u"[A-Z]{4,}", words.upper())]
        scored = [(len([w for w in wanted if w in g.text.upper()]), -i, g.code) for i, g in enumerate(finishes or groups)]
        if words:
            return max(scored)[2]
        return self.group if self.group in codes else codes[0]

    def _free(self, group):
        """the next free code, never one that tags or the finishes library already ask for."""
        asked = [c for c in self.missing_codes() if c] + [f[u"code"] for f in self.to_add()]
        held = [K.Row(c, u"held", u"") for c in asked]
        for r in held:
            r.gone = True
        return K.free_code(self.rows + held, group)

    def missing_codes(self):
        have = self._written()
        return [c for c in self.uses if c not in have]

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
                    [x for x in (self.view, self.sheet) if x != ANY])

    def clear(self):
        self.group, self.search, self.view, self.sheet, self.show = u"", u"", ANY, ANY, ALL

    def shown(self):
        """[(title row, [note rows])], and how many were found only by meaning or a slip in typing."""
        family, soft, by = self.family(self.group) if self.group else None, 0, {}
        names = dict((r.code, r.text) for _, r in self.titles())
        for r in self.notes():
            uses = self.uses.get(r.code, ())
            if family is not None and r.under not in family:
                continue
            if self.show == FIX and r not in self.faults or self.show == CHANGED and not r.change() or (
                    self.show == SPELL and not self.misspelled(r)) or self.show == UNUSED and not self.unused(r):
                continue
            if not self._fits(uses):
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
        if self.show == LOST:
            for code in self.missing():
                n = len(self.uses[code])
                if self.search.strip() and not K.finds(self.search, u"%s %s" % (code, self.why_missing(code)[0])):
                    continue
                out.append(Line(u"lost", code or u"No code", u"%s\n%s" % (self.why_missing(code)[0], self.places(code)),
                                u"%d tag%s" % (n, u"" if n == 1 else u"s"), u"stop", code))
            return out
        if self.show == FINISH:
            group = None
            for f in self.to_add():
                if self.search.strip() and not K.finds(self.search, u"%s %s %s" % (f[u"code"], f[u"note"], f[u"group"])):
                    continue
                if f[u"group"] != group:
                    group = f[u"group"]
                    out.append(Line(u"head", u"", group or u"Other finishes"))
                out.append(Line(u"finish", f[u"code"], f[u"note"], STATUS.get(f[u"status"], u""), u"", f))
            return out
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
            state, mark = u"%d tag%s" % (tags, u"" if tags == 1 else u"s") if tags else (
                u"in a type" if self.types.get(r.code) else u"not used"), u"ok" if tags else u""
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
        self._undo = (self._undo + [(list(self.rows), [(r.code, r.text, r.under, r.gone, r.asked) for r in self.rows],
                                     list(self.page), self.open)])[-60:]

    def undo(self):
        if self._undo:
            rows, was, self.page, self.open = self._undo.pop()
            self.rows, self._typing = rows, None
            for r, (code, text, under, gone, asked) in zip(rows, was):
                r.code, r.text, r.under, r.gone, r.asked = code, text, under, gone, asked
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

    def _place(self, group, text, code=None, look=True):
        code = code or self._free(group)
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
        if look:
            self.look()

    def is_new(self, row):
        return row.was is None or not row.was[0]

    def move(self, group):
        """under another title. A new note gets that title's next code, any other keeps its own: tags hold it. So does a
        new note whose code tags or the finishes library ask for."""
        r = self.open
        if r is None or r.under == group or not group:
            return
        self._keep()
        self._typing = None
        if self.is_new(r):
            text = r.text
            held = r.was is None and (r.code in self.uses or self.finish_of(r.code))
            words = self._lift(r)
            self._place(group, text, r.code if held else None)
            self.open.asked = words
        else:
            r.under = group
            self.look()

    def _lift(self, r):
        """takes a new note off its row, which goes away or waits for a note again. Returns what another tool asked for."""
        words, r.asked = r.asked, u""
        if r.was is None:
            self.rows = [x for x in self.rows if x is not r]
        else:
            r.text, r.under = r.was
        return words

    def recode(self, typed):
        """the third step: a code of their own for a new note, kept as typed. Returns what to say about it, and a code to offer.
        A note keeps the code it had when the typed one is taken."""
        r = self.open
        text, group, before = r.text, r.under, r.code
        if self._typing != u"code":
            self._keep()
        words = self._lift(r)
        code, said, offer = K.own_code(self.rows, group, typed)
        if code and not K.clean(typed):
            code = self._free(group)
        elif code and self.uses.get(code):
            said += u" %d tag%s in this model already ask%s for it." % (
                (len(self.uses[code]), u"s", u"") if len(self.uses[code]) > 1 else (1, u"", u"s"))
        if offer and (offer in self.uses or self.finish_of(offer)):
            offer = None
        self._place(group, text, code or before)
        self.open.asked = words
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
        if not group:                                                # beside the closest note, when there is one
            alike = K.closest(n[u"text"], [(r.under, r.text) for r in self.notes() if r.text and not r.gone], 1)
            group = [a[2] for a in alike if a[2] in [g.code for g in self.groups()]]
        self.new(group[0] if group else None, n[u"text"])
        if self.open is not None and n.get(u"prefix"):
            self._typing = u"code"                                   # one undo takes both back
            _, offer = self.recode(n[u"prefix"])
            if self.open.code.upper() != n[u"prefix"].upper() and offer:
                self.recode(offer)                                   # AHU is taken, so AHU1
            self._typing = None
        self.page = [x for j, x in enumerate(self.page) if j != i]

    def want(self, notes):
        """notes another tool needs in this project: [{"text", "group", "prefix"}]. The ones that are missing are added."""
        have = [K.plain(t) for t in self.wanted(notes)]
        page, self.page = self.page, []
        for n in notes:
            if K.plain(n[u"text"]) and K.plain(n[u"text"]) not in have and self.groups():
                have.append(K.plain(n[u"text"]))
                self.page = [n]
                self.add_page(0)
                self.open.asked = n[u"text"]
        self.pick(None)
        self.page, self._undo = page, []

    def wanted(self, notes):
        """{its text as asked: code} for the ones this project has."""
        out, titles = {}, K.titles(self.rows)
        live = [r for r in self.rows if r.code and r.text and not r.gone and r.code not in titles]
        for n in notes:
            words = K.plain(n[u"text"])
            some = [r for r in live if r.asked and K.plain(r.asked) == words] or [r for r in live if K.plain(r.text) == words]
            if words and some:
                out[n[u"text"]] = some[0].code
        return out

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
        """where the model shows it, in words, and what the finishes library knows about it."""
        more = u""
        for f in self.finish_of(row.code)[:1]:
            more = u"\nFinish: %s%s%s." % (STATUS.get(f[u"status"], u"in the library"), u", section " + f[u"section"] if f[u"section"] else u"",
                                          u", material " + f[u"material"] if f[u"material"] else u"")
        types = self.types.get(row.code, 0)
        held = u"%d type%s or material%s hold%s its code." % (
            (types, u"", u"", u"s") if types == 1 else (types, u"s", u"s", u"")) if types else u""
        if self.is_new(row) and not self.uses.get(row.code):
            return more.strip()
        if not self.uses.get(row.code):
            return (u"No tag in this model shows it, but %s" % held if types else
                    u"No tag, type or material in this model uses it. Another model that reads the same file may.") + more
        return self.places(row.code, most) + more

    def places(self, code, most=6):
        """the sheets of the tags with this code, in words."""
        uses = self.uses[code]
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
                count.setdefault(r.code.upper(), []).append(r.code)
        out = []
        for r in self.rows:
            alike = count.get(r.code.upper(), ())
            if r.change() and not r.gone and len(alike) > 1 and len(set(alike)) > 1:
                out.append(u"%s (the list also has %s, so use one way of writing it)" % (r.code, [c for c in alike if c != r.code][0]))
            elif r.change() and len(alike) > 1:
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
            f.write(u"" + json.dumps(self.data, indent=1, sort_keys=True, ensure_ascii=False))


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


def page_notes(folders, model=None):
    """[{"text", "group", "prefix"}] from the newest file the keynotes page saved, then the notes another Poch\u00e9 tool
    found missing in this model."""
    found, out = [], []
    for data in _newest(folders, u"Poche keynotes*.json"):
        if isinstance(data, dict) and data.get(u"format") == u"poche-keynotes":
            found.append(data)
            break
    found += [d for d in _newest(folders, u"Poche wanted notes*.json") if isinstance(d, dict) and
              d.get(u"format") == u"poche-keynotes" and model and d.get(u"model") == model][:1]
    for data in found:
        for n in data.get(u"notes", []):
            text = K.clean(n.get(u"text"))
            if text and K.plain(text) not in [K.plain(x[u"text"]) for x in out]:
                out.append({u"text": text, u"group": u"%s" % (n.get(u"group") or u""), u"prefix": K.clean(n.get(u"prefix"))})
    return out


LIBRARY = u"Poche finishes*.json"


def libraries(folders):
    """{project: its finishes library}, the newest one of each project that the keynotes page saved."""
    out = {}
    for data in _newest(folders, LIBRARY):
        if not isinstance(data, dict) or data.get(u"format") != u"poche-finishes" or not isinstance(data.get(u"finishes"), list):
            continue
        name, made = K.clean(data.get(u"project")), u"%s" % (data.get(u"made") or u"")
        if name and (name not in out or made > out[name][u"made"]):
            some = [dict((k, K.clean(f.get(k))) for k in (u"code", u"note", u"group", u"section", u"status", u"material"))
                    for f in data[u"finishes"] if isinstance(f, dict)]
            out[name] = {u"format": u"poche-finishes", u"version": 1, u"project": name, u"made": made,
                         u"finishes": [f for f in some if f[u"code"] and f[u"note"]]}
    return out


def keep_library(folder, library):
    """a copy beside Poch\u00e9's other notes, so the finishes stay when Downloads is emptied."""
    name = re.sub(u'[\\\\/:*?"<>|]+', u" ", library[u"project"]).strip()
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(os.path.join(folder, u"Poche finishes %s.json" % name), "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps(library, indent=1, sort_keys=True, ensure_ascii=False))


def bank_notes(folders):
    """[note] from the newest bank file."""
    for data in _newest(folders, u"keynote bank*.json"):
        if isinstance(data, dict) and isinstance(data.get(u"notes"), list):
            return [K.clean(n.get(u"t")) for n in data[u"notes"] if K.clean(n.get(u"t"))]
    return []
