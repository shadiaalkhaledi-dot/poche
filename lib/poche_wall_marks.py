# -*- coding: utf-8 -*-
"""How a partition mark reads, for someone who doesn't know the marks: which stud, boards, insulation and rating a wall has, in
plain words, and which letters of a stud size no wall has. Only plain data and words. No Revit call, no window, nothing written.

    P4fR1 = P partition, 4 its stud (92 mm), f a board on each side with insulation, R1 one hour. R0 is a smoke separation.

A wall gets its place from its real layers, not from its mark, so a wrong mark can't put it in the wrong place.
"""
import re

import poche_types as T
import poche_wall_library as L

COLUMNS = [((0, 0), u"Stud only", u""), ((1, 0), u"1 board", u"on one side"), ((2, 0), u"2 boards", u"on one side"), ((1, 1), u"1 + 1 board", u"one on each side"),
           ((2, 1), u"2 + 1 boards", u"two on one side"), ((2, 2), u"2 + 2 boards", u"two on each side")]
SIDES = {(0, 0): u"no boards", (1, 0): u"one board on one side", (2, 0): u"two boards on one side", (1, 1): u"one board on each side",
         (2, 1): u"two boards on one side and one on the other", (2, 2): u"two boards on each side"}
LETTERS = dict((boards, letter) for letter, boards in L.BOARDS.items())      # {(1, 1): e}
SOFT = dict((plain, soft) for soft, plain in L.PLAIN.items())                # {e: f}
MANY = len(LETTERS) + len(SOFT)
ANY, UNRATED, SMOKE, ONE, TWO = u"any", u"none", u"smoke", u"one", u"two"
RATINGS = [(ANY, u"Any"), (UNRATED, u"No rating"), (SMOKE, u"Smoke"), (ONE, u"1 hour"), (TWO, u"2 hours")]
FITS = {ANY: lambda h: True, UNRATED: lambda h: h is None, SMOKE: lambda h: h == 0, ONE: lambda h: h is not None and 1 <= h < 2, TWO: lambda h: h is not None and h >= 2}
MARK = re.compile(r"P(\d+)([A-Za-z]?)(?:R(\d))?$")


def letter_of(boards, soft):
    """the letter for these boards on each side of the stud, or None: a stud with only insulation has none"""
    plain = LETTERS.get(boards)
    return SOFT.get(plain) if soft else plain


def built(letter):
    """((boards on one side, on the other), insulated)"""
    return L.BOARDS[L.PLAIN.get(letter, letter)], letter in L.PLAIN


def hours(t):
    """the hours filled in, or else the ones in its name or mark. None = no rating"""
    n = L.rated_hours(t)
    return L.named_hours(t) if n is None else n


def place(r):
    """(the number of the stud, the letter) for a partition of one stud, boards and insulation. None for any other wall"""
    kinds = [L.material_kind(x["material"]) for x in r.t["layers"]]
    if r.kind != u"P" or r.number not in L.STUDS or kinds.count(u"stud") != 1 or set(kinds) - set([u"stud", u"board", u"insulation", u"air", u"membrane"]):
        return None
    at = kinds.index(u"stud")
    size = [n for n, mm in L.STUDS.items() if abs(r.t["layers"][at]["mm"] - mm) <= 2]
    boards = tuple(sorted((kinds[:at].count(u"board"), kinds[at:].count(u"board")), reverse=True))
    letter = letter_of(boards, L.insulated(r.t) or u"insulation" in kinds)
    return (size[0], letter) if size and letter is not None else None


def table(rows):
    """({number of the stud: {letter: [index of a row]}}, {number: [index]}): the partitions in their places, the lowest rating first,
    and the ones without a place under the stud of their mark"""
    out, others = dict((n, {}) for n in L.STUDS), dict((n, []) for n in L.STUDS)
    for i, r in enumerate(rows):
        at = place(r)
        if at:
            out[at[0]].setdefault(at[1], []).append(i)
        elif r.kind == u"P" and r.number in L.STUDS:
            others[r.number].append(i)
    for cells in out.values():
        for some in cells.values():
            some.sort(key=lambda i: (-1 if hours(rows[i].t) is None else hours(rows[i].t), i))
    return out, others


def way(t):
    """the rating on a button"""
    n = hours(t)
    return u"Smoke" if n == 0 else L.hour_words(n) if n is not None else L.rating(t) or u"No rating"


def frame(n):
    return u"%d mm %s" % (L.STUDS[n], u"furring" if n == 1 else u"stud")


def short(n, letter):
    """2 boards, 92 stud, 1 board"""
    (a, b), soft = built(letter)
    parts = [L.many(a, u"board") if a else u"", u"%d %s" % (L.STUDS[n], u"furring" if n == 1 else u"stud"), u"insulation" if soft else u"", L.many(b, u"board") if b else u""]
    return u", ".join(p for p in parts if p)


def sentence(n, letter, t):
    boards, soft = built(letter)
    rated = hours(t)
    return u"%s, %s%s. %s" % (frame(n), SIDES[boards], u", with insulation" if soft else u"",
                              u"It is a smoke separation." if rated == 0 else u"Its fire rating is %s." % L.hour_words(rated) if rated is not None else
                              u"Its fire rating says %s." % L.rating(t) if L.rating(t) else u"It has no fire rating.")


def key(mark):
    """[(piece of the mark, what it means)]. Empty for a mark that doesn't read this way"""
    m = MARK.match(mark)
    if not m or int(m.group(1)) not in L.STUDS:
        return []
    n, letter, rated = int(m.group(1)), m.group(2), m.group(3)
    out = [(u"P", u"Partition"), (m.group(1), frame(n))]
    if letter in L.BOARDS or letter in L.PLAIN:
        boards, soft = built(letter)
        if letter:
            out.append((letter, SIDES[boards][:1].upper() + SIDES[boards][1:] + (u", insulation" if soft else u"")))
    else:
        out.append((letter, u"Not one of the usual letters"))
    if rated:
        out.append((u"R" + rated, u"Smoke separation" if rated == u"0" else u"Fire rating of %s" % L.hour_words(int(rated))))
    return out


def family(rows, some, n, letter):
    """[(index or None, mark, rating, what about it)]: every rating of one build-up, with a gap where no wall has it"""
    out = [(i, rows[i].mark, way(rows[i].t), L.state(rows[i])[1]) for i in some]
    have = [hours(rows[i].t) for i in some]
    for h in (None, 0, 1, 2):
        if h not in have:
            out.append((None, u"P%d%s%s" % (n, letter, u"" if h is None else u"R%d" % h), way({"name": u"", "fire_rating": u"" if h is None else u"%d h" % h}),
                        u"Needs a ULC design" if h else u"None found"))
            have.append(h)
    order = lambda x: -1 if x is None else x
    at = dict((id(x), order(h)) for x, h in zip(out, have))
    return sorted(out, key=lambda x: (at[id(x)], x[0] is None, x[0] or 0))
