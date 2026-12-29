# -*- coding: utf-8 -*-
"""Keynotes without Revit or Excel: read the keynote text, find faults, plan changes, find close notes.

A keynote is a code, a note and the code of the title it belongs to. Titles are keynotes too, so Revit can fold the
list. A row with a code and no note is a free code, waiting for its note: it never goes into the text file.

    read_text(data) -> TextFile        the .txt Revit reads, line by line, as that team wrote it
    listed(rows) -> [Row]              the keynotes in rows, without heading and instruction lines
    faults(rows) -> {place: [Fault]}
    changes(rows) -> [Change]          what was added, changed and removed since it was read
    TextFile.change(changes)           the same file with only those lines changed
    plan(rows, changes)                the same for an Excel sheet: which cells, and what someone else changed

Runs on IronPython 2.7 and CPython 3.
"""
import re

ADDED, CHANGED, REMOVED = u"added", u"changed", u"removed"
STOP, CHECK = u"stop", u"check"
BREAK = u"\r\n"


def clean(value):
    """a cell or a field the way Revit should get it: one space between words, none at the ends."""
    return re.sub(u"  +", u" ", (u"" if value is None else u"%s" % value).replace(u"\xa0", u" ")).strip(u" ")


def plain(text):
    """a note without what doesn't count: two notes say the same when their plain texts are equal."""
    text = clean(re.sub(u"[\\t\\r\\n]+", u" ", u"" if text is None else u"%s" % text)).upper()
    return text[:-1].rstrip() if text.endswith(u".") else text


class Row(object):
    """one keynote, as it is now and as it was when it was read."""
    def __init__(self, code, text, under, place=None, new=False):
        self.code, self.text, self.under, self.place, self.gone = clean(code), clean(text), clean(under), place, False
        self.was = None if new else (self.text, self.under)
        self.asked = u""                                            # the words another tool asked for, see Desk.want

    def change(self):
        if self.was is None or not self.was[0]:                     # new, or a free code that got its note
            return Change(ADDED, self.code, self.was, (self.text, self.under)) if self.text and not self.gone else None
        if self.gone:
            return Change(REMOVED, self.code, self.was, None)
        if (self.text, self.under) != self.was:
            return Change(CHANGED, self.code, self.was, (self.text, self.under))
        return None


class Change(object):
    """kind, code, and (note, belongs to) before and after."""
    def __init__(self, kind, code, was, now):
        self.kind, self.code, self.was, self.now = kind, code, was, now


class Conflict(object):
    """a keynote someone else changed since it was read. theirs is what it says now, or None when it is gone."""
    def __init__(self, change, theirs):
        self.change, self.code, self.theirs = change, change.code, theirs


def changes(rows):
    return [c for c in (r.change() for r in rows) if c]


def differences(rows, wanted):
    """[Change] that makes the first list say what the second one says. A code that is used twice counts once."""
    old, new = {}, {}
    for into, all_rows in ((old, rows), (new, wanted)):
        for r in all_rows:
            if r.code and r.text and not r.gone:
                into.setdefault(r.code, r)
    out, seen = [], set()
    for r in wanted:
        if r.code in new and r.code not in seen:
            seen.add(r.code)
            now, was = new[r.code], old.get(r.code)
            if was is None:
                out.append(Change(ADDED, r.code, None, (now.text, now.under)))
            elif (was.text, was.under) != (now.text, now.under):
                out.append(Change(CHANGED, r.code, (was.text, was.under), (now.text, now.under)))
    gone = [r for r in rows if r.code in old and r.code not in new and old[r.code] is r]
    return out + [Change(REMOVED, r.code, (r.text, r.under), None) for r in gone]


# ---- the list ---------------------------------------------------------------------------
def listed(rows):
    """without what stands above the list: a heading, instructions, a project name. The list starts at the first
    title, which is the first code that another row belongs to."""
    parents = set(r.under for r in rows if r.under)
    first = 0
    for i, r in enumerate(rows):
        if r.code and r.code in parents and r.text:
            first = i
            break
    return [r for r in rows[first:] if r.code or r.text]


def titles(rows):
    """the codes that other notes belong to."""
    return set(r.under for r in rows if r.under and not r.gone)


def is_title(row, parents):
    return row.code in parents or not row.under


def last_of(rows, code):
    """the index of the last row under a title, deeper ones too: a new note goes after it. None without the title."""
    family, last = set([code]), None
    for i, r in enumerate(rows):
        if r.code == code and last is None:
            last = i
        elif r.under in family and last is not None:
            family.add(r.code)
            last = i
    return last


def free_code(rows, title):
    """the code a new note under this title gets: the first free one, else the next number this project would use."""
    used, parents = _used(rows), titles(rows)
    written = [r for r in rows if r.under == title and r.text and not r.gone and r.code not in parents]
    written = [prefix_of(r.code) for r in written if prefix_of(r.code) != r.code]     # AHU has no number to go on from
    own = written[-1] if written else None                           # a team's own GL goes on, though ITL2 still waits
    for r in rows:
        if r.under == title and r.code and not r.text and r.code not in used and own in (None, prefix_of(r.code)):
            return r.code
    if own:
        return next_code(rows, title, own)
    used |= set(r.code for r in rows)
    best = None
    for r in rows:
        m = re.match(u"^(.*?)([0-9]+)$", r.code)
        if r.under == title and r.code not in parents and m and (best is None or int(m.group(2)) >= int(best[1])):
            best = m.group(1), m.group(2)
    if best is None:
        division = re.match(u"^(?:DIV|DIVISION) *([0-9]{2})$", title.upper())
        if division:
            best = division.group(1), u"000"
        elif re.match(u"^[0-9]+$", title):
            best = u"", title
        else:
            best = title, u"0"
    number = int(best[1])
    while True:
        number += 1
        code = best[0] + (u"%d" % number).rjust(len(best[1]), u"0")
        if code not in used:
            return code


def _used(rows):
    """codes that hold a note now, or held one when the file was read: a tag may still have it."""
    return set(r.code for r in rows if r.text or r.was and r.was[0])


def prefix_of(code):
    """GL for GL12, W- for W-03, and nothing for 05049."""
    return re.match(u"^(.*?)[0-9]*$", code).group(1)


def next_code(rows, title, prefix):
    """the next free code that starts with this prefix: one that waits under this title, else after the highest."""
    used = _used(rows)
    alike = [r for r in rows if r.code and prefix_of(r.code).upper() == prefix.upper() and r.code != prefix_of(r.code)]
    for r in alike:
        if r.under == title and not r.text and r.code not in used:
            return r.code
    if alike:                                                        # written the way this project writes it
        top = max(alike, key=lambda r: int(r.code[len(prefix):]))
        prefix, width = top.code[:len(prefix)], len(top.code) - len(prefix)
        number = int(top.code[len(prefix):]) + 1
    else:
        near = [r.code for r in rows if r.under == title and prefix_of(r.code) and r.code != prefix_of(r.code)]
        parents = titles(rows)
        if not [r for r in rows if re.search(u"[a-z]", prefix_of(r.code)) and r.text and r.code not in parents]:
            prefix = prefix.upper()
        width, number = len(near[-1]) - len(prefix_of(near[-1])) if near else 1, 1
    return prefix + (u"%d" % number).rjust(width, u"0")


def own_code(rows, title, typed):
    """(code, what to say, offer) when someone types a code for a new note. What they typed is never changed: AHU stays
    AHU, and AHU1 is only an offer. code is None when it is taken."""
    typed = clean(re.sub(u"[\\t\\r\\n]+", u" ", typed))
    if not typed:
        return free_code(rows, title), u"The next free code under this title.", None
    prefix, used = prefix_of(typed), _used(rows)
    there = [r for r in rows if r.code.upper() == typed.upper()]
    taken = [r for r in there if r.code in used or r.under != title or r.code in titles(rows)]
    if not taken:
        return there[0].code if there else typed, u"%s is free." % typed, next_code(rows, title, prefix) if prefix == typed else None
    r = taken[0]
    return None, u"%s is taken%s." % (
        r.code, u" by %s" % r.text if r.text else u", it was removed just now" if r.code in used else u" under %s" % r.under
        ), next_code(rows, title, prefix) if prefix else free_code(rows, title)


# ---- faults -----------------------------------------------------------------------------
class Fault(object):
    def __init__(self, level, text, fix=None, word=None):
        self.level, self.text, self.fix = level, text, fix      # fix is the note as it should read
        self.word = word                                        # the word that may be misspelled


TYPOS = {u"EMERENCY": u"EMERGENCY", u"REFVER": u"REFER", u"EXISITNG": u"EXISTING", u"EXSITING": u"EXISTING",
         u"ALUMINIUM": u"ALUMINUM", u"GALVANISED": u"GALVANIZED", u"RECIEVE": u"RECEIVE", u"SEPERATE": u"SEPARATE",
         u"MEMBRAIN": u"MEMBRANE", u"INSULTATION": u"INSULATION", u"CONTINOUS": u"CONTINUOUS", u"GYPSYM": u"GYPSUM"}
SHORT = u"(?:TYP|O\\.C|N\\.I\\.C|DIA|MIN|MAX|U\\.N\\.O|ETC|APPROX|NO)\\.\\)?$"


def capitals(rows):
    """True when this project writes its notes in capitals."""
    notes = [r.text for r in rows if len(r.text) > 1 and not r.gone]
    return len([t for t in notes if not re.search(u"[a-z]{4,}", t)]) * 2 > len(notes)


def full_stop(text):
    """the note with the full stop our rule wants: only when it has two or more sentences. The same note when it's fine."""
    if re.search(SHORT, text.upper()):
        return text
    two = re.search(u"[A-Za-z0-9)]{3,}\\. +[A-Z]", text) is not None
    if two and not text.endswith(u"."):
        return text + u"."
    return text[:-1].rstrip() if text.endswith(u".") and not two else text


def odd_character(text):
    """the first character that plain Windows text can't hold, or None."""
    for ch in text:
        try:
            ch.encode("cp1252")
        except UnicodeError:
            return ch
    return None


def faults(rows, wording=True, speller=None):
    """{index: [Fault]}. STOP is what the text file can't take, CHECK is worth a look."""
    found, parents = {}, titles(rows)
    live = [(i, r) for i, r in enumerate(rows) if not r.gone and (r.text or not r.code)]
    count, same = {}, {}
    for i, r in live:
        count[r.code] = count.get(r.code, 0) + 1
        same.setdefault((r.text.upper(), r.under), []).append(r.code)
    caps = capitals(rows)
    for i, r in live:
        out = []
        if not r.code:
            out.append(Fault(STOP, u"No code"))
        elif count[r.code] > 1:
            out.append(Fault(STOP, u"This code is used twice"))
        if r.code and r.under == r.code:
            out.append(Fault(STOP, u"Belongs to itself"))
        elif r.under and r.under not in count:
            out.append(Fault(STOP, u"Belongs to %s, which is not in the list" % r.under))
        elif not r.under and r.code not in parents:
            out.append(Fault(STOP, u"Belongs to no title"))
        if re.search(u"[\\t\\r\\n]", r.code + r.text + r.under):
            out.append(Fault(STOP, u"Has a line break or a tab in it", clean(re.sub(u"[\\t\\r\\n]+", u" ", r.text))))
        odd = odd_character(r.code + r.text + r.under)
        if odd:
            out.append(Fault(STOP, u"Has a character the text file can't hold: %s" % odd))
        if wording and r.code not in parents:
            if r.text.upper() == u"X":
                out.append(Fault(CHECK, u"A placeholder, not a note yet"))
            else:
                out += _wording(r, caps, speller)
                others = [c for c in same[(r.text.upper(), r.under)] if c != r.code]
                if others:
                    out.append(Fault(CHECK, u"Same wording as %s" % others[0]))
        if out:
            found[i] = out
    return found


def _wording(r, caps, speller=None):
    out = []
    stop = full_stop(r.text)
    if stop != r.text:
        out.append(Fault(CHECK, u"Ends with a full stop" if len(stop) < len(r.text) else
                         u"Two sentences, so end with a full stop", stop))
    for word, right in speller.check(r.text) if speller else ():
        out.append(Fault(CHECK, u"Is %s meant to be %s?" % (word, right) if right else u"%s is not in the word list" % word,
                         re.sub(u"\\b%s\\b" % word, right, r.text) if right else None, word))
    for wrong in () if speller else TYPOS:
        if re.search(u"\\b%s\\b" % wrong, r.text.upper()):
            right = TYPOS[wrong] if caps else TYPOS[wrong].lower()
            out.append(Fault(CHECK, u"Check the spelling of %s" % wrong,
                             re.sub(u"(?i)\\b%s\\b" % wrong, right, r.text)))
    if caps and re.search(u"[a-z]{4,}", r.text):
        out.append(Fault(CHECK, u"Not in capitals", r.text.upper()))
    if u"[" in r.text:
        out.append(Fault(CHECK, u"Choose what is in the brackets"))
    return out


# ---- the text file ----------------------------------------------------------------------
class TextFile(object):
    """the keynote text file. Lines nobody changed are written back exactly as they were."""
    def __init__(self, text, encoding):
        self.text, self.encoding = text, encoding
        self.lines = [list(m) for m in re.findall(u"([^\\r\\n]*)(\\r\\n|\\r|\\n|$)", text)]
        while self.lines and self.lines[-1] == [u"", u""]:
            self.lines.pop()

    def rows(self):
        return listed(self._all())

    def _all(self):
        out = []
        for i, (line, _) in enumerate(self.lines):
            f = [_plain(x) for x in line.split(u"\t")] + [u"", u""]
            out.append(Row(f[0], f[1], f[2], i) if u"\t" in line else Row(u"", u"", u"", i))
        return out

    def conflicts(self, wanted):
        now = dict((r.code, r) for r in reversed(self.rows()))
        return _conflicts(now, wanted)

    def change(self, wanted):
        """a new TextFile with the changes in it."""
        out = TextFile(self.text, self.encoding)
        for c in wanted:
            rows = out.rows()
            at = [r.place for r in rows if r.code == c.code]
            if c.kind == REMOVED:
                for i in reversed(at[:1]):
                    del out.lines[i]
            elif at:
                old = out.lines[at[0]][0].split(u"\t")
                quoted = _plain(old[1]) != clean(old[1])
                out.lines[at[0]][0] = u"\t".join([old[0], _quoted(c.now[0]) if quoted else c.now[0], c.now[1]] + old[3:])
            else:
                last = last_of(rows, c.now[1]) if c.now[1] else None
                i = rows[last].place + 1 if last is not None else len(out.lines)
                end = out.lines[0][1] if out.lines and out.lines[0][1] else BREAK
                if i and not out.lines[i - 1][1]:
                    out.lines[i - 1][1] = end
                out.lines.insert(i, [u"\t".join([c.code, c.now[0], c.now[1]]), end])
        out.text = u"".join(a + b for a, b in out.lines)
        return out

    def data(self):
        return self.text.encode(self.encoding)


def _plain(field):
    """Excel's own text export wraps some notes in quote marks and doubles the ones inside."""
    t = field.strip(u" ")
    if len(t) >= 2 and t[0] == t[-1] == u'"':
        t = t[1:-1].replace(u'""', u'"')
    return clean(t)


def _quoted(text):
    return u'"%s"' % text.replace(u'"', u'""') if re.search(u'[",]', text) else text


def read_text(data):
    for mark, encoding in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if data[:len(mark)] == mark:
            return TextFile(data.decode(encoding), encoding)
    for encoding in ("ascii", "utf-8", "cp1252"):
        try:
            return TextFile(data.decode(encoding), "cp1252" if encoding == "ascii" else encoding)
        except UnicodeError:
            continue
    return TextFile(data.decode("latin-1"), "latin-1")


def new_text(rows):
    """a whole text file from the list, the same lines as the button in the Excel writes."""
    lines = [u"\t".join([r.code, r.text, r.under]) + BREAK for r in rows if r.text and not r.gone]
    return TextFile(u"".join(lines), "cp1252")


def fingerprint(text):
    """the same number the button in the Excel keeps, so it can tell when someone else changed the text file."""
    while text.endswith(BREAK):
        text = text[:-2]
    a, b = 1, 0
    for ch in text:
        a = (a + ord(ch)) % 65521
        b = (b + a) % 65521
    return u"%d-%d-%d" % (len(text), a, b)


# ---- the Excel --------------------------------------------------------------------------
def _conflicts(now, wanted):
    out = []
    for c in wanted:
        there = now.get(c.code)
        theirs = (there.text, there.under) if there is not None and there.text else None
        before = c.was if c.was and c.was[0] else None
        if theirs != before and theirs != c.now:
            out.append(Conflict(c, theirs))
    return out


class Plan(object):
    """sets: [(row, column, text)], inserts: [(after row, (code, note, belongs to))], bottom row first."""
    def __init__(self):
        self.sets, self.inserts, self.conflicts = [], [], []


def plan(rows, wanted):
    """which cells of the sheet to touch. rows are the sheet's own, read just now, with their row numbers as places."""
    out, by = Plan(), dict((r.code, r) for r in reversed(rows) if r.code)
    out.conflicts = _conflicts(by, wanted)
    new = {}
    for c in wanted:
        there = by.get(c.code)
        if c.kind == REMOVED:
            if there is not None and there.text:
                out.sets.append((there.place, 2, u""))          # the code stays as a free one
        elif there is not None:
            if there.text != c.now[0]:
                out.sets.append((there.place, 2, c.now[0]))
            if there.under != c.now[1]:
                out.sets.append((there.place, 3, c.now[1]))
        else:
            under = c.now[1]
            while under in new:                                 # under a title that is new itself: after that one
                under = new[under]
            new[c.code] = c.now[1]
            last = last_of(rows, under) if under else None
            place = rows[last].place if last is not None else max([r.place for r in rows] or [0])
            out.inserts.append((place, (c.code, c.now[0], c.now[1])))
    order = list(enumerate(out.inserts))
    order.sort(key=lambda x: (-x[1][0], -x[0]))                 # the same place: the last one first
    out.inserts = [x for _, x in order]
    return out


# ---- close notes and search -------------------------------------------------------------
SMALL = set(u"AND OF TO ON AT THE WITH IN".split())
SAME = [x.split() for x in (
    u"GUARDRAIL RAILING HANDRAIL GUARD", u"GYPSUM GWB DRYWALL GYP", u"SEALANT CAULKING SEAL CAULK",
    u"INSULATION BATT ROCKWOOL", u"FLASHING CLOSURE TRIM", u"PAINT PAINTED COATING", u"CLADDING ACM PANEL",
    u"BOLLARD GUARD", u"METAL STEEL", u"DEMOLISH REMOVE DEMO", u"FRAME FRAMING STUD", u"TILE CERAMIC PORCELAIN",
    u"WASHROOM TOILET RESTROOM", u"MEMBRANE BARRIER WATERPROOFING")]


def words(text):
    return re.findall(u"[A-Z0-9]+", text.upper())


_KNOWN = {}


def _stems(text):
    if text not in _KNOWN:                                      # asked again for every note at every letter typed
        _KNOWN[text] = set(re.sub(u"(ED|S)$", u"", w) for w in words(text) if w not in SMALL)
    return _KNOWN[text]


def closeness(a, b):
    """how close two notes are, from 0 to 1, and in words."""
    x, y = _stems(a), _stems(b)
    if not x or not y:
        return 0.0, u""
    score = 2.0 * len(x & y) / (len(x) + len(y))
    if score == 1:
        return score, u"Same words"
    if x ^ y and all(re.search(u"[0-9]", w) for w in x ^ y):
        return score, u"Only the size differs"
    return score, u"Very close" if score > 0.75 else u"Related"


def closest(text, notes, most=5, least=0.4):
    """notes: [(anything, note)] -> [(score, in words, anything, note)], closest first."""
    found = []
    for key, other in notes:
        score, say = closeness(text, other)
        if score >= least:
            found.append((score, say, key, other))
    found.sort(key=lambda f: -f[0])
    return found[:most]


def _apart(a, b):
    """how many letters differ."""
    line = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            row.append(min(line[j] + 1, row[j - 1] + 1, line[j - 1] + (x != y)))
        line = row
    return line[-1]


def finds(asked, text):
    """2 when every asked word is in the text, 1 when some only by meaning or a slip in typing, 0 when not."""
    text = text.upper()
    has, best = words(text), 2
    for w in asked.upper().split():
        if w in text:
            continue
        alike = [s for s in SAME if any(z.startswith(w) or w.startswith(z) for z in s)] if len(w) > 3 else []
        slip = len(w) > 4 and any(len(z) > 4 and abs(len(z) - len(w)) < 2 and _apart(w, z) < 2 for z in has)
        if not slip and not any(z in has for s in alike for z in s):
            return 0
        best = 1
    return best


# ---- how a team works ---------------------------------------------------------------------
def habits(rows):
    """[(what, in words)]: how this project numbers, groups and words its notes."""
    parents = titles(rows)
    live = [r for r in rows if r.text and not r.gone]
    notes = [r for r in live if r.code not in parents and r.under]
    groups = [r for r in live if any(n.under == r.code for n in notes)]
    if not notes:
        return []
    n = len(notes)
    caps = len([r for r in notes if not re.search(u"[a-z]{4,}", r.text)])
    stops = len([r for r in notes if r.text.endswith(u".") and full_stop(r.text) != r.text])
    comma = len([r for r in notes if u"," in r.text])
    seen = {}
    for r in notes:
        seen[r.text.upper()] = seen.get(r.text.upper(), 0) + 1
    twice = sum(v for v in seen.values() if v > 1)
    busiest = max(groups, key=lambda g: len([x for x in notes if x.under == g.code]))
    example = [x.code for x in notes if x.under == busiest.code][-1]
    return [
        (u"Numbering", u"Notes are numbered like %s. The next one under %s would be %s." % (
            example, busiest.text, free_code(rows, busiest.code))),
        (u"Groups", u"%d group%s: %s%s." % (len(groups), u"" if len(groups) == 1 else u"s", u"; ".join(
            g.text for g in groups[:8]), u" and more" if len(groups) > 8 else u"")),
        (u"Letters", u"%d of %d notes are in capitals." % (caps, n) if caps * 2 > n else
         u"%d of %d notes are in normal sentence case." % (n - caps, n)),
        (u"Details", u"%d of %d notes add details after a comma." % (comma, n)),
        (u"Full stops", u"%d of %d short notes end with one." % (stops, n)),
        (u"Repeats", u"%d notes share their wording with another note." % twice if twice else u"None."),
    ]
