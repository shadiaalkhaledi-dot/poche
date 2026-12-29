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

    check(doors, columns, rating_column) -> (findings, notes)
A finding is a dict: id, kind, text, fields. One door can have several.
"""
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


def natural(text):
    """a sort key that puts 9 before 10."""
    return [(0, int(p), u"") if p.isdigit() else (1, 0, p) for p in re.findall(r"[0-9]+|[^0-9]+", clean(text).lower())]


def listed(names):
    names = list(names)
    return names[0] if len(names) == 1 else u"%s and %s" % (u", ".join(names[:-1]), names[-1])


def commonest(texts):
    """(text, how many), or (None, 0) when two are equally common."""
    count = {}
    for t in texts:
        count[t] = count.get(t, 0) + 1
    best = sorted(count.items(), key=lambda x: (-x[1], x[0]))
    if not best or (len(best) > 1 and best[1][1] == best[0][1]):
        return None, 0
    return best[0]


def empties(doors, column):
    return sum(1 for d in doors if not clean(d["values"].get(column)))


def first_ticks(doors, columns):
    """the columns to start with: those filled in on more than half of the doors."""
    return [c for c in columns if doors and empties(doors, c) * 2 < len(doors)]


def check(doors, columns, rating_column=None):
    """columns: the schedule columns that must be filled in."""
    out, notes = [], []

    def add(door, kind, text, fields=()):
        out.append({"id": door["id"], "kind": kind, "text": text, "fields": list(fields)})

    marks = {}
    for d in doors:
        m = clean(d["mark"])
        if m:
            marks[m] = marks.get(m, 0) + 1
    in_walls = [d for d in doors if d["walled"]]
    rated_walls = any(clean(d["wall_rating"]) for d in in_walls)
    if in_walls and not rated_walls:
        notes.append(u"No wall with a door in it has a fire rating, so doors are not compared with their walls.")

    for d in doors:
        m, mine, wall = clean(d["mark"]), clean(d["rating"]), clean(d["wall_rating"])
        if not m:
            add(d, NOMARK, u"No mark")
        elif marks[m] > 1:
            add(d, TWICE, u"Mark %s is on %d doors" % (m, marks[m]))
        told = False
        if d["walled"] and rated_walls:
            if wall and not mine:
                told = True
                add(d, RATE, u"Wall says %s, door has no fire rating" % wall, [rating_column] if rating_column else [])
            elif mine and not wall:
                add(d, RATE, u"Door says %s, wall has no rating" % mine)
            elif mine and wall:
                others = [clean(o["rating"]) for o in in_walls
                          if o is not d and same(o["wall_rating"]) == same(wall) and clean(o["rating"])]
                usual, n = commonest([same(o) for o in others])
                if usual is not None and usual != same(mine) and n >= ALIKE and n * 4 >= len(others) * 3:
                    shown = commonest([o for o in others if same(o) == usual])[0] or \
                        sorted(o for o in others if same(o) == usual)[0]
                    who = u"The %d other doors" % n if n == len(others) else u"%d of the %d other doors" % (n, len(others))
                    add(d, ODD, u"Says %s. %s in %s walls say %s" % (mine, who, wall, shown))
        # the mark has its own line, and a rating already told is not told twice
        bare = [c for c in columns if not clean(d["values"].get(c)) and not (told and c == rating_column)]
        if bare:
            add(d, EMPTY, u"%s %s empty" % (listed(bare), u"is" if len(bare) == 1 else u"are"), bare)
        if not d["scheduled"]:
            add(d, OUT, u"Not in the schedule")

    for c in columns:
        groups = {}
        for d in doors:
            v = clean(d["values"].get(c))
            if v:
                groups.setdefault(same(v), []).append((v, d))
        for g in groups.values():
            ways = sorted(set(v for v, d in g))
            if len(ways) < 2:
                continue
            usual = commonest([v for v, d in g])[0]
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
