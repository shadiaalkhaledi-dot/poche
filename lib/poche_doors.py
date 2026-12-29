# -*- coding: utf-8 -*-
"""What needs a look among a project's doors, for the Door Check button. No Revit in here.

It only says what is empty or disagrees. It never judges a fire rating against a building code.

A door is a dict:
  id, mark, level, room, type      text
  values      {column: text}       what the door schedule's columns say. Empty text, or None, is empty
  rating      text                 the door's own fire rating
  walled      True or False        False when it isn't in a wall, so there is nothing to compare it with
  wall_rating text                 the fire rating of the wall it is in
  scheduled   True or False        False when the schedule leaves the door out

    check(doors, columns, rating_column, spelled) -> (findings, notes)
A finding is a dict: id, kind, text, fields. One door can have several.
"""
import io
import json
import os
import re

EMPTY, NOMARK, TWICE, RATE, ODD, SPELT, OUT = u"empty", u"nomark", u"twice", u"rate", u"odd", u"spelt", u"out"
KINDS = ((EMPTY, u"Empty fields"), (NOMARK, u"No mark"), (TWICE, u"Mark used twice"),
         (RATE, u"Door or wall has no rating"), (ODD, u"Rating unlike the others"),
         (SPELT, u"Written two ways"), (OUT, u"Not in the schedule"))
ALIKE = 3                                            # how many other doors must agree before one is called unlike them


def clean(text):
    return re.sub(r"\s+", u" ", u"%s" % (u"" if text is None else text), flags=re.UNICODE).strip()


def same(text):
    """a value without capitals, spaces, hyphens and underscores, so 45 min and 45MIN are one.
    A gap between two digits stays, or 1 1/2 would read as 11/2."""
    return re.sub(r"(?<!\d)[\s_-]+|[\s_-]+(?!\d)", u"", clean(text).lower(), flags=re.UNICODE)


UNRATED = re.compile(u"^(nr|none|un ?rated|non ?rated|not ?rated|no ?rating|n[./]?a[.]?|n[.]r[.]|[\u2013\u2014]|0([.]0*)?(h|hr|hrs|hour|hours|m|min|mins|minutes)?[.]?)$")


def rated(text):
    """a rating, or empty for the usual ways to write that there is none, such as NR, N/A, 0 HR and a dash."""
    bare = same(text)
    return u"" if not bare or UNRATED.match(bare) else clean(text)


def natural(text):
    """a sort key that puts 9 before 10."""
    return [(0, int(p), u"") if p.isdigit() else (1, 0, p) for p in re.findall(r"[0-9]+|[^0-9]+", clean(text).lower())]


def listed(names):
    names = list(names)
    return names[0] if len(names) == 1 else u"%s and %s" % (u", ".join(names[:-1]), names[-1])


def tally(texts):
    count = {}
    for t in texts:
        count[t] = count.get(t, 0) + 1
    return count


def commonest(count):
    """(text, how many) of a tally, or (None, 0) when two are equally common."""
    best = sorted(((n, t) for t, n in count.items() if n), key=lambda x: (-x[0], x[1]))
    if not best or (len(best) > 1 and best[1][0] == best[0][0]):
        return None, 0
    return best[0][1], best[0][0]


def shown_as(ways):
    """the writing to show for one value: the usual one, or the first when two are as common."""
    return commonest(ways)[0] or sorted(ways)[0]


def empties(doors, column):
    return sum(1 for d in doors if not clean(d["values"].get(column)))


def first_ticks(doors, columns):
    """the columns to start with: those filled in on more than half of the doors."""
    return [c for c in columns if doors and empties(doors, c) * 2 < len(doors)]


def check(doors, columns, rating_column=None, spelled=None):
    """columns: the schedule columns that must be filled in. spelled: the columns somebody types, where one thing can be
    written two ways. Without it, all of them."""
    out, notes = [], []

    def add(door, kind, text, fields=()):
        out.append({"id": door["id"], "kind": kind, "text": text, "fields": list(fields)})

    marks = {}
    for d in doors:
        m = clean(d["mark"])
        if m:
            marks[m] = marks.get(m, 0) + 1
    in_walls = [d for d in doors if d["walled"]]
    peers = {}                                       # {a wall's rating: {a door's rating: {how it is written: how many}}}
    for d in in_walls:
        if rated(d["wall_rating"]) and rated(d["rating"]):
            ways = peers.setdefault(same(d["wall_rating"]), {}).setdefault(same(d["rating"]), {})
            ways[clean(d["rating"])] = ways.get(clean(d["rating"]), 0) + 1
    rated_walls = any(rated(d["wall_rating"]) for d in in_walls)
    if in_walls and not rated_walls:
        notes.append(u"No wall with a door in it has a fire rating, so doors are not compared with their walls.")

    outside = sum(1 for d in doors if not d["scheduled"])
    many = outside * 2 > len(doors)                  # filtered to one level, for example: said once, not at every door
    if many:
        notes.append(u"%d of the %d doors are not in this schedule, so they are not listed for that. It may show only some of "
                     u"them, such as one level." % (outside, len(doors)))

    for d in doors:
        m, mine, wall = clean(d["mark"]), rated(d["rating"]), rated(d["wall_rating"])
        if not m:
            add(d, NOMARK, u"No mark")
        elif marks[m] > 1:
            add(d, TWICE, u"Mark %s is on %d doors" % (m, marks[m]))
        told = False
        if d["walled"] and rated_walls:
            if wall and not mine:
                says = clean(d["rating"])            # NR, for example
                told = not says
                add(d, RATE, u"Wall says %s, door %s" % (wall, u"says %s" % says if says else u"has no fire rating"), [rating_column] if rating_column else [])
            elif mine and not wall:
                add(d, RATE, u"Door says %s, wall has no rating" % mine)
            elif mine and wall:
                group, own = peers[same(wall)], same(mine)
                others = dict((r, sum(ways.values()) - (r == own)) for r, ways in group.items())
                usual, n = commonest(others)
                every = sum(others.values())
                if usual is not None and usual != own and n >= ALIKE and n * 4 >= every * 3:
                    who = u"The %d other doors" % n if n == every else u"%d of the %d other doors" % (n, every)
                    add(d, ODD, u"Says %s. %s in %s walls say %s" % (mine, who, wall, shown_as(group[usual])))
        # the mark has its own line, and a rating already told is not told twice
        bare = [c for c in columns if not clean(d["values"].get(c)) and not (told and c == rating_column)]
        if bare:
            add(d, EMPTY, u"%s %s empty" % (listed(bare), u"is" if len(bare) == 1 else u"are"), bare)
        if not d["scheduled"] and not many:
            add(d, OUT, u"Not in the schedule")

    for c in columns:
        if spelled is not None and c not in spelled:
            continue
        groups = {}
        for d in doors:
            v = clean(d["values"].get(c))
            if v:
                groups.setdefault(same(v), []).append((v, d))
        for g in groups.values():
            ways = sorted(set(v for v, d in g))
            if len(ways) < 2:
                continue
            usual = commonest(tally(v for v, d in g))[0]
            for v, d in g:
                if usual is None:
                    add(d, SPELT, u"%s: written %s" % (c, u" and ".join(u"“%s”" % w for w in ways)), [c])
                elif v != usual:
                    add(d, SPELT, u"%s: written “%s”. Others are written “%s”" % (c, v, usual), [c])
    order = [k for k, t in KINDS]
    where = dict((d["id"], (natural(d["level"]), natural(d["mark"]), i)) for i, d in enumerate(doors))
    out.sort(key=lambda f: (where[f["id"]], order.index(f["kind"])))
    return out, notes


def counts(findings):
    """{kind: how many doors}, and how many doors in all under None."""
    seen = {None: set()}
    for f in findings:
        seen[None].add(f["id"])
        seen.setdefault(f["kind"], set()).add(f["id"])
    return dict((k, len(v)) for k, v in seen.items())


def ticks(doors, columns, kept=None):
    """the ticked columns: what the person chose before, and the first ticks for a column they haven't seen.
    kept: {column: True or False}"""
    kept, first = kept or {}, first_ticks(doors, columns)
    return [c for c in columns if kept.get(c, c in first)]


# ---- one line on the screen -------------------------------------------------------------------
class Line(object):
    """the window reads these names, so they are plain texts."""
    def __init__(self, kind, code=u"", text=u"", state=u"", mark=u"", key=None):
        self.Kind, self.Code, self.Text, self.State, self.Mark, self.key = kind, code, text, state, mark, key


class Desk(object):
    """what the window shows, and what the person picked. No window in here."""
    def __init__(self, doors, columns, rating=None, spelled=None, kept=None, notes=(), kind=None, door=None):
        self.doors, self.columns, self.rating, self.spelled = doors, columns, rating, spelled
        self.said, self.kept, self.kind, self.search = list(notes), dict(kept or {}), kind, u""
        self.by_id = dict((d["id"], d) for d in doors)
        self.ticked = ticks(doors, columns, self.kept)
        self.bare = dict((c, empties(doors, c)) for c in columns)
        self.recheck()
        self.open = door if door in self.told else None

    def recheck(self):
        self.findings, notes = check(self.doors, self.ticked, self.rating, self.spelled)
        self.notes = self.said + notes
        self.count, self.told, self.order = counts(self.findings), {}, []
        for f in self.findings:
            if f["id"] not in self.told:
                self.order.append(f["id"])
            self.told.setdefault(f["id"], []).append(f)
        if self.kind and self.kind not in self.count:
            self.kind = None

    def tick(self, column):
        on = column not in self.ticked
        self.kept[column] = on
        self.ticked = [c for c in self.columns if (on if c == column else c in self.ticked)]
        self.recheck()

    def kinds(self):
        out = [Line(u"kind", text=u"Everything", state=u"%d" % self.count[None])]
        return out + [Line(u"kind", text=t, state=u"%d" % self.count[k], key=k) for k, t in KINDS if k in self.count]

    def ticks(self):
        return [Line(u"column", text=c, state=u"%d empty" % self.bare[c] if self.bare[c] else u"", mark=u"on" if c in self.ticked else u"", key=c)
                for c in self.columns]

    def shown(self):
        """the ids in the list, for the kind and the search."""
        words = clean(self.search).lower().split()
        out = []
        for i in self.order:
            d = self.by_id[i]
            some = u" ".join(clean(d[k]) for k in ("mark", "room", "type", "level")).lower()
            if (self.kind is None or any(f["kind"] == self.kind for f in self.told[i])) and all(w in some for w in words):
                out.append(i)
        return out

    def lines(self):
        out, level = [], None
        for i in self.shown():
            d = self.by_id[i]
            if d["level"] != level:
                level = d["level"]
                out.append(Line(u"head", text=clean(level) or u"No level"))
            told = [f["text"] for f in self.told[i] if self.kind in (None, f["kind"])]
            out.append(Line(u"door", clean(d["mark"]) or u"None", clean(d["room"]) or u"No room", u"\n".join(told), key=i))
        return out

    def title(self):
        d = self.by_id[self.open]
        return u"Door %s" % clean(d["mark"]) if clean(d["mark"]) else u"Door with no mark"

    def place(self):
        d = self.by_id[self.open]
        return u", ".join(x for x in (clean(d["room"]) or u"No room", clean(d["level"])) if x)

    def told_lines(self):
        return [Line(u"said", text=f["text"]) for f in self.told[self.open]]

    def fields(self):
        """everything the schedule says about the open door, with the empty ones marked."""
        d = self.by_id[self.open]
        wrong = set(c for f in self.told.get(self.open, ()) for c in f["fields"])
        out = [Line(u"field", u"Type", clean(d["type"]))]
        for c in self.columns:
            v = clean(d["values"].get(c))
            out.append(Line(u"field", c, v or u"Empty", mark=u"check" if c in wrong else u"" if v else u"none"))
        if self.rating is None and clean(d["rating"]):
            out.append(Line(u"field", u"Fire rating", clean(d["rating"])))
        if d["walled"]:
            out.append(Line(u"field", u"Wall", u", ".join(x for x in (clean(d.get("wall")), clean(d["wall_rating"]) or u"no rating") if x)))
        return out

    def rows(self):
        """what the Excel list gets: one row for each finding in the list."""
        names = dict(KINDS)
        return [[clean(self.by_id[i][k]) for k in ("mark", "level", "room", "type")] + [names[f["kind"]], f["text"]]
                for i in self.shown() for f in self.told[i] if self.kind in (None, f["kind"])]


HEAD = [u"Mark", u"Level", u"Room", u"Type", u"What", u"In words"]


# ---- what is remembered for each model, on this computer only ------------------------------------
class Memory(object):
    """{model: {"schedule": id, "ticks": {column: True or False}, "door": id, "kind": kind}} in a small file."""
    def __init__(self, path):
        self.path, self.data = path, {}
        try:
            with io.open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.data = data if isinstance(data, dict) else {}
        except (IOError, OSError, ValueError):
            pass

    def get(self, model):
        return self.data.get(model) or {}

    def keep(self, model, **what):
        self.data.setdefault(model, {}).update(what)
        if not os.path.isdir(os.path.dirname(self.path)):
            os.makedirs(os.path.dirname(self.path))
        with io.open(self.path, "w", encoding="utf-8") as f:
            # ensure_ascii: without it IronPython stops at the first accent, for example in a French heading
            f.write(u"" + json.dumps(self.data, indent=1, sort_keys=True, ensure_ascii=False))
