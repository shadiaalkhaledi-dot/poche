# -*- coding: utf-8 -*-
"""What the Family Library window says: which families there are, whether each one passed and is saved, and whether the open
project holds an older version. Only reading and words. No Revit call, no window, nothing written except the list of folders.

It keeps no list of its own. Three things are asked every time:
    the record    {family: {"recipe", "version", "result", "left", "when", "sizes", "whole", ...}} from poche_family_record, which
                  reads the reports Build Family saved. left = False when an unfinished one only had a setting left by hand
    the files     the .rfa files that are really there, read by poche_family_file
    the project   {family: {"line": its version line or None, "placed": count}}, read by the button

A family's version line is one text, "<recipe> v<version> <print>". The print is the first eight letters of a fingerprint of the
family and of everything inside it. It decides whether two are the same: one part can be version 3 in one recipe and 8 in another.
"""
import io
import os
import re
import time

import poche_family_file as F

LINE = u"Poche Version"                              # the parameter Build Family writes. The name is in the standards
FORMAT = re.compile(r"^(\S+) v(\d+) ([0-9a-f]{8})$")
BACKUP = re.compile(r"\.\d{4}\.rfa$", re.I)          # Revit's own older copies: name.0001.rfa
ALL, HERE, OLDER, UNSAVED = u"all", u"here", u"older", u"unsaved"
OK, LOOK, STOP, NONE = u"ok", u"check", u"stop", u""  # the dots, as in the Keynotes window
OTHER = u"Other families"
TRIAL = u"trial"                                     # the report of a trial in an empty family, which was undone: no family
DEEP, MOST = 4, 1500                                 # folders inside folders, and files, so a wrong folder can't hang Revit


def line(text):
    """(recipe, version, print) of a version line, or None."""
    m = FORMAT.match((text or u"").strip())
    return (m.group(1), int(m.group(2)), m.group(3)) if m else None


# ---- the files ------------------------------------------------------------------------------
def find(places):
    """[path] of every family file. places = [(folder, True to look in the folders inside it too)]."""
    out, seen = [], set()
    for folder, inside in places:
        todo = [(folder, 0)]
        while todo and len(out) < MOST:
            here, depth = todo.pop(0)
            key = os.path.normcase(os.path.abspath(here))
            if key in seen:
                continue
            seen.add(key)
            try:
                names = sorted(os.listdir(here))
            except EnvironmentError:                 # gone, or no permission
                continue
            for n in names:
                path = os.path.join(here, n)
                if n.lower().endswith(u".rfa"):
                    if not BACKUP.search(n) and len(out) < MOST:
                        out.append(path)
                elif inside and depth < DEEP and os.path.isdir(path):
                    todo.append((path, depth + 1))
    return out


def look(paths, local=lambda path: True):
    """{family: [{"path", "when", "line", "picture"}]}, the newest file first. local(path) says whether the file is really on
    this computer: reading one that is only in the cloud would download it, so that one has no picture and no line."""
    out = {}
    for path in paths:
        try:
            when = os.path.getmtime(path)
        except EnvironmentError:
            continue
        inside = (F.read(path) if local(path) else None) or {"picture": None, "types": []}
        out.setdefault(os.path.splitext(os.path.basename(path))[0], []).append(
            {"path": path, "when": when, "line": line(F.value(inside, LINE)), "picture": inside["picture"]})
    for files in out.values():
        files.sort(key=lambda f: f["when"], reverse=True)
    return out


def clock(text):
    """the seconds of a report's "2026-12-28 23:15", or None."""
    try:
        return time.mktime(time.strptime(text, "%Y-%m-%d %H:%M"))
    except (ValueError, TypeError, OverflowError):
        return None


def day(when):
    """28 Dec 2026, from a report's text or a file's seconds."""
    if when is None:
        return u""
    t = time.localtime(when if not hasattr(when, "strip") else clock(when) or 0)
    return u"%d %s %d" % (t[2], u"Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[t[1] - 1], t[0])


# ---- one family -------------------------------------------------------------------------------
class Row(object):
    """one family. Everything the window shows about it is worked out here."""
    def __init__(self, name, said, files, there, small):
        self.name, self.said, self.files, self.there, self.small = name, said, files, there, small
        self.group = OTHER
        sizes = (said or {}).get("sizes") or [0, 0]
        self.passed = bool(said) and (said["result"] == u"PASS" or said["result"] == u"INCOMPLETE" and said.get("left") is False and 0 < sizes[1] == sizes[0])
        self.file, self.behind, self.sure = self._file()
        own = self.file and self.file["line"]
        whole = ((said or {}).get("whole") or u"").split(u":")[-1][:8]
        self.newest = (said["recipe"], said["version"], whole or None) if said else own or None
        self.version = self.newest[1] if self.newest else None
        self.recipe = self.newest[0] if self.newest else None
        self.here = self._here()
        self.mark, self.state = self._state()

    def _file(self):
        """(the file to load, whether it is an older one, whether it surely is the newest). A file with a version line says so itself,
        and the record knows the file a family was built in. Any other one that was saved after the test is likely it, no more."""
        if not self.files:
            return None, False, False
        if not self.said:
            return self.files[0], False, True
        whole = (self.said.get("whole") or u"").split(u":")[-1][:8]
        for f in self.files:
            if f["line"] and (f["line"][2] == whole if whole else f["line"][:2] == (self.said["recipe"], self.said["version"])):
                return f, False, True
        for f in self.files:
            if self.said.get("saved") and not f["line"] and os.path.normcase(f["path"]) == os.path.normcase(self.said.get("file") or u""):
                return f, False, True
        tested = clock(self.said.get("when"))
        for f in self.files:
            if not f["line"] and tested is not None and f["when"] >= tested:
                return f, False, False
        return self.files[0], True, False

    def _here(self):
        """same, older, newer, other, unknown, or None when the project doesn't have it."""
        if not self.there:
            return None
        mine = line(self.there["line"])
        if not mine or not self.newest:
            return u"unknown"
        if mine[2] == self.newest[2] or not self.newest[2] and mine[:2] == self.newest[:2]:
            return u"same"
        if mine[0] != self.newest[0] or mine[1] == self.newest[1]:
            return u"other"
        return u"older" if mine[1] < self.newest[1] else u"newer"

    def _state(self):
        if self.here == u"older":
            return LOOK, u"Older in this %s"
        if self.here == u"other":
            return LOOK, u"Different in this %s"
        if not self.said:
            return (NONE, u"No test report here") if self.newest else (NONE, u"Not made with Poch\u00e9")
        if not self.passed:
            return (LOOK, u"One step left") if self.said["result"] == u"INCOMPLETE" else (STOP, u"Didn't pass")
        if not self.file:
            return STOP, u"Passed, file not found"
        if self.behind:
            return LOOK, u"Passed, older file saved"
        return (OK, u"Passed and saved") if self.sure else (OK, u"Passed, file found")

    def picture(self):
        return ([f["picture"] for f in ([self.file] if self.file else []) + self.files if f["picture"]] or [None])[0]


def shared(ids):
    """what the names of these recipes have in common: timber-door for its base and its header."""
    parts = [i.split(u"-") for i in ids]
    same = []
    for words in zip(*parts):
        if len(set(words)) > 1:
            break
        same.append(words[0])
    return u" ".join(w.capitalize() for w in same)


def of_poche(places):
    return tuple(os.path.normcase(os.path.abspath(p)) + os.sep for p in places)


def rows(record, files, project=None, built=()):
    """[Row], sorted by group and name. built = the folders where Build Family saves small parts by itself."""
    record = dict((n, r) for n, r in record.items() if r["recipe"] != TRIAL)
    inside, out = of_poche(built), []
    for name in set(record) | set(files):
        own = files.get(name) or []
        small = bool(own) and bool(inside) and all(os.path.normcase(os.path.abspath(f["path"])).startswith(inside) for f in own)
        out.append(Row(name, record.get(name), own, (project or {}).get(name), small))
    ids = {}
    for r in out:                                    # recipes of one real thing start with the same two words
        if r.recipe:
            ids.setdefault(tuple(r.recipe.split(u"-")[:2]), set()).add(r.recipe)
    for r in out:
        if r.recipe:
            r.group = shared(sorted(ids[tuple(r.recipe.split(u"-")[:2])]))
    return sorted(out, key=lambda r: (r.group == OTHER, r.group.lower(), r.small, r.name.lower()))


def shown(all_rows, what=ALL, search=u""):
    """the rows that fit a filter and every word of a search."""
    words = search.lower().split()
    fits = {ALL: lambda r: True, HERE: lambda r: r.here is not None, OLDER: lambda r: r.here in (u"older", u"other"),
            UNSAVED: lambda r: r.passed and (not r.file or r.behind)}[what]
    return [r for r in all_rows if fits(r) and all(w in (r.name + u" " + r.group).lower() for w in words)]


# ---- the words ------------------------------------------------------------------------------------
def many(n, one, more=None):
    return u"%d %s" % (n, one if n == 1 else more or one + u"s")


def top(all_rows, kind):
    """the line under the title. kind = project, family, or None when nothing is open."""
    if not all_rows:
        return u"Nothing here yet. Families you build with Build Family show up here by themselves."
    n = len(shown(all_rows, OLDER))
    return many(len(all_rows), u"family", u"families") + u" on your computer." + (
        u"" if not kind else u" This %s holds another version of %d." % (kind, n) if n else
        u" This %s holds no older version that Poch\u00e9 can see." % kind)


def facts(r, kind):
    """[(label, mark, text)] for the family that is open on the right."""
    said, out = r.said, []
    out.append((u"Newest", None, u"Version %d" % r.version if r.version is not None else u"It has no version"))
    if said:
        ok, of = said.get("sizes") or [0, 0]
        many_sizes = u"%d of %s" % (ok, many(of, u"size")) if ok != of else many(of, u"size")
        word = u"Passed" if said["result"] == u"PASS" else u"Every size passed, with a step by hand" if r.passed else (
            u"One step left" if said["result"] == u"INCOMPLETE" else u"Didn't pass")
        out.append((u"Tests in Revit", OK if r.passed else LOOK if said["result"] == u"INCOMPLETE" else STOP,
                    u", ".join(x for x in (word, many_sizes if of else u"", day(said.get("when"))) if x)))
    else:
        out.append((u"Tests in Revit", NONE, u"No report on this computer"))
    if r.file:
        out.append((u"File", LOOK if r.behind else OK, (
            u"An older one, saved %s" if r.behind else u"Saved %s" if r.sure else u"Saved %s, after the test. It can't say its version") % day(r.file["when"])))
    else:
        out.append((u"File", STOP, u"Not in the folders Poch\u00e9 looks in"))
    if kind:
        words = {None: (NONE, u"Not loaded"), u"same": (OK, u"The newest"), u"unknown": (NONE, u"It can't say its version"),
                 u"older": (LOOK, u"An older version"), u"newer": (OK, u"Newer than your file"), u"other": (LOOK, u"A different version")}
        mark, text = words[r.here]
        mine = line(r.there["line"]) if r.there else None
        if mine and mine[1] != r.version:
            text = u"Version %d" % mine[1]
        out.append((u"This %s" % kind, mark, text + (u", placed %s" % many(r.there["placed"], u"time") if r.there else u"")))
    return out


def steps(r, kind):
    """(title, [what to do]) for a person, or None."""
    if r.passed and (not r.file or r.behind):
        return u"To save it", [u"If the family is still open in Revit, save it as %s.rfa." % r.name,
                               u"If you saved it somewhere else, click Add a folder below and pick that folder.",
                               u"If it was closed without saving, build it again."]
    if r.here in (u"older", u"other") and r.file:
        return u"To update this %s" % kind, [u"Click Open folder. This window closes.",
                                             u"In Revit, use Insert > Load Family and pick the file.",
                                             u"Choose \u201cOverwrite the existing version\u201d. The sizes you set here stay."]
    if r.here == u"unknown" and r.recipe:
        return u"About its version", [u"This one was built before Poch\u00e9 wrote the version into a family. Load the newest file, "
                                      u"and if it was built since then, Poch\u00e9 can tell the next time."]
    return None


# ---- the folders a person added ----------------------------------------------------------------------
def folders(path):
    try:
        with io.open(path, encoding="utf-8-sig") as f:
            return [x.strip() for x in f if x.strip()]
    except EnvironmentError:
        return []


def add_folder(path, folder):
    """keeps one more folder. The list is plain text, one folder on a line."""
    now = folders(path)
    if os.path.normcase(folder) not in [os.path.normcase(x) for x in now]:
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"\n".join(now + [folder]) + u"\n")
