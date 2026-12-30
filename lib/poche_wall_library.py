# -*- coding: utf-8 -*-
"""What the Walls tab of the library says: which wall types there are, what each one is, whether this project has it, and
what in it doesn't agree. Only plain data and words. No Revit call, no window, nothing written.

The types have the shape of lib/poche_types.py. They come from three places, asked every time, so no list can go out of date:
    here     this project's own wall types
    open     the other projects open in this Revit. Only these can be brought in, because Revit copies from an open project
    kept     the newest Survey Types file of each project that is not open: to look at
"""
import io
import json
import os
import re

import poche_types as T

ALL, NEW, HERE, RATED, CHECK = u"all", u"new", u"here", u"rated", u"check"
SAME, DIFFERENT, KEPT = u"same", u"different", u"kept"          # NEW = can be brought in; KEPT = only in a file
OK, LOOK, NONE = u"ok", u"check", u""                           # the dots of the library
SURVEY = re.compile(r"^Types (.+) \d{4}-\d\d-\d\d \d{4,6}\.json$")
ORDER = [u"Fire and smoke partitions", u"Shaft walls", u"Concrete and block", u"Exterior walls", u"Partitions, no rating",
         u"Generic", u"Templates, not filled in"]
KINDS = [(r"wood stud", u"wood stud"), (r"shaft ?wall|\bstuds?\b|\bchannel|\bfurring|\bhat (?:track|channel)", u"stud"), (r"z-?girt", u"girt"), (r"insulation", u"insulation"),
         (r"air space|air gap", u"air"), (r"membrane|barrier|roofing|flashing", u"membrane"), (r"brick", u"brick"),
         (r"block|\bcmu\b", u"block"), (r"fib(?:re|er)[- ]cement|cladding", u"cladding"), (r"concrete", u"concrete"), (r"plywood", u"plywood"),
         (r"gypsum|\bboard\b|\bgyp\b|sheathing", u"board"), (r"tile|porcelain", u"tile"), (r"stone|marble|granite", u"stone"),
         (r"rubber|vinyl", u"rubber"), (r"\bfrp\b", u"FRP"), (r"metal|steel|alumin", u"metal"), (r"wood|oak|maple", u"wood")]
SHOW = re.compile(r"[PSWB]\d")                        # the marks in the library: P, S and W types, and B for block (decided 29 Dec 2026). None = every type
KINDS = [(re.compile(p, re.I), k) for p, k in KINDS]
HOURS = [re.compile(r"\d[a-z]?R(\d)(?![A-Za-z0-9])"), re.compile(r"(\d(?:\.\d)?)[ _-]*(?:hours?|hr)\b", re.I)]
LEFT_OUT = re.compile(r"FIN(?![A-Za-z])|.*(?<![A-Za-z])existing(?![A-Za-z])", re.I)      # a finish drawn as a wall, or a wall of one building:
                                                     # they belong to their own project
SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*mm", re.I)
HIDDEN = set([u"Category", u"Design Option"])         # the same on every wall type
TITLES = {u"S": u"Shaft walls", u"W": u"W walls", u"block": u"Block wall", u"concrete": u"Concrete wall"}
STUDS = {1: 22, 2: 42, 3: 64, 4: 92, 5: 152, 6: 203}        # how a mark reads: P partition, the number its stud in mm, R the rating in hours, R0 smoke
BOARDS = {u"": (0, 0), u"a": (1, 0), u"c": (2, 0), u"e": (1, 1), u"g": (2, 1), u"j": (2, 2)}    # the letter after it goes up with the layers:
PLAIN = {u"b": u"a", u"d": u"c", u"f": u"e", u"h": u"g", u"k": u"j"}       # boards on each side of the stud, and the next one adds insulation
RANK = [u"P", u"S", u"W", u"block", u"concrete"]


class Row(object):
    """one wall type. t = its data, state = NEW, SAME, DIFFERENT, HERE or KEPT, of = the project it comes from,
    source = that project when it is open, checks = what doesn't agree."""
    def __init__(self, t, state, of, source=None, there=None, differs=()):
        self.t, self.state, self.of, self.source, self.there = t, state, of, source, there
        self.differs, self.checks, self.name = list(differs), [], t["name"]
        self.mark = (t.get("type_mark") or u"").strip()
        letter = self.mark[:1] if re.match(r"[PSW]\d", self.mark) else u""
        self.kind = _solid(self) or letter
        self.number = int(re.match(r"\d+", self.mark[1:]).group(0)) if letter else 0
        self.group = (u"P1, furring" if self.number == 1 else u"P%d, %d mm stud" % (self.number, STUDS[self.number]) if self.number in STUDS else u"P%d" % self.number) if self.kind == u"P" else TITLES.get(self.kind) or group(t)

    can_come = property(lambda self: self.state == NEW and self.source is not None)
    is_here = property(lambda self: self.state in (HERE, SAME, DIFFERENT))


# ---- the parts of one type ----
def material_kind(name):
    for pattern, kind in KINDS:
        if pattern.search((name or u"").replace(u"_", u" ")):
            return kind
    return u""


def parameter(t, *words):
    """the first setting whose name holds all these words. Offices put their own letters in front, so never the whole name."""
    for name in sorted(t.get("params", {})):
        if all(w in name.lower() for w in words):
            return t["params"][name].strip()
    return u""


def note(t):
    lines = parameter(t, u"wall assembly").replace(u"\r\n", u"\n").replace(u"\r", u"\n").split(u"\n")
    return u"\n".join(x.rstrip() for x in lines)


def insulated(t):
    return u"insulation" in note(t).lower() and not [x for x in t["layers"] if material_kind(x["material"]) == u"insulation"]


def named_hours(t):
    for text in (t["name"], t.get("type_mark") or u""):
        for pattern in HOURS:
            m = pattern.search(text)
            if m:
                return float(m.group(1))
    return None


def rated_hours(t):
    """the Fire Rating in hours, or None when it is empty or can't be read. A plain number from 10 up is minutes."""
    text = (t.get("fire_rating") or u"").strip()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(m|h)?", text, re.I)
    if not m:
        return None
    n, unit = float(m.group(1)), (m.group(2) or u"").lower()
    return n / 60 if unit == u"m" or (not unit and n >= 10) else n


def hour_words(n):
    if n == 0:
        return u"smoke separation"
    return u"%s hour%s" % (T.number(n), u"" if n == 1 else u"s") if n * 2 == int(n * 2) else u"%d min" % round(n * 60)


def rating(t):
    """the rating as it reads on a tile, or an empty text"""
    n = rated_hours(t)
    if n is None:
        return (t.get("fire_rating") or u"").strip()
    return hour_words(n)


def sound(t):
    return parameter(t, u"stc rating")


def is_shaft(t):
    return bool(re.match(r"S\d", t.get("type_mark") or u"") or u"shaft" in (t["name"] + note(t)).lower())


def group(t):
    core = [material_kind(x["material"]) for x in t["layers"] if x["function"] == u"Structure"]
    if u"#" in (t.get("type_mark") or u""):
        return ORDER[6]
    if is_shaft(t):
        return ORDER[1]
    if [k for k in core if k in (u"concrete", u"block")]:
        return ORDER[2]
    if t.get("function") == u"Exterior":
        return ORDER[3]
    if rating(t) or T.RATED_NAME.search(t["name"]):
        return ORDER[0]
    return ORDER[4] if [x for x in t["layers"] if x["material"]] else ORDER[5]


def layers(t):
    """2 × 16 board + 152 stud + 16 board + insulation"""
    out = []
    for x in t["layers"]:
        kind = material_kind(x["material"]) or (u"other" if x["material"] else u"no material")
        if out and out[-1][1:] == [x["mm"], kind]:
            out[-1][0] += 1
        else:
            out.append([1, x["mm"], kind])
    words = [(u"%d \u00d7 " % n if n > 1 else u"") + (u"%s %s" % (T.number(mm), kind) if mm else kind) for n, mm, kind in out]
    return u" + ".join(words + ([u"insulation"] if insulated(t) else []))


def what(t):
    """Partition, 152 stud, board on both sides, 1 hour"""
    kinds = [material_kind(x["material"]) for x in t["layers"]]
    parts = [{ORDER[1]: u"Shaft wall", ORDER[2]: u"Solid wall", ORDER[3]: u"Exterior wall", ORDER[5]: u"Stand-in wall",
              ORDER[6]: u"Template to fill in"}.get(group(t), u"Partition")]
    solid = [x for x in t["layers"] if x["mm"] and x["material"]]
    core = [x for x in solid if x["function"] == u"Structure"] or solid
    if core:
        thick = max(core, key=lambda x: x["mm"])
        parts.append(u"%s %s" % (T.number(thick["mm"]), material_kind(thick["material"]) or thick["material"]))
    if u"stud" in kinds and u"board" in kinds:
        first = min(i for i, k in enumerate(kinds) if k == u"stud")
        parts.append(u"board on both sides" if u"board" in kinds[:first] and u"board" in kinds[first:] else u"board on one side")
    return u", ".join(parts + ([rating(t)] if rating(t) else []))


def wrong_stud(t):
    """what is wrong with the stud for this mark, or an empty text"""
    m, studs = re.match(r"P(\d+)", (t.get("type_mark") or u"").strip()), [x["mm"] for x in t["layers"] if material_kind(x["material"]) == u"stud"]
    size = STUDS.get(int(m.group(1))) if m else None
    if not size or not studs or [x for x in studs if abs(x - size) <= 2]:
        return u""
    return u"Stud %s, P%s is %d" % (T.number(max(studs)), m.group(1), size)


def wrong_layers(t):
    """what is wrong with the layers for the letter in this mark, or an empty text. A letter that is not in the table says nothing"""
    m = re.match(r"P(\d+)([a-z]?)(?:R\d)?$", (t.get("type_mark") or u"").strip())
    kinds = [material_kind(x["material"]) for x in t["layers"]]
    if not m or int(m.group(1)) not in STUDS or u"stud" not in kinds or (m.group(2) not in BOARDS and m.group(2) not in PLAIN):
        return u""
    letter, at = m.group(2), kinds.index(u"stud")
    boards = tuple(sorted((kinds[:at].count(u"board"), kinds[at:].count(u"board")), reverse=True))
    soft = insulated(t) or u"insulation" in kinds
    if boards != BOARDS[PLAIN.get(letter, letter)] or u"plywood" in kinds or u"metal" in kinds:
        return u"Layers don\u2019t fit %s" % m.group(0)
    return u"" if soft == (letter in PLAIN) else u"%s has insulation" % m.group(0) if letter in PLAIN else u"%s has no insulation" % m.group(0)


def faults(t, marks):
    """what doesn't agree inside this type. marks = {mark: how many types have it}. Poche only says it, a person decides."""
    out, named, rated = [], named_hours(t), rated_hours(t)
    mark = (t.get("type_mark") or u"").strip()
    for wrong in (wrong_stud(t), wrong_layers(t)):
        if wrong:
            out.append(wrong)
    if named is not None and rated is None:
        out.append(u"No fire rating filled in")
    elif named is not None and abs(named - rated) > 0.01:
        out.append(u"Name says %s" % hour_words(named))
    if u"##" in t["name"]:
        out.append(u"Name isn\u2019t finished")
    if mark and u"#" not in mark and marks.get(mark, 0) > 1:
        out.append(u"%s is used %s" % (mark, u"twice" if marks[mark] == 2 else u"%d times" % marks[mark]))
    said = SIZE.search(note(t))
    if len(t["layers"]) == 1 and said and t.get("width") and abs(float(said.group(1)) - t["width"]) > 0.02 * t["width"]:
        out.append(u"Note says %s mm" % T.number(float(said.group(1))))
    named_tile = re.search(r"(?<![A-Za-z])tile", t["name"], re.I)
    if named_tile and t["layers"] and u"tile" not in [material_kind(x["material"]) for x in t["layers"]]:
        out.append(u"Named tile, made of %s" % (material_kind(t["layers"][0]["material"]) or u"something else"))
    if T.no_listing(t):
        solid = len(t["layers"]) == 1 and material_kind(t["layers"][0]["material"]) in (u"concrete", u"block")     # the building code rates these by their thickness
        if not solid:
            out.append(u"No ULC number")
        elif not (parameter(t, u"fire reference") or parameter(t, u"frr reference")):
            out.append(u"No fire reference")
    return out


# ---- all of them ----
def phases(path, change=None):
    """{project: the phase whose new walls the library offers, or u"" for all of them}, as a person picked. change = {project: phase} to save"""
    out = {}
    try:
        with io.open(path, encoding="utf-8") as f:
            out = dict(x.rstrip(u"\n").split(u"\t", 1) for x in f if u"\t" in x)
    except (EnvironmentError, ValueError):
        pass
    if change:
        out.update(change)
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"".join(u"%s\t%s\n" % x for x in sorted(out.items())))
    return out


def of_phase(types, phase):
    """the same types, where each one without a wall built in this phase is marked old. Of the old ones only partitions are offered, see older()"""
    return [dict(t, old=bool(phase) and phase not in (t.get("used") or {}).get("phases", {})) for t in types]


def kept(folder, skip, picked=None):
    """[(project, [its wall types])] from the newest survey file of every project whose name is not in skip. picked = phases()"""
    best = {}
    for n in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        m = SURVEY.match(n)
        if m:
            best[m.group(1)] = n                                # the date is in the name, so the last one is the newest
    out, skip = [], set(s.lower() for s in skip)
    for n in sorted(best.values(), key=T.natural):
        try:
            with io.open(os.path.join(folder, n), encoding="utf-8") as f:
                data = json.loads(f.read())
            if data.get("format") == T.FORMAT and data["model"].lower() not in skip:
                out.append((data["model"], of_phase([t for t in data["types"] if t["group"] == u"Walls" and t["layers"]], (picked or {}).get(data["model"]))))
        except (EnvironmentError, ValueError, KeyError, AttributeError, TypeError):
            continue
    return out


def _solid(r):
    """concrete or block, for a plain wall of only that. Else an empty text"""
    kind = material_kind(r.t["layers"][0]["material"]) if len(r.t["layers"]) == 1 else u""
    return kind if kind in (u"concrete", u"block") else u""


def chosen(some):
    """the rows that belong in the library: marks like SHOW, but only one plain concrete wall and one plain block wall. A wall
    of another project whose stud doesn't fit its mark is an old type that only has the same mark, so it is left out.
    The one concrete or block wall is one with a fire rating, and this project's own before another's."""
    if SHOW is None:
        return some
    fits = [r for r in some if SHOW.match(r.mark) and (r.is_here or not wrong_stud(r.t)) and (_solid(r) == u"block" or r.mark[0] != u"B")]
    best = {}
    for r in sorted(fits, key=lambda r: (not rating(r.t), not r.is_here, r.state == KEPT, T.natural(r.mark), T.natural(r.name))):
        best.setdefault(_solid(r), r)
    return [r for r in fits if not _solid(r) or r is best[_solid(r)]]


def older(t, there):
    """True for a partition of an earlier phase that completes the set (decided 29 Dec 2026): it is placed somewhere, its stud fits its
    mark, and no wall in there has that mark already"""
    mark = (t.get("type_mark") or u"").strip()
    m = re.match(r"P(\d+)", mark)
    return bool(m and int(m.group(1)) in STUDS and (t.get("used") or {}).get("phases") and not wrong_stud(t) and mark not in there)


def rows(ours, others, files, here=None):
    """([Row] in the order of the window, how many types are left out). ours = this project's wall types, others = [(project's name, the open project, types)],
    files = [(project's name, types)]. Finish and existing walls are left out (decided 29 Dec 2026). A name is shown once: this project's own first, then an open project, then a file.
    A mark that this project has already is not offered again under another name: that is the same wall, renamed (30 Dec 2026)."""
    key = lambda t: ((t.get("family") or u"").lower(), t["name"].lower())
    names = set(key(t) for types in [ours] + [x[2] for x in others] + [x[1] for x in files] for t in types)
    fits = lambda types: [t for t in types if not LEFT_OUT.match(t["name"])]
    out, seen, late = [], {}, []
    for t in fits(ours):
        seen[key(t)] = r = Row(t, HERE, here)
        out.append(r)
    for of, source, types in others:
        for t in fits(types):
            old = seen.get(key(t))
            if old is None and t.get("old"):
                late.append((t, NEW, of, source))
                continue
            if old is None:
                seen[key(t)] = r = Row(t, NEW, of, source)
                out.append(r)
            elif old.state == HERE:
                old.differs = T.differences(t, old.t)
                old.state, old.there = DIFFERENT if old.differs else SAME, of
    for of, types in files:
        for t in fits(types):
            if key(t) not in seen and t.get("old"):
                late.append((t, KEPT, of, None))
            elif key(t) not in seen:
                seen[key(t)] = r = Row(t, KEPT, of)
                out.append(r)
    there = set(r.mark for r in out if r.is_here or not wrong_stud(r.t))
    for t, state_, of, source in late:                      # after all the others, so a new wall always comes before an old one
        if key(t) not in seen and older(t, there):
            seen[key(t)] = r = Row(t, state_, of, source)
            out.append(r)
    mine = set(r.mark for r in out if r.is_here and r.mark and u"#" not in r.mark)
    out, marks = chosen([r for r in out if r.is_here or r.mark not in mine]), {}
    for r in out:
        marks[r.mark] = marks.get(r.mark, 0) + 1
    for r in out:
        r.checks = faults(r.t, marks)
    return sorted(out, key=lambda r: (RANK.index(r.kind) if r.kind else len(RANK), r.number if r.kind == u"P" else 0, ORDER.index(group(r.t)) if not r.kind else 0, not r.mark, T.natural(r.mark), r.t.get("width") or 0, T.natural(r.name))), len(names) - len(out)


def shown(some, what_, text=u""):
    fits = {ALL: lambda r: True, NEW: lambda r: not r.is_here, HERE: lambda r: r.is_here, CHECK: lambda r: r.checks or r.state == DIFFERENT,
            RATED: lambda r: rating(r.t)}[what_]
    words = text.lower().split()
    def says(r):
        return u" ".join([r.name, r.mark, r.group, layers(r.t)] + [x["material"] or u"" for x in r.t["layers"]]).lower()
    return [r for r in some if fits(r) and (not words or all(w in says(r) for w in words))]


def many(n, word):
    return u"%d %s%s" % (n, word, u"" if n == 1 else u"s")


def top(some, project):
    n = len([r for r in some if r.is_here])
    return many(len(some), u"wall type") + (u"." if not project else u". %s already in this project." % (
        u"None is" if not n else u"All are" if n == len(some) else u"1 is" if n == 1 else u"%d are" % n))


def state(r):
    """(dot, the last line of a tile): what doesn't agree comes before where it is"""
    if r.checks:
        return LOOK, r.checks[0]
    return {NEW: (NONE, u"Not here yet"), KEPT: (NONE, u"Its project is closed"), DIFFERENT: (LOOK, u"Here, but different")}.get(
        r.state, (OK, u"In this project"))


def here_words(r):
    """(dot, text, a small line) for This project"""
    n = len(T.materials_of([r.t]))
    if r.state == NEW:
        return NONE, u"Not here yet", u"From %s.%s" % (r.of, u" Its %s come%s along." % (many(n, u"material"), u"s" if n == 1 else u"") if n else u"")
    if r.state == KEPT:
        return NONE, u"Not here yet", u"Open %s in this same Revit to bring it in." % r.of
    if r.state == DIFFERENT:
        return LOOK, u"Here, but different", u"%s has another %s. This project\u2019s own stays." % (r.there, u" and ".join(r.differs))
    return OK, u"In this project", u"The same as in %s." % r.there if r.state == SAME else u""


def facts(t):
    """[(label, text, a small line)]: the columns of a wall type schedule in their order, a dash where nothing is filled in"""
    rated = (t.get("fire_rating") or u"").strip()
    out = [(u"Type", (t.get("type_mark") or u"").strip(), u""), (u"Assembly", note(t), u""), (u"Fire rating (mins)", rated, rating(t) if rating(t) != rated else u""),
           (u"Fire rating (ref)", parameter(t, u"fire reference") or parameter(t, u"frr reference"), u""), (u"STC", sound(t), u""),
           (u"STC reference", parameter(t, u"stc reference"), u""), (u"Notes", parameter(t, u"notes"), u"")]
    return [(label, text or u"\u2013", more) for label, text, more in out]


def rest(t):
    """[(name, text)]: every field of the type as Revit shows it, the ones that hold nothing too. A saved survey only has the filled ones"""
    said = dict((k, v.replace(u"\r\n", u"\n").strip()) for k, v in t.get("params", {}).items())
    for k in t.get("empty", []):
        said.setdefault(k, u"")
    return [(k, said[k]) for k in sorted(said, key=T.natural) if k not in HIDDEN]


def preview(picked, have):
    """(question, words, detail) before anything is brought in. have = the materials of this project"""
    fresh = [m for m in T.materials_of([r.t for r in picked]) if m not in have]
    lines = [u"%s   %s" % (r.mark or u"No mark", r.name) for r in picked]
    for title, some in ((u"New materials:", fresh), (u"To check:", [u"%s: %s" % (r.name, u", ".join(r.checks)) for r in picked if r.checks])):
        if some:
            lines += [u"", title] + some
    along = u"No new materials are needed." if not fresh else u"%s come%s along." % (many(len(fresh), u"new material"), u"s" if len(fresh) == 1 else u"")
    return (u"Bring %s into this project?" % many(len(picked), u"wall type"),
            along + u" Nothing that is already here changes. One undo takes it all back.", u"\n".join(lines))


def after(checked, new_materials):
    """(title, words, detail) when they are in. checked = [(name, [what is wrong])] from reading them again"""
    wrong = [(n, w) for n, w in checked if w]
    lines = [u"%s: %s" % (n, u"; ".join(w)) for n, w in wrong] + ([u""] if wrong else []) + [n for n, w in checked if not w]
    if new_materials:
        lines += [u"", u"New materials:"] + new_materials
    return (u"%s in" % (u"1 wall is" if len(checked) == 1 else u"%d walls are" % len(checked)),
            u"Poch\u00e9 read them again: %s One undo takes them back." % (
                u"all the same as in the other project." if not wrong else u"look at %s." % (u"1 of them" if len(wrong) == 1 else u"%d of them" % len(wrong))),
            u"\n".join(lines))


# ---- the drawing: a cut through the wall as in a plan, in true thickness ----
INK, WHITE = u"#1B2430", u"#FFFFFF"
FILLS = {u"stud": WHITE, u"wood stud": WHITE, u"girt": WHITE, u"air": WHITE, u"insulation": u"#FBF3F0", u"membrane": INK, u"brick": u"#E8D3C8",
         u"block": u"#F1EEE8", u"cladding": u"#C9CDD1", u"concrete": u"#E4E2DD", u"plywood": u"#E3CFAE", u"board": u"#DCD8D0", u"tile": u"#8FA9B5",
         u"stone": u"#CFCAC0", u"rubber": u"#4A4F57", u"FRP": u"#B9C7BD", u"metal": u"#7D848C", u"wood": u"#E3CFAE", u"": u"#EFECE6"}


def _path(points, shut=False):
    return u" ".join(u"%s%.1f,%.1f" % (u"L" if i else u"M", x, y) for i, (x, y) in enumerate(points)) + (u" Z" if shut else u"")


def _box(x, y, w, h):
    return _path([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True)


def _batt(x, w, top, bottom):
    """the loops of soft insulation, between two heights"""
    n = max(1, int((bottom - top) / 9.0))
    step = (bottom - top) / n
    r = min(step / 2, w * .3)
    left, right = x + 1 + r, x + w - 1 - r
    out = u"M%.1f,%.1f" % (left, top)
    for i in range(n):
        to, y = (left if i % 2 else right), top + step * i
        out += u" L%.1f,%.1f A%.1f,%.1f 0 0 %d %.1f,%.1f" % (to, y, r, step / 2, 0 if i % 2 else 1, to, y + step)
    return out


def _slants(x, y, w, h, gap):
    """slanted lines inside a box"""
    out, d = [], gap
    while d < w + h:
        a = (x + min(d, w), y + max(0, d - w))
        b = (x + max(0, d - h), y + min(d, h))
        out.append(_path([a, b]))
        d += gap
    return u" ".join(out)


def _specks(x, y, w, h):
    """the dots and small stones of concrete"""
    out, line, yy = [], 0, y + 6
    while yy < y + h - 4:
        xx = x + (5 if line % 2 else 11)
        while xx < x + w - 4:
            out.append(_path([(xx, yy), (xx + 3, yy + 1), (xx + 1, yy + 3)], True) if (line + int(xx - x) // 13) % 3 == 0 else _box(xx, yy, .8, .8))
            xx += 13
        yy, line = yy + 9, line + 1
    return u" ".join(out)


def scale(t, wide, most):
    """pixels for a millimetre: most, or less for a wall that would not fit"""
    return min(most, wide / float(t.get("width") or 1))


def drawing(t, x, top, bottom, s):
    """([(path, fill or None, line or None, how thick)], [(left, width, layer)]). The path language is the same in WPF and SVG."""
    shapes, bands, soft, h = [], [], insulated(t), bottom - top
    for layer in t["layers"]:
        w, kind = layer["mm"] * s, material_kind(layer["material"])
        shapes.append((_box(x, top, max(w, 1.2), h), FILLS[kind], INK, .8))
        if w > 9:
            middle, flange = (top + bottom) / 2.0, min(41 * s, h * .45)
            a, b = middle - flange / 2, middle + flange / 2
            if kind == u"insulation" or (kind in (u"stud", u"wood stud") and soft):
                for y0, y1 in (((top, a - 1), (b + 1, bottom)) if kind != u"insulation" else ((top, bottom),)):
                    shapes.append((_batt(x, w, y0, y1), None, u"#C98B7C", 1))
            if kind == u"stud":
                shapes.append((_path([(x + 1.5, b), (x + 1.5, a), (x + w - 1.5, a), (x + w - 1.5, b)]), None, INK, 2.4 if s > .8 else 1.6))
            elif kind == u"wood stud":
                shapes.append((_box(x, a, w, flange), FILLS[u"wood"], INK, .8))
                shapes.append((_path([(x, a), (x + w, b)]) + u" " + _path([(x + w, a), (x, b)]), None, INK, .8))
            elif kind in (u"block", u"brick"):
                shapes.append((_slants(x, top, w, h, 9), None, u"#6B6F76", .8))
            elif kind == u"concrete":
                shapes.append((_specks(x, top, w, h), None, u"#6B6F76", .8))
        bands.append((x, w, layer))
        x += w
    return shapes, bands
