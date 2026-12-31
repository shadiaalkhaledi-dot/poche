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
import os

import poche_keynotes as K
from poche_printsets import bad_chars

FORMAT = u"poche-details/1"
LEAD, STUB, TAG, ROW = 8.0, 4.0, 12.0, 4.5      # paper mm: leader past the drawing, to the note, a note's width, notes apart
GAP, EDGE, TITLE, STRIP = 8.0, 12.0, 14.0, 0.2  # between views, at the sheet's edge, a view's title, share kept for the title block
LIST_WIDTH, LIST_ROW = 80.0, 7.0                # the keynote list
SIDES = (u"L", u"R", u"TL", u"TR", u"BL", u"BR")
FOUND, MISSING, OFF = u"found", u"missing", u"off"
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
                out += [u"%s: %s" % (v[u"title"], x) for x in clashes(v)]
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


def clashes(view):
    """notes that would lie on each other, and leaders that would cross."""
    out, notes, s = [], view[u"notes"], float(view[u"scale"])

    def room(n):                                               # where the words lie, on paper
        x, y = leader(view, n)[3]
        return x / s - TAG / 2, x / s + TAG / 2, y / s - ROW / 2, y / s + ROW / 2
    for i, a in enumerate(notes):
        for b in notes[i + 1:]:
            p, q = room(a), room(b)
            if p[0] < q[1] and q[0] < p[1] and p[2] < q[3] - 0.01 and q[2] < p[3] - 0.01:
                out.append(u"the notes %s and %s lie on each other." % (a[u"note"], b[u"note"]))
            elif any(_cross(m, n) for m in _pieces(view, a) for n in _pieces(view, b)):
                out.append(u"the leaders of %s and %s cross." % (a[u"note"], b[u"note"]))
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
    """[(code, text)] a tag may show. entries: [(code, text, code of its title)]. Titles are left out."""
    parents = set(p for _, _, p in entries if p)
    return [(c, t) for c, t, _ in entries if c and plain(t) and c not in parents]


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


def page(view):
    """a sheet just big enough for one view, to draw it on: for a detail that is on a sheet already."""
    w, h = size(view)
    return (w + 2 * EDGE) / (1 - STRIP) + 1, h + TITLE + 2 * EDGE + 1


class Plan(object):
    """what will be made: views (set view, name, box on the sheet or None), notes, and where the list goes."""
    def __init__(self, s, views, matches, sheet, taken, list_there):
        self.set, self.matches, self.sheet, self.taken = s, matches, sheet, list(taken)
        self.views, self.ways, self.why, self.there = list(views), None, [], 0
        self.said, self.unsure = [], 0           # what Revit says each keynote shows, and how many it says nothing about         # ways: {(view, note): PART or POINT}, after the trial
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

    def beside(self):
        """titles of what has no room on the sheet."""
        return [v[u"title"] for v, b in zip(self.views, self.spots) if not b[4]] + \
            ([u"The keynote list"] if self.list_spot and not self.list_spot[4] else [])
