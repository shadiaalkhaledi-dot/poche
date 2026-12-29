# -*- coding: utf-8 -*-
"""What is known about every family that was built on this computer: passed or not, when, by which engine, and where its file is.

It reads the reports and looks for the files each time. Nobody keeps a list by hand, so none can go wrong.

    record(reports, places)          {family: {...}}, from the newest Revit report of each family
    stands(recipe, reports, places)  the same for the families of one recipe, in the order they are built, with what is still to do
    next_step(recipe, rows)          the one thing to do now, or None when all are built and saved

places = the folders to look in for the .rfa files, the ones inside them too. "Saved" is only said of the file that a report is about:
the one the click saved itself, or the one the family was built in (own_file), saved after the report. A family that was saved
anywhere else counts as passed, and its file as not known.

It also moves Revit's own backups (Name.0001.rfa) out of the folders with parts, so none is loaded by mistake: see tidy().
"""
import io
import json
import os
import re
import shutil
import time

import poche_family_recipe as R
import poche_family_report as report
import poche_family_run as run

SET = u"dlg-report-set/1"
DRAWN_SINCE = 18                                     # the first engine that draws every part as this one does. Raise it with any
                                                     # change to how a part is drawn, or an older one is taken for the same
BACKUP = re.compile(r"^(.+)\.\d{4}\.rfa$", re.I)
SAVED, PASSED, OLDER, STEP, WRONG, OTHER, TO_DO = u"saved", u"passed", u"passed before", u"step left", u"went wrong", u"drawn differently", u"to do"


def reports_in(folder, names=None):
    """[(one report, the set's folder or None, saved by the click, the file's own time)] of what ran in Revit, newest first.
    names = only of these families: a file that names none of them isn't taken apart."""
    out = []
    for x in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not x.endswith(u".json"):
            continue
        path = os.path.join(folder, x)
        try:
            with io.open(path, encoding="utf-8") as f:
                text = f.read()
            if names is not None and not [n for n in names if n in text]:
                continue
            r, at = json.loads(text), os.path.getmtime(path)
            if r["where"] != u"revit":
                continue
            if r["format"] == SET:
                kept = [p["family"] for p in r["parts"] if p["saved"]]
                found = [(one, r["folder"], one["job"] in kept, at) for one in r["reports"]]
            else:
                found = [(r, None, False, at)]
            for one in found:
                if (names is None or one[0]["job"] in names) and one[0]["when"] and one[0]["result"] and one[0]["recipe"]["version"] is not None:
                    out.append(one)
        except (EnvironmentError, ValueError, KeyError, TypeError, AttributeError):      # a file that isn't a report says nothing
            continue
    return sorted(out, key=lambda one: (one[0]["when"], one[3]), reverse=True)


def engine_of(r):
    try:
        return int(r["versions"].get("engine") or 0)
    except (KeyError, TypeError, ValueError, AttributeError):
        return 0


def files_in(places):
    """{file name: [paths]} of the families in these folders. Revit's backups don't count."""
    out = {}
    for place in places:
        for root, _, names in os.walk(place):
            for n in names:
                if n.lower().endswith(u".rfa") and not BACKUP.match(n):
                    out.setdefault(n.lower(), []).append(os.path.join(root, n))
    return out


def own_file(r):
    """the file this family was built in, or None: a new family that had no file yet, or a report from before Poch\u00e9 wrote it down."""
    path = r.get("family_file")
    return os.path.normpath(os.path.expanduser(path)) if path else None


def for_report(path):
    """a path as a report names it: without the person's own folder."""
    own = os.path.expanduser(u"~")
    return u"~" + path[len(own):] if path.lower().startswith(own.lower() + os.sep) else path


def file_of(one, files, every=()):
    """(path or None, sure). Sure = it is the file that this report is about: the click saved it there, or a person saved the family it was
    built in after the report. every = all reports: a file that was saved after a later build in the same family is that one's."""
    r, folder, kept, at = one
    own = own_file(r) if folder is None else None
    if own and os.path.isfile(own):
        saved = os.path.getmtime(own)
        later = [o for o in every if o[1] is None and o[0]["job"] == r["job"] and own_file(o[0]) == own and at < o[3] <= saved]
        if at <= saved and not later:
            return own, True
    paths = files.get((r["job"] + u".rfa").lower(), [])
    mine = [p for p in paths if kept and os.path.basename(os.path.dirname(p)) == folder]
    if mine:
        return mine[0], True
    if not paths:
        return None, False
    return max(paths, key=os.path.getmtime), False


def left(r):
    """is there still a step before this family can be used? False when it passed, or when only a setting by hand is left that doesn't
    keep it from being used. None when it went wrong."""
    if r["result"] != report.INCOMPLETE:
        return False if r["result"] == report.PASSED else None
    if [k for k in ("to_place", "to_link", "by_hand", "look") if r.get(k)]:
        return True
    return not r.get("refused") or bool(run.left_open(dict(r, refused=[x for x in r["refused"] if not x.get("why")])))


def told(one, files, every=()):
    r = one[0]
    path, sure = file_of(one, files, every)
    tested = [c for c in r.get("cases") or [] if not c.get("skipped")]
    return {"recipe": r["recipe"].get("id"), "version": r["recipe"].get("version"), "group": r["recipe"].get("detail"), "part": r["recipe"].get("part"),
            "whole": r["recipe"].get("whole"), "result": r["result"], "when": r["when"], "where": r["where"], "engine": engine_of(r) or None,
            "code": (r.get("versions") or {}).get("code"), "sizes": [len([c for c in tested if not c.get("faults")]), len(tested)], "file": path,
            "saved": sure, "left": left(r), "saved_when": u"" + time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(path))) if path else None}


def record(reports, places):
    """{family: {"recipe", "version", "group", "part", "whole", "result", "when", "where", "engine", "code", "sizes": [passed, tested],
    "file", "saved", "saved_when", "left"}} from the newest report of each family. None = not known. "saved" = the file is the one the report is
    about. Without it the file has the family's name, and may be an older one. "left": see left()."""
    files, every, out = files_in(places), reports_in(reports), {}
    for one in every:
        if one[0]["job"] not in out:
            out[one[0]["job"]] = told(one, files, every)
    return out


def same(one, part, since=DRAWN_SINCE):
    """did this report draw the family exactly as it is now? A report from before engine 17 can't say so."""
    return bool(one[0]["recipe"].get("part")) and one[0]["recipe"]["part"] == part and engine_of(one[0]) >= since


def stands(recipe, reports, places):
    """[{"family", "state", "small", "done", and what told() gives}] of a recipe's families, in the order they are built."""
    names = [f["name"] for f in recipe["families"]]
    every, files, rows = reports_in(reports, names), files_in(places), []
    for f in recipe["families"]:
        mine = [one for one in every if one[0]["job"] == f["name"]]
        part = R.part_print(recipe, f)
        now, older = [one for one in mine if same(one, part)], [one for one in mine if same(one, part, 0) and left(one[0]) is False]
        row = {"family": f["name"], "state": OTHER if mine else TO_DO, "small": not R.needs(f)}
        good = [one for one in now if left(one[0]) is False]
        kept = [one for one in good if file_of(one, files, every)[1]]
        if kept or good:                             # a later try that went wrong doesn't spoil the file that passed
            row.update(told((kept or good)[0], files, every), state=SAVED if kept else PASSED)
        elif now:
            row.update(told(now[0], files, every), state=STEP if left(now[0][0]) else WRONG)
        elif older:
            row.update(told(older[0], files, every), state=OLDER)
        rows.append(row)
    fine = [r["family"] for r in rows if r["state"] in (SAVED, PASSED)]
    for r in rows:                                   # from an older Poch\u00e9, but what holds it has passed since: nothing to do
        r["done"] = r["family"] in fine or r["state"] == OLDER and bool([f for f in recipe["families"] if f["name"] in fine and r["family"] in R.needs(f)])
    return rows


def words(row):
    """one family's state in a few words."""
    when = u", %s" % row["when"] if row.get("when") else u""
    return {SAVED: u"Passed and saved" + when, PASSED: u"Passed%s. Poch\u00e9 doesn't know whether it was saved" % when,
            OLDER: u"Passed%s, with an older Poch\u00e9" % when, STEP: u"Built%s, with a step left by hand" % when, WRONG: u"Went wrong%s" % when,
            OTHER: u"Built before, but it is drawn differently now", TO_DO: u"Still to do"}[row["state"]]


def next_step(recipe, rows):
    """the one thing to do now, in a line. None when every family passed and is saved."""
    open_yet = [r for r in rows if not r["done"]]
    small = [r for r in open_yet if r["small"]]
    if len(small) > 1:
        return u"Click Build Family and pick the small parts in one go. %d of them are still to do." % len(small)
    if open_yet:
        first = (small or open_yet)[0]
        return {STEP: u"Finish the step by hand in %s, then click Build Family to check it.", WRONG: u"%s went wrong. Send its report, and wait for a new file.",
                }.get(first["state"], u"Click Build Family and pick %s.") % first["family"]
    loose = [r["family"] for r in rows if r["state"] == PASSED]
    if loose:
        return u"All of them passed. Check that you saved %s." % (loose[0] if len(loose) == 1 else u"these %d: %s" % (len(loose), u", ".join(loose)))
    return None


def where_parts_are(names, rows):
    """[(folder or None, [families])] for the parts to load, folders first."""
    at = dict((r["family"], os.path.dirname(r["file"]) if r["state"] == SAVED else None) for r in rows)
    out = {}
    for n in names:
        out.setdefault(at.get(n), []).append(n)
    return sorted(out.items(), key=lambda x: (x[0] is None, x[0] or u""))


def tidy(folder, backups):
    """move Revit's backups of the families in this folder, and in the ones inside it, to a folder of their own. Only a file with
    the name of a family beside it and Revit's own number: Name.0001.rfa beside Name.rfa. Nothing is deleted. [new paths]"""
    moved = []
    for root, _, names in os.walk(folder):
        there = set(n.lower() for n in names)
        for n in names:
            hit = BACKUP.match(n)
            if not hit or hit.group(1).lower() + u".rfa" not in there:
                continue
            into = os.path.join(backups, os.path.relpath(root, folder))
            path, i = os.path.join(into, n), 1
            while os.path.exists(path):
                i += 1
                path = os.path.join(into, u"%s (%d).rfa" % (n[:-4], i))
            try:
                if not os.path.isdir(into):
                    os.makedirs(into)
                shutil.move(os.path.join(root, n), path)
                moved.append(path)
            except EnvironmentError:                 # Revit still holds it: the next click takes it
                continue
    return moved
