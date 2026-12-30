# -*- coding: utf-8 -*-
"""Works out a partition that no project has, from the ones that are there: its layers, name, mark and note. Only plain data and
words. Nothing is made here: lib/poche_wall_library_revit.py does that, after a preview.

It starts from this project's own nearest wall with the same stud and no rating. The board, the insulation and the way to write
them come from this project's walls too. A rating, a fire reference and an STC are never worked out: they stay empty.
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
    said, fresh = _lines(start.t), []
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
    t = dict(start.t, name=name, type_mark=mark, fire_rating=u"", layers=layers, width=round(sum(x["mm"] for x in layers), 2), params=params, used={"count": 0},
             problems=[], texts=[k for k in start.t.get("texts", []) if k in params], start=start.name, empty=[])
    for k in ("id", "uid"):
        t.pop(k, None)
    r = L.Row(t, L.NEW, start.of)
    r.start, r.field = start, field
    if M.place(r) != (n, letter):                          # read back the same way as every other wall
        return None, u"Poch\u00e9 could not work this one out."
    r.empty = [k for k in sorted(set(list(start.t["params"]) + list(start.t.get("empty", []))), key=T.natural) if LEFT_EMPTY.search(k)]
    return r, None


def preview(r):
    """(question, words, detail) before it is made"""
    lines = [u"Name:   " + r.name, u"Mark:   " + r.mark, u"", u"Layers, %s mm in all:" % T.number(r.t["width"])]
    lines += [u"   %s   %s" % (T.number(x["mm"]), x["material"]) for x in r.t["layers"]]
    if r.field:
        lines += [u"", u"%s:" % r.field] + [u"   " + x for x in _lines(r.t)]
    lines += [u"", u"The rest is the same as in %s." % r.start.mark]
    if r.empty:
        lines += [u"", u"Left empty, for you to fill in:", u"   " + u", ".join(r.empty)]
    return (u"Make %s in this project?" % r.mark, u"Worked out from your other walls, starting from %s. It has no fire rating and no STC. One undo takes it back." % r.start.mark, u"\n".join(lines))


def after(r, checked):
    """(title, words, detail). checked = [(name, [what is wrong])] from reading it again"""
    wrong = [w for _, some in checked for w in some]
    return (u"%s is made" % r.mark, u"Poch\u00e9 read it again: %s One undo takes it back." % (u"it is as in the preview." if not wrong else u"look at what is below."),
            u"\n".join([r.name] + wrong))
