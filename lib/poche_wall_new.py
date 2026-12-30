# -*- coding: utf-8 -*-
"""Works out a partition that no project has, from the ones that are there: its layers, name, mark and note. Only plain data and
words. Nothing is made here: lib/poche_wall_library_revit.py does that, after a preview.

It starts from this project's own nearest wall with the same stud and no rating. The board, the insulation and the way to write
them come from this project's walls too. A fire rating and a fire reference are never filled in. An STC only where the building
code has a row for exactly this build-up: ROWS, from Table 9.10.3.1.-A of the National Building Code 2023 Alberta Edition.
"""
import re

import poche_types as T
import poche_wall_library as L
import poche_wall_marks as M

LEFT_EMPTY = re.compile(r"stc|fire|frr|\bnotes\b|description|comment|keynote|\bcost\b|\burl\b|image", re.I)   # these tell about the wall it starts from
RATED = re.compile(r"stc|fire|frr", re.I)
STUD = re.compile(r"stud|furring|channel|track|framing", re.I)
BOARD = re.compile(r"gypsum|gyp\b|board", re.I)
SOFT = re.compile(r"insul", re.I)
ROWS = {(3, u"e"): (35, u"S1c"), (3, u"f"): (39, u"S1b"), (3, u"g"): (37, u"S2f"), (3, u"h"): (44, u"S2b"), (3, u"j"): (42, u"S3h"), (3, u"k"): (51, u"S3b"),
        (4, u"e"): (38, u"S4d"), (4, u"f"): (47, u"S4b"), (4, u"g"): (42, u"S5f"), (4, u"h"): (52, u"S5b"), (4, u"j"): (45, u"S6h"), (4, u"k"): (55, u"S6b"),
        (5, u"e"): (41, u"S7b"), (5, u"f"): (51, u"S7a"), (5, u"g"): (45, u"S8c"), (5, u"h"): (55, u"S8a"), (5, u"j"): (49, u"S9d"), (5, u"k"): (59, u"S9a")}
CODE = u"NBC2023(AE) [%s] TABLE 9.10.3.1.-A"
SPACED = re.compile(r"(?<![\d.])40[06](?![\d.])")                               # the rows are the ones for studs at 400 mm
FILLED = {3: 65, 4: 89, 5: 150}                                                 # mm of insulation that a row with insulation asks for


def _lines(t):
    return [x.strip() for x in L.note(t).split(u"\n")]


def _size(mm):
    return re.compile(r"(?<![\d.])%s(?![\d.])" % re.escape(T.number(mm)))


def _is_stud(line, mm):
    return bool(STUD.search(line) and _size(mm).search(line) and not BOARD.search(line))


def _boards(r):
    """[board layers before the stud], [after it]"""
    kinds = [L.material_kind(x["material"]) for x in r.t["layers"]]
    at = kinds.index(u"stud")
    return [x for x, k in zip(r.t["layers"][:at], kinds) if k == u"board"], [x for x, k in zip(r.t["layers"][at:], kinds[at:]) if k == u"board"]


def _parts(r):
    """(what comes before the mark in the name, what comes after it), or None when the mark is not a part of the name"""
    parts = r.name.split(u"_")
    if r.mark not in parts:
        return None
    at = parts.index(r.mark)
    return parts[:at], parts[at + 1:]


def _name_part(r, mm, soft=False):
    """the piece of the name for a layer of this thickness, or the one for insulation"""
    for piece in (_parts(r) or ([], []))[1]:
        if SOFT.search(piece) if soft else re.match(r"(?:\d+ ?x ?)?%s(?![\d.])" % re.escape(T.number(mm)), piece):
            return re.sub(r"^\d+ ?x ?", u"", piece)
    return None


def _first(values):
    for v in values:
        if v:
            return v
    return None


def _twice(line, rows):
    """how these walls write two of this board"""
    for r in rows:
        for said in _lines(r.t):
            if re.match(r"2\b", said) and said.lower().endswith(line.lower()) and len(said) > len(line):
                return said
    return u"2 LAYERS " + line


def _field(start, near, *words):
    """the typed field of this project's walls whose name holds these words: the one most walls fill in, and that the start has too"""
    many = {}
    for r in near:
        for k in r.t.get("texts", []):
            if all(w in k.lower() for w in words) and r.t["params"].get(k):
                many[k] = many.get(k, 0) + 1
    has = set(start.t["params"]) | set(start.t.get("empty", []))
    return _first(sorted((k for k in many if k in has), key=lambda k: (-many[k], k)))


def _sound(start, rows, n, letter, layers, stud_line):
    """({field: text}, (STC, row, what that row asks for)), or ({}, None) when the code has no row for exactly this wall"""
    ours = [r for r in rows if r.is_here]
    value, reference = _field(start, ours, u"stc", u"rating"), _field(start, ours, u"stc", u"reference")
    boards = [x for x in layers if L.material_kind(x["material"]) == u"board"]
    if (n, letter) not in ROWS or not value or not reference or not SPACED.search(stud_line or u"") or [x for x in boards if not 15.8 <= x["mm"] <= 16]:
        return {}, None
    stc, row = ROWS[(n, letter)]
    asks = u"15.9 mm Type X board on every layer" + (u", and insulation that fills the stud space (%d mm)" % FILLED[n] if M.built(letter)[1] else u"")
    return {value: u"%d" % stc, reference: CODE % row}, (stc, row, asks)


def missing(some, rows):
    """True when none of these walls is without a rating"""
    return not [i for i in some or [] if M.hours(rows[i].t) is None]


def make(rows, n, letter):
    """(the wall as a Row that starts from another one, None), or (None, why it can't be worked out)"""
    (a, b), soft = M.built(letter)
    mark = u"P%d%s" % (n, letter)
    ours = [r for r in rows if r.is_here and not L.rating(r.t) and M.hours(r.t) is None and M.place(r) and _parts(r)
            and len(_boards(r)[0] + _boards(r)[1]) + 1 == len(r.t["layers"])]            # only a stud and boards: anything else would be a guess
    same = [r for r in ours if M.place(r)[0] == n]
    if not same:
        return None, u"This project has no P%d wall without a rating to start from. Bring one in first." % n
    if [r for r in rows if r.is_here and r.mark == mark]:
        return None, u"%s is in this project already, but built in another way." % mark

    def far(r):
        (x, y), its = M.built(M.place(r)[1])
        return abs(x - a) + abs(y - b), its != soft, T.natural(r.mark), T.natural(r.name)
    same.sort(key=far)
    start = same[0]
    near = same + [r for r in ours if r not in same]
    stud = [x for x in start.t["layers"] if L.material_kind(x["material"]) == u"stud"][0]
    outer = inner = None
    if a:
        donor = _first(r for r in near if _boards(r)[0] or _boards(r)[1])
        if donor is None:
            return None, u"This project has no wall with a board to copy it from. Bring one in first."
        first, second = _boards(donor)
        outer = (first or second)[0]
        both = _first(r for r in near if _boards(r)[1] and _boards(r)[0] and _boards(r)[1][0]["material"] == outer["material"] and _boards(r)[1][0]["mm"] == outer["mm"])
        inner = _boards(both)[1][0] if both else outer
    layers = [dict(outer) for _ in range(a)] + [dict(stud)] + [dict(inner) for _ in range(b)]

    # the name, in the pieces these walls use
    before, _ = _parts(start)
    stud_name = _name_part(start, stud["mm"])
    board_name = _first(_name_part(r, outer["mm"]) for r in near) if a else None
    soft_name = _first(_name_part(r, 0, True) for r in near if L.insulated(r.t)) if soft else None
    if not stud_name or (a and not board_name) or (soft and not soft_name):
        return None, u"The names of the other walls are not written in a way Poch\u00e9 can follow."
    side = lambda many: [(u"%dx" % many if many > 1 else u"") + board_name] if many else []
    name = u"_".join(before + [mark] + side(a) + [stud_name] + side(b) + ([soft_name] if soft else []))
    if [r for r in rows if r.is_here and r.name.lower() == name.lower()]:
        return None, u"A wall with the name %s is here already." % name

    # the note, in the lines these walls use
    field = _first(k for k in sorted(start.t["params"]) if u"wall assembly" in k.lower())
    params = dict((k, v) for k, v in start.t["params"].items() if not LEFT_EMPTY.search(k))
    params[u"Type Name"], params[u"Type Mark"] = name, mark
    said, fresh, stud_line = _lines(start.t), [], None
    if field:
        lines = lambda fits: _first(x for r in near for x in _lines(r.t) if fits(x))
        stud_line = _first(x for x in said if _is_stud(x, stud["mm"]))
        board_line = lines(lambda x: BOARD.search(x) and _size(outer["mm"]).search(x) and not re.match(r"2\b(?!\d)", x) and not STUD.search(x)) if a else None
        soft_line = lines(lambda x: SOFT.search(x)) if soft else None
        if not stud_line or (a and not board_line) or (soft and not soft_line):
            return None, u"The notes of the other walls are not written in a way Poch\u00e9 can follow."
        two = _twice(board_line, rows) if a == 2 or b == 2 else None
        more = [x for x in said if x and not BOARD.search(x) and not SOFT.search(x) and not _is_stud(x, stud["mm"])]
        row = lambda many: [two if many == 2 else board_line] if many else []
        fresh = row(a) + [stud_line] + ([soft_line] if soft else []) + row(b) + more
        params[field] = u"\r\n".join(fresh)
    elif soft:
        return None, u"These walls have no note, so nothing would say that this one has insulation."
    more, sound = _sound(start, rows, n, letter, layers, stud_line)
    params.update(more)
    t = dict(start.t, name=name, type_mark=mark, fire_rating=u"", layers=layers, width=round(sum(x["mm"] for x in layers), 2), params=params, used={"count": 0},
             problems=[], texts=sorted(set([k for k in start.t.get("texts", []) if k in params] + list(more))), start=start.name, empty=[])
    for k in ("id", "uid"):
        t.pop(k, None)
    r = L.Row(t, L.NEW, start.of)
    r.start, r.field, r.sound, r.write = start, field, sound, dict(more, **({field: params[field]} if field else {}))
    if M.place(r) != (n, letter):                          # read back the same way as every other wall
        return None, u"Poch\u00e9 could not work this one out."
    r.empty = [k for k in sorted(set(list(start.t["params"]) + list(start.t.get("empty", []))), key=T.natural) if LEFT_EMPTY.search(k) and k not in more]
    return r, None


def preview(rows):
    """(question, words, detail) before they are made. One wall is told in full, several get a few lines each"""
    if len(rows) > 1:
        return _several(rows)
    r = rows[0]
    lines = [u"Name:   " + r.name, u"Mark:   " + r.mark, u"", u"Layers, %s mm in all:" % T.number(r.t["width"])]
    lines += [u"   %s   %s" % (T.number(x["mm"]), x["material"]) for x in r.t["layers"]]
    if r.field:
        lines += [u"", u"%s:" % r.field] + [u"   " + x for x in _lines(r.t)]
    if r.sound:
        lines += [u"", u"STC:    %d, from row %s of the 2023 Alberta code" % r.sound[:2], u"   The row asks for %s." % r.sound[2]]
    lines += [u"", u"The rest is the same as in %s." % r.start.mark]
    if r.empty:
        lines += [u"", u"Left empty, for you to fill in:", u"   " + u", ".join(r.empty)]
    return (u"Make %s in this project?" % r.mark, u"Worked out from your other walls, starting from %s. It has no fire rating%s. One undo takes it back." % (r.start.mark, u"" if r.sound else u" and no STC"), u"\n".join(lines))


def _several(rows):
    lines = []
    for r in rows:
        board = u" + ".join(u"%s %s" % (T.number(x["mm"]), x["material"]) for x in r.t["layers"])
        lines += [u"%s   %s" % (r.mark, r.name), u"   Layers: %s = %s mm" % (board, T.number(r.t["width"]))]
        lines += [u"   With insulation, in the note"] if L.insulated(r.t) else []
        lines += [u"   STC: %s" % (u"%d, code row %s" % r.sound[:2] if r.sound else u"left empty"), u"   The rest as in %s" % r.start.mark, u""]
    coded = [r for r in rows if r.sound]
    if coded:
        lines += [u"The STC is from the 2023 Alberta code. Its rows ask for 15.9 mm Type X board on every layer."]
        lines += [u"With insulation, it has to fill the stud space: %s." % u", ".join(
            u"%d mm in a %d stud" % (FILLED[n], L.STUDS[n]) for n in sorted(set(M.place(r)[0] for r in coded if L.insulated(r.t))))] if [r for r in coded if L.insulated(r.t)] else []
        lines += [u""]
    empty = sorted(set(k for r in rows for k in r.empty if not (u"stc" in k.lower() and r.sound)), key=T.natural)
    if empty:
        lines += [u"Left empty where the wall has nothing for it:", u"   " + u", ".join(empty)]
    return u"Make these %d walls in this project?" % len(rows), u"Worked out from your other walls. None gets a fire rating. One undo takes them all back.", u"\n".join(lines)


def after(rows, checked):
    """(title, words, detail). checked = [(name, [what is wrong])] from reading them again"""
    wrong = [w for _, some in checked for w in some]
    if len(rows) > 1:
        odd = len([1 for _, some in checked if some])
        return (u"%d walls are made" % len(rows), u"Poch\u00e9 read them again: %s One undo takes them all back." % (
            u"all are as in the preview." if not odd else u"look at the %d marked below." % odd),
            u"\n".join(u"%s   %s" % (u"LOOK" if some else u"OK", name) + u"".join(u"\n      " + w for w in some) for name, some in checked))
    r = rows[0]
    return (u"%s is made" % r.mark, u"Poch\u00e9 read it again: %s One undo takes it back." % (u"it is as in the preview." if not wrong else u"look at what is below."),
            u"\n".join([r.name] + wrong))
