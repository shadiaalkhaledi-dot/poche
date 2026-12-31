# -*- coding: utf-8 -*-
"""Detail sets without Revit: read them, find each note's code in the project, and plan the sheet.

A detail set is one file per door or wall type (poche-details/1), never in GitHub. It names the detail families, the
scale of each view and what each note points at. It holds the words of a note, never a project's code:

    {"format": "poche-details/1", "id", "name", "version",
     "notes": {key: {"text", "id" (in the keynote bank, only a hint), "group"}},
     "views": [{"title", "family", "type", "scale", "box": [left, right, bottom, top],
                "notes": [{"note": key, "at": [x, y], "side": "L|R|TL|TR|BL|BR", "part": [family, type]}],
                "sketch": [{"d": path, "w": pen, "dash": true, "fill": "#RRGGBB"}]}]}

part is the nested family the note is about; without it the note needs the keynote point. A keynote sits on a family's
type, so one part can't have two notes. box and at are model mm from the family's own origin. sketch is in paper mm, from the upper left of the box, downwards.
Leaders are straight (L, R) or have one square corner (T, B: up or down first, then left or right to the note).
Sheets are in paper mm from the lower left, like Revit's. Runs on IronPython 2.7 and CPython 3.
"""
import io
import itertools
import json
import math
import os

import poche_keynotes as K
from poche_printsets import bad_chars

FORMAT = u"poche-details/1"
CUT_IN, CUT_OVER, CUT_DEEP = 3.0, 3.0, 8.0         # paper mm: a break line inside the cut end, past the drawing, and how deep it hides
TURNS = {u"T": 0, u"L": 90, u"B": 180, u"R": 270}
LEAD, STUB, TAG, ROW = 8.0, 4.0, 12.0, 4.5      # paper mm: leader past the drawing, to the note, a note's width, notes apart
GAP, EDGE, TITLE, STRIP = 8.0, 12.0, 14.0, 0.2  # between views, at the sheet's edge, a view's title, share kept for the title block
PAD, SPACE = 6.0, 15.0                          # inside a title block's cell; between details without cells
HEAD, OVER, OFF_LINE = 22.0, 0.25, 5.0          # in a cell: height kept for the title, how far the last column may run over, a leader from a box line
LIST_WIDTH, LIST_ROW = 80.0, 7.0                # the keynote list
SIDES = (u"L", u"R", u"TL", u"TR", u"BL", u"BR")
FOUND, MISSING, OFF = u"found", u"missing", u"off"
RETIRED = u"X"
UNTICKED = u"#off"                              # beside the words a person changed: the notes they don't want
CLOSE_FROM = 0.6                                # how close a note must be to offer it
PART, POINT = u"part", u"point"                 # what a keynote is on: the part itself, or the keynote point


# ---- the file ------------------------------------------------------------------------------
def _number(*values):
    """plain finite numbers? Python 2 compares anything with anything, so a word would pass a < b."""
    return all(isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < 1e7 for x in values)


def _text(*values):
    return all(isinstance(x, type(u"")) and x.strip() for x in values)


def faults(s):
    """what is wrong with a set, in words. Empty when it can be used."""
    if not isinstance(s, dict) or s.get(u"format") != FORMAT:
        return [u"It isn't a detail file this Poch\u00e9 can read."]
    out = []
    try:
        titles = [v[u"title"] for v in s[u"views"]]
        if not titles or not _text(s[u"id"], s[u"name"], *titles):
            return [u"It has no name or no details, or a detail has no title."]
        if len(set(titles)) != len(titles):
            out.append(u"Two details have the same title.")
        if any(bad_chars(x) for x in [s[u"name"]] + titles):
            out.append(u"Its name or a title has a character that Revit doesn't take in a view's name.")
        if not _number(s[u"version"]):
            out.append(u"Its version isn't a number.")
        about = {}
        for v in s[u"views"]:
            if not _number(v[u"scale"]) or v[u"scale"] != int(v[u"scale"]) or not 1 <= v[u"scale"] <= 24000:
                out.append(u"%s: Revit takes only whole numbers for a scale, not 1 : %s." % (v[u"title"], v[u"scale"]))
                continue
            x0, x1, y0, y1 = v[u"box"]
            if not (_number(x0, x1, y0, y1) and x0 < x1 and y0 < y1 and _text(v[u"family"], v[u"type"])):
                out.append(u"%s: its size, family or type is missing." % v[u"title"])
                continue
            if not all(_text(p[u"d"], p.get(u"fill") or u"none") and _number(p.get(u"w") or 0) for p in v.get(u"sketch") or []):
                out.append(u"%s: its small picture can't be drawn." % v[u"title"])
            for n in v[u"notes"]:
                x, y = n[u"at"]
                if not _text(*s[u"notes"][n[u"note"]].get(u"also") or []):
                    out.append(u"The note %s has other words that can't be read." % n[u"note"])
                if n[u"side"] not in SIDES or not _text(s[u"notes"][n[u"note"]][u"text"]) or not _number(x, y) or not (x0 <= x <= x1 and y0 <= y <= y1):
                    out.append(u"%s: the note %s has no words or points outside the detail." % (v[u"title"], n[u"note"]))
                if n.get(u"part"):
                    family, kind = n[u"part"]
                    if not _text(family, kind):
                        out.append(u"%s: the part of the note %s has no name." % (v[u"title"], n[u"note"]))
                        continue
                    if about.setdefault((family, kind), n[u"note"]) != n[u"note"]:
                        out.append(u"%s, %s has two notes: %s and %s." % (family, kind, about[(family, kind)], n[u"note"]))
            if not out:
                out += [u"%s: %s" % (v[u"title"], x) for x in clashes(v) + covered(v)]
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError) as ex:
        out.append(u"Something is missing in it: %s." % ex)
    return out


def read_sets(folders):
    """([set], [(file name, what is wrong)]). folders: [(folder, start of the file names)]. The highest version of an id
    wins, then the newest file."""
    best, bad = {}, []
    for folder, start in folders:
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if not (name.lower().startswith(start.lower()) and name.lower().endswith(u".json")):
                continue
            try:
                with io.open(path, encoding="utf-8-sig") as f:
                    s = json.load(f)
                wrong = faults(s)
            except (IOError, OSError, ValueError) as ex:
                wrong = [u"It can't be read: %s." % ex]
            if wrong:
                bad.append((name, wrong[0]))
                continue
            rank = (s[u"version"], os.path.getmtime(path))
            if s[u"id"] not in best or rank > best[s[u"id"]][0]:
                best[s[u"id"]] = (rank, s)
    return sorted([s for _, s in best.values()], key=lambda s: s[u"name"].lower()), bad


# ---- leaders -------------------------------------------------------------------------------
def leader(view, note):
    """(start, corner or None, end, middle of the note), in the family's mm."""
    (x, y), side, s = note[u"at"], note[u"side"], float(view[u"scale"])
    x0, x1, y0, y1 = view[u"box"]
    if side in (u"L", u"R"):
        way = -1 if side == u"L" else 1
        end = ((x0 if way < 0 else x1) + way * LEAD * s, y)
        return (x, y), None, end, (end[0] + way * TAG / 2 * s, y)
    level = y1 + LEAD * s if side[0] == u"T" else y0 - LEAD * s
    way = -1 if side[1] == u"L" else 1
    end = (x + way * STUB * s, level)
    return (x, y), (x, level), end, (end[0] + way * TAG / 2 * s, level)


def _pieces(view, note):
    a, corner, b, _ = leader(view, note)
    return [(a, b)] if corner is None else [(a, corner), (corner, b)]


def _cross(p, q):
    """two level or upright lines that touch."""
    (ax, ay), (bx, by) = p
    (cx, cy), (dx, dy) = q
    return max(min(ax, bx), min(cx, dx)) <= min(max(ax, bx), max(cx, dx)) and \
        max(min(ay, by), min(cy, dy)) <= min(max(ay, by), max(cy, dy))


def clashes(view, wide=TAG, high=ROW):
    """notes that would lie on each other, and leaders that would cross. wide, high: a note's box in paper mm."""
    out, notes, s = [], view[u"notes"], float(view[u"scale"])

    def room(n):                                               # where the words lie, on paper
        x, y = leader(view, n)[3]
        return x / s - wide / 2, x / s + wide / 2, y / s - high / 2, y / s + high / 2
    for i, a in enumerate(notes):
        for b in notes[i + 1:]:
            p, q = room(a), room(b)
            if p[0] < q[1] and q[0] < p[1] and p[2] < q[3] - 0.01 and q[2] < p[3] - 0.01:
                out.append(u"the notes %s and %s lie on each other." % (a[u"note"], b[u"note"]))
            elif any(_cross(m, n) for m in _pieces(view, a) for n in _pieces(view, b)):
                out.append(u"the leaders of %s and %s cross." % (a[u"note"], b[u"note"]))
    return out


class Break(object):
    """one break line: the side of the drawing that is cut, the middle of the line, how far to turn it (degrees, counted from one
    that hides what is above it), its length, and how deep it hides. All in the family's mm."""
    def __init__(self, side, at, wide, deep, cut, span):
        self.cut, self.span = cut, span                              # where the drawing ends, and from where to where
        self.side, self.at, self.turn, self.wide, self.deep = side, at, TURNS[side], wide, deep

    def hides(self):
        """(left, right, bottom, top) of what it covers."""
        (x, y), w, d = self.at, self.wide / 2.0, self.deep
        return {u"T": (x - w, x + w, y, y + d), u"B": (x - w, x + w, y - d, y), u"L": (x - d, x, y - w, y + w), u"R": (x, x + d, y - w, y + w)}[self.side]


    def done_by(self, box, near):
        """does something with this box (left, right, bottom, top) hide the whole end already? near: mm that it may be short."""
        along, out = (box[:2], box[2:]) if self.side in (u"T", u"B") else (box[2:], box[:2])
        return along[0] <= self.span[0] + near and along[1] >= self.span[1] - near and out[0] <= self.cut + near and out[1] >= self.cut - near


def breaks(view):
    """[Break] of a detail. Its file gives the cut ends: {"side": T, B, L or R, "at": where, "from", "to"}. The line sits a bit inside,
    so it hides the end itself, and runs a bit past the drawing."""
    out, s = [], float(view[u"scale"])
    for c in view.get(u"cuts") or []:
        side, a, b = c[u"side"], float(c[u"from"]), float(c[u"to"])
        inside, middle = c[u"at"] - (CUT_IN if side in (u"T", u"R") else -CUT_IN) * s, (a + b) / 2
        out.append(Break(side, (middle, inside) if side in (u"T", u"B") else (inside, middle), abs(b - a) + 2 * CUT_OVER * s, CUT_DEEP * s,
                         c[u"at"], (min(a, b), max(a, b))))
    return out


def covered(view):
    """the notes that a break line would hide: their words, their leader, or what they point at."""
    out, s = [], float(view[u"scale"])
    for k in breaks(view):
        left, right, low, high = k.hides()
        for n in view[u"notes"]:
            a, corner, b, (mx, my) = leader(view, n)
            spots = [(min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1])) for p, q in _pieces(view, n)]
            spots.append((mx - TAG / 2 * s, mx + TAG / 2 * s, my - ROW / 2 * s, my + ROW / 2 * s))
            if any(x0 < right and left < x1 and y0 < high and low < y1 for x0, x1, y0, y1 in spots):
                out.append(u"the break line at side %s would hide the note %s." % (k.side, n[u"note"]))
    return out


def outline(view):
    """(left, right, below, above): what the notes add round the drawing, in paper mm."""
    s, (x0, x1, y0, y1) = float(view[u"scale"]), view[u"box"]
    ends = [leader(view, n) for n in view[u"notes"]]
    xs = [e[3][0] / s + k for e in ends for k in (-TAG / 2, TAG / 2)] + [x0 / s, x1 / s]
    ys = [e[3][1] / s + k for e in ends for k in (-ROW / 2, ROW / 2)] + [y0 / s, y1 / s]
    return x0 / s - min(xs), max(xs) - x1 / s, y0 / s - min(ys), max(ys) - y1 / s


def size(view):
    """width and height on paper, with its notes."""
    s, (x0, x1, y0, y1), (l, r, b, t) = float(view[u"scale"]), view[u"box"], outline(view)
    return (x1 - x0) / s + l + r, (y1 - y0) / s + b + t


# ---- notes ---------------------------------------------------------------------------------
plain = K.plain                                 # how the Keynotes tool compares two notes


def open_notes(entries):
    """[(code, text)] a tag may show. entries: [(code, text, code of its title)]. Titles are left out, and so are rows with
    only an X, which a project keeps for codes it has retired."""
    parents = set(p for _, _, p in entries if p)
    rows = [(c, _bare(t)) for c, t, _ in entries if c and c not in parents]
    return [(c, t) for c, t in rows if plain(t) not in (u"", RETIRED)]


def _bare(text):
    """a text that Excel put in quotes, because of a comma in it, without them."""
    t = (text or u"").strip()
    return t[1:-1].replace(u'""', u'"') if len(t) > 1 and t[0] == t[-1] == u'"' else text


class Match(object):
    """a note's words, its state, the project's code when it has one, and otherwise the close notes: [(code, text)]."""
    def __init__(self, text, state, code=None, near=()):
        self.text, self.state, self.code, self.near = text, state, code, list(near)


def words_of(s, key, mine=None):
    """what a note says: what a person made of it in this model, else the file's words."""
    return (mine or {}).get(key, s[u"notes"][key][u"text"])


def code_for(text, table):
    """the project's code for these words, or None. table: open_notes(...)"""
    words = plain(text)
    return next((c for c, t in table if plain(t) == words), None) if words else None


def match(s, keys, table, mine=None):
    """{note key: Match}. mine: Memory.of(...). A note without words, or one that was unticked, is left off."""
    out = {}
    for key in keys:
        text = words_of(s, key, mine)
        code = code_for(text, table)
        for other in [] if code or key in (mine or {}) else s[u"notes"][key].get(u"also") or []:
            code = code or code_for(other, table)                # the same note in another project's words: those are used
            text = other if code and code_for(other, table) == code else text
        if not plain(text) or key in (mine or {}).get(UNTICKED, ()):
            out[key] = Match(text if plain(text) else s[u"notes"][key][u"text"], OFF)
        elif code:
            out[key] = Match(text, FOUND, code)
        else:
            out[key] = Match(text, MISSING, None, [(c, t) for _, _, c, t in K.closest(plain(text), table, 2, CLOSE_FROM)])
    return out


def to_add(s, matches):
    """[{"text", "group", "prefix"}] for the keynote file, each wording once."""
    out, seen = [], set()
    for key in sorted(matches):
        m = matches[key]
        if m.state == MISSING and plain(m.text) not in seen:
            seen.add(plain(m.text))
            out.append({u"text": K.clean(m.text), u"group": s[u"notes"][key].get(u"group") or u"", u"prefix": u""})
    return out


def keys_of(views):
    """the notes these views use, each once, in order."""
    out = []
    for v in views:
        for n in v[u"notes"]:
            if n[u"note"] not in out:
                out.append(n[u"note"])
    return out


class Memory(object):
    """what a person changed, per model and detail file: {model: {set id: {note key: words, UNTICKED: [note key]}}}."""
    def __init__(self, path):
        self.path, self.data = path, {}
        try:
            with io.open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (IOError, OSError, ValueError):
            pass

    def of(self, model, s):
        return dict(self.data.get(model, {}).get(s[u"id"], {}))

    def keep(self, model, s, words, ticks=None):
        """words: {note key: text}, ticks: {note key: is it wanted}. Only what differs from the file is kept."""
        mine = self.of(model, s)
        off = [k for k in mine.pop(UNTICKED, []) if k not in (ticks or {})] + sorted(k for k, on in (ticks or {}).items() if not on)
        if off:
            mine[UNTICKED] = off
        for key, text in words.items():
            mine.pop(key, None)
            if text != s[u"notes"][key][u"text"]:
                mine[key] = text
        self.data.setdefault(model, {})[s[u"id"]] = mine
        write_json(self.path, self.data)


class Locks(object):
    """which models may get new notes from Poché: {model: true}. Every other one is only read: that is the start for a model."""
    def __init__(self, path):
        self.path, self.data = path, Memory(path).data

    def locked(self, model):
        return self.data.get(model) is not True

    def keep(self, model, locked):
        if locked != self.locked(model):
            self.data[model] = not locked
            write_json(self.path, self.data)


def write_json(path, data):
    write_text(path, json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True))


def write_text(path, text):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(u"" + text)


# ---- the sheet -----------------------------------------------------------------------------
def _free(box, taken, sheet):
    return box[0] >= EDGE - 0.01 and box[1] >= EDGE - 0.01 and box[2] <= sheet[0] * (1 - STRIP) + 0.01 and \
        box[3] <= sheet[1] - EDGE + 0.01 and \
        not any(box[0] < t[2] + GAP - 0.01 and t[0] - GAP + 0.01 < box[2] and box[1] < t[3] + GAP - 0.01 and
                t[1] - GAP + 0.01 < box[3] for t in taken)


def pack(sizes, taken, sheet):
    """places boxes on a sheet from the upper left, clear of what is there. [(left, bottom, right, top, on the sheet)].
    Other orders are tried when one has no room. What still has none is put to the right of the sheet, for a person to move."""
    count, best = len(sizes), None
    for order in itertools.permutations(range(count)) if count <= 5 else [tuple(range(count))]:
        spots = _pack([sizes[i] for i in order], taken, sheet)
        left_out = sum(1 for b in spots if not b[4])
        if best is None or left_out < best[0]:
            best = (left_out, dict(zip(order, spots)))
        if not left_out:
            break
    return [best[1][i] for i in range(count)] if best else []


def _pack(sizes, taken, sheet):
    taken, out, beside = list(taken), [], sheet[1]
    for w, h in sizes:
        lefts = sorted(set([EDGE] + [t[2] + GAP for t in taken]))
        tops = sorted(set([sheet[1] - EDGE] + [t[1] - GAP for t in taken]), reverse=True)
        spots = [(x, y - h, x + w, y) for y in tops for x in lefts]
        spot = next((b for b in spots if _free(b, taken, sheet)), None)
        if spot:
            taken.append(spot)
            out.append(spot + (True,))
        else:
            left = sheet[0] + 3 * GAP
            out.append((left, beside - h, left + w, beside, False))
            beside -= h + GAP
    return out


def long_lines(lines, sheet):
    """([x of the long upright lines], [y of the long level ones]). A line may be drawn in pieces."""
    across, down = {}, {}
    for x0, y0, x1, y1 in lines:
        if abs(x0 - x1) < 0.1:
            across[round(x0, 0)] = across.get(round(x0, 0), 0) + abs(y1 - y0)
        elif abs(y0 - y1) < 0.1:
            down[round(y0, 0)] = down.get(round(y0, 0), 0) + abs(x1 - x0)
    return sorted(x for x, n in across.items() if n >= 0.6 * sheet[1]), sorted(y for y, n in down.items() if n >= 0.5 * sheet[0])


def border(lines, sheet):
    """(left, bottom, right, top) of the widest area between the long lines, or None. For a title block without cells."""
    out = []
    for values in long_lines(lines, sheet):
        gaps = [(b - a, a, b) for a, b in zip(values, values[1:])]
        if not gaps or max(gaps)[0] < 100:
            return None
        out.append(max(gaps)[1:])
    return out[0][0], out[1][0], out[0][1], out[1][1]


def from_three(a, b, c, sheet):
    """the cells of a title block, or None. a: the upper left corner of all of them, b: the lower right corner of the first,
    c: the lower right corner of all. b only tells how many there are, so a click that is a little off doesn't add up."""
    out = []
    for first, one, last in ((a[0], b[0], c[0]), (-a[1], -b[1], -c[1])):
        if one - first < 60 or last - first < one - first - 5:
            return None
        n = int(round((last - first) / float(one - first)))
        if abs((last - first) / float(n) - (one - first)) > 0.15 * (one - first):
            return None
        out.append(((last - first) / float(n), n))
    if min(a[0], c[1]) < 0 or c[0] > sheet[0] or a[1] > sheet[1]:
        return None
    return a[0], a[1], out[0][0], out[1][0], out[0][1], out[1][1]


def grid(lines, sheet):
    """the title block's own cells: (left, top, cell width, cell height, how many across, how many down), or None.
    lines: [(x0, y0, x1, y1)] of the title block, from the sheet's lower left."""
    xs, ys = [_even(v) for v in long_lines(lines, sheet)]
    if not xs or not ys:
        return None
    return (xs[0], ys[-1], (xs[-1] - xs[0]) / (len(xs) - 1.0), (ys[-1] - ys[0]) / (len(ys) - 1.0), len(xs) - 1, len(ys) - 1)


def _even(values):
    """the longest run with the same step, of three lines or more and at least 60 mm apart."""
    best = []
    for i, a in enumerate(values):
        for b in values[i + 1:]:
            if b - a < 60:
                continue
            run = [a, b]
            while True:
                near = [v for v in values if abs(v - run[-1] - (b - a)) <= 1.5]
                if not near:
                    break
                run.append(near[0])
            if len(run) > max(2, len(best)):
                best = run
    return best


def extent(view):
    """(left, bottom, right, top) on paper from the family's own origin, with its notes and title."""
    s, (x0, x1, y0, y1), (l, r, b, t) = float(view[u"scale"]), view[u"box"], outline(view)
    return x0 / s - l, y0 / s - b - TITLE, x1 / s + r, y1 / s + t


def _clear(boxes, area, taken):
    return all(b[0] >= area[0] - 0.1 and b[1] >= area[1] - 0.1 and b[2] <= area[2] + 0.1 and b[3] <= area[3] + 0.1 and
               not any(b[0] < t[2] and t[0] < b[2] and b[1] < t[3] and t[1] < b[3] for t in taken) for b in boxes)


def middle(room, wide):
    """the left of something this wide, centred in its room. What is wider starts inside the left line and runs over the right."""
    return room[0] + max(PAD, (room[2] - room[0] - wide) / 2.0)


def aside(leaders, lines, least):
    """how far to move sideways, as little as it takes, so that no upright leader lies on or beside a box line. least: the
    furthest to the left (0 or less). 0 when nothing near helps."""
    for n in range(0, 41):
        for d in (-n * 0.5, n * 0.5):
            if d >= least and all(abs(x + d - line) >= OFF_LINE for x in leaders for line in lines):
                return d
    return 0.0


def upright(view):
    """x of each note's upright leader, in paper mm from the family's own origin."""
    return [n[u"at"][0] / float(view[u"scale"]) for n in view[u"notes"] if n[u"side"] not in (u"L", u"R")]


def level(room):
    """the height of a drawing's middle in its room: above the title, which always sits at the bottom."""
    return (room[1] + HEAD + room[3] - PAD) / 2.0


def arrange(pieces, sheet, taken, cells=None, start=None, border=None):
    """details in columns of two, in the order of the detail file.
    In the title block's cells when they are known: each drawing with its keynotes centred, its title at the bottom of its
    room. The next detail shares the box when both fit above each other at the same scale. Drawings of one scale in a column
    stay lined up and are centred as one. The last column may run over its right line by OVER of a box.
    Else with even gaps, lined up on the drawings' left edge, tops level.
    pieces: [(extent, left edge of the drawing from the origin, scale) or None]. start: (left, top) to try first.
    border: the drawing area, for a title block without cells.
    Returns ([origin or None], [the room (left, bottom, right, top) of each or None], [[what is centred as one]] or None
    without cells), or None when there is no room."""
    got = _in_cells(pieces, taken, cells) if cells else None
    if got:
        return got
    columns = [[i for i in (n, n + 1) if i < len(pieces) and pieces[i]] for n in range(0, len(pieces), 2)]
    area = (EDGE, EDGE, sheet[0] * (1 - STRIP), sheet[1] - EDGE)
    if border:
        area = (border[0] + PAD, border[1] + PAD, border[2] - PAD, border[3] - PAD)
        start = start if start and start[0] >= area[0] and start[1] <= area[3] else None
    starts = ([start] if start else []) + [(x, y) for y in sorted(set([area[3]] + [t[1] - SPACE for t in taken]), reverse=True)
                                           for x in sorted(set([area[0]] + [t[2] + SPACE for t in taken]))]
    for x, y in starts:
        origins, boxes, at = [None] * len(pieces), [], x
        for column in [c for c in columns if c]:
            first = min(pieces[i][0][0] - pieces[i][1] for i in column)
            width, low = max(pieces[i][0][2] - pieces[i][1] for i in column) - first, y
            for i in column:
                e, edge = pieces[i][:2]
                origins[i] = (at - first - edge, low - e[3])
                boxes.append((origins[i][0] + e[0], origins[i][1] + e[1], origins[i][0] + e[2], origins[i][1] + e[3]))
                low -= e[3] - e[1] + SPACE
            at += width + SPACE
        if _clear(boxes, area, taken):
            return origins, [area if p else None for p in pieces], None
    return None


def _in_cells(pieces, taken, cells):
    left, top, wide, high, nx, ny = cells
    area = (left, top - ny * high, left + nx * wide, top)

    def tall(i):
        e = pieces[i][0]
        return e[3] - e[1] - TITLE + HEAD + PAD
    groups = []                                                      # what shares a box
    for i, p in enumerate(pieces):
        g = groups[-1] if groups else []
        if p and g and all(pieces[k] and pieces[k][2] == p[2] for k in g) and sum(tall(k) for k in g + [i]) <= high:
            g.append(i)
        else:
            groups.append([i])
    columns = [[[i for i in g if pieces[i]] for g in groups[n:n + 2]] for n in range(0, len(groups), 2)]
    columns = [c for c in [[g for g in c if g] for c in columns] if c]
    for x, y in [(left + c * wide, top - r * high) for r in range(ny) for c in range(nx)]:
        origins, rooms, boxes, units, at = [None] * len(pieces), [None] * len(pieces), [], [], x
        for column in columns:
            mine = [[i for g in column for i in g if pieces[i][2] == s] for s in sorted(set(pieces[i][2] for g in column for i in g))]
            sides = [(min(pieces[i][0][0] - pieces[i][1] for i in u), max(pieces[i][0][2] - pieces[i][1] for i in u)) for u in mine]
            over = OVER * wide if column is columns[-1] else 0.0
            across = max(1, math.ceil((max(b - a for a, b in sides) + 2 * PAD - over - 0.01) / wide)) * wide
            low = y
            for g in column:
                total = sum(tall(i) for i in g)
                down = math.ceil((total - 0.01) / high) * high
                for i in g:
                    h = tall(i) + (down - total) / len(g)
                    rooms[i] = (at, low - h, at + across, low)
                    low -= h
            for u, (a, b) in zip(mine, sides):
                for i in u:
                    e, edge, _ = pieces[i]
                    origins[i] = (middle(rooms[i], b - a) - a - edge, level(rooms[i]) - (e[1] + TITLE + e[3]) / 2.0)
                    r = rooms[i]
                    boxes.append((r[0] + PAD, r[1] + PAD, max(r[2] - PAD, origins[i][0] + e[2]), r[3] - PAD))
            units += mine
            at += across
        if _clear(boxes, area, taken):
            return origins, rooms, units
    return None


def page(view):
    """a sheet just big enough for one view, to draw it on: for a detail that is on a sheet already."""
    w, h = size(view)
    return (w + 2 * EDGE) / (1 - STRIP) + 1, h + TITLE + 2 * EDGE + 1


class Plan(object):
    """what will be made: views (set view, name, box on the sheet or None), notes, and where the list goes."""
    def __init__(self, s, views, matches, sheet, taken, list_there):
        self.set, self.matches, self.sheet, self.taken = s, matches, sheet, list(taken)
        self.views, self.ways, self.why, self.there = list(views), None, [], 0
        self.again = 0                                       # keynotes whose part gets its lost code back
        self.absent = []                                     # details whose family isn't found, in words
        self.breaks = 0                                      # cut ends that get a break line
        self.recoded = 0                                     # parts whose code from another project is replaced
        self.said, self.unsure, self.updated = [], 0, 0      # for the report; blank after placing; blank ones taken away
        self.old, self.origins, self.notes = {}, {}, []      # for Placed: views that are there, where each origin goes, what to say
        self.rooms, self.loose = {}, {}                      # for Placed: the area each has to stay in; views that wait off the sheet
        self.codes = sorted(set(matches[k].code for k in keys_of(views) if matches[k].code))
        sizes = [(size(v)[0], size(v)[1] + TITLE) for v in views]
        self.list_new = bool(self.codes) and not list_there
        if self.list_new:
            sizes.append((LIST_WIDTH, LIST_ROW * (len(self.codes) + 2)))
        spots = pack(sizes, self.taken, sheet)
        self.spots = spots[:len(self.views)]
        self.list_spot = spots[-1] if self.list_new else None

    def name(self, view):
        return u"%s - %s" % (self.set[u"name"], view[u"title"])

    def tags(self, i):
        """[(which note, note, code)] of view i: what can be placed, once the trial said how."""
        if i in self.loose:
            return []
        out = [(k, n, self.matches[n[u"note"]].code) for k, n in enumerate(self.views[i][u"notes"])]
        return [x for x in out if x[2] and (self.ways is None or (i, x[0]) in self.ways)]

    def tag_count(self):
        return sum(len(self.tags(i)) for i in range(len(self.views)))

    def drawing(self, i):
        """left and top of view i's drawing on the sheet, without its notes."""
        l, _, _, t = outline(self.views[i])
        return self.spots[i][0] + l, self.spots[i][3] - t

    def centre(self, i):
        """middle of view i with its notes: where Revit is told to put it."""
        w, h = size(self.views[i])
        return self.spots[i][0] + w / 2, self.spots[i][3] - h / 2

    def fresh(self):
        """[(i, view)] that still has to be made."""
        return [(i, v) for i, v in enumerate(self.views) if i not in self.old]

    def beside(self):
        """titles of what has no room on the sheet."""
        return [v[u"title"] for v, b in zip(self.views, self.spots) if not b[4]] + \
            ([u"The keynote list"] if self.list_spot and not self.list_spot[4] else [])


class Placed(Plan):
    """the details of one set on a sheet that may hold some of them: those move, the others are made.
    here: what the sheet holds (size, taken, cells, border, old {title: (extent, scale)}, bare, start), and
    loose {title: (view, detail)}: views that are on no sheet yet. They are used, not made again. The keynote list is
    placed by hand, so it counts as something that is there."""
    def __init__(self, s, views, matches, here):
        scales = dict([(t, x[1]) for t, x in here.old.items()] + [(t, x[0].Scale) for t, x in here.loose.items()])
        views = [dict(v, scale=scales.get(v[u"title"], v[u"scale"])) for v in views]
        Plan.__init__(self, s, views, matches, here.size, [], True)
        self.taken = list(here.taken)
        self.old = dict((i, v[u"title"]) for i, v in enumerate(views) if v[u"title"] in here.old)
        self.loose = dict((i, v[u"title"]) for i, v in enumerate(views) if v[u"title"] in here.loose)
        order = [v[u"title"] for v in s[u"views"]]
        pieces, where = [None] * len(order), dict((v[u"title"], i) for i, v in enumerate(views))
        for v in views:
            e = here.old[v[u"title"]][0] if v[u"title"] in here.old else extent(v)
            if v[u"title"] in here.bare:                     # its keynotes are still to come, so it will grow
                e = tuple(f(p, q) for f, p, q in zip((min, min, max, max), e, extent(v)))
            pieces[order.index(v[u"title"])] = (e, v[u"box"][0] / float(v[u"scale"]), v[u"scale"])
        got = arrange(pieces, here.size, self.taken, here.cells, here.start, here.border)
        self.fits = got is not None
        if not self.fits:
            return
        for title, at, room in zip(order, got[0], got[1]):
            if at:
                self.origins[where[title]], self.rooms[where[title]] = at, room
        self.in_cells = got[2] is not None
        self.units = [[where[order[i]] for i in u] for u in got[2] or []]    # what is centred as one
        self.spots = []
        for i, v in enumerate(views):
            (x, y), e = self.origins[i], extent(v)
            self.spots.append((x + e[0], y + e[1], x + e[2], y + e[3], True))
