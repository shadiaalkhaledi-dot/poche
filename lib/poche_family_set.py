# -*- coding: utf-8 -*-
"""One click for all the small parts of a recipe: every family that has no other family inside it.

Each one is built in a new family file of its own, made from its template and never shown on screen, tested at every size, and
saved in one new folder. What Revit couldn't build right is not saved. The bigger family that holds the parts is still built by
itself, in the family that is open, after a person has loaded the parts. No family is ever loaded from here.

Not in poche_family_run.FILES: what a family is built with is the same code, one at a time.

Calls checked against Poche's Revit 2025 reference: Application.NewFamilyDocument, Document: SaveAs Close PathName. Nobody has
seen them run in Revit yet, so the first set shows whether a family builds in a file that isn't on screen.
"""
import io
import json
import os
import shutil
import time

import poche_family_recipe as R
import poche_family_report as report
import poche_family_run as run

FORMAT = u"dlg-report-set/1"
CATEGORY = u"Revit didn't let Poch\u00e9 change it"   # in the engine's words when a part has to become a door and can't
DRAWN_SINCE = 18                                     # the first engine that draws every part as this one does. Raise it with any
                                                     # change to how a part is drawn, or an older one is taken for the same


def small_parts(recipe):
    """the families of a recipe that need no other family first."""
    return [f for f in recipe["families"] if not R.needs(f)]


def built_before(reports, recipe):
    """{family: {"when", "folder"}} for the small parts that a report in this folder says passed in Revit, drawn exactly as they
    are in this recipe. A report from before engine 17 can't say so, and doesn't count. folder = the name of the set's folder, None for one built by itself. It doesn't say the file still exists,
    so a person decides."""
    prints = dict((f["name"], R.part_print(recipe, f)) for f in small_parts(recipe))
    found = {}
    for x in sorted(os.listdir(reports)) if os.path.isdir(reports) else []:
        if not x.endswith(u".json"):
            continue
        try:
            with io.open(os.path.join(reports, x), encoding="utf-8") as f:
                r = json.load(f)
            if r["where"] != u"revit":
                continue
            if r["format"] == FORMAT:
                kept = [p["family"] for p in r["parts"] if p["saved"]]
                all_of = [(one, r["folder"]) for one in r["reports"] if one["job"] in kept]
            else:
                all_of = [(r, None)]
            for one, folder in all_of:
                same = one["result"] == report.PASSED and one["recipe"].get("part") and one["recipe"]["part"] == prints.get(one["job"])
                same = same and int(one["versions"].get("engine") or 0) >= DRAWN_SINCE
                if same and one["when"] >= found.get(one["job"], one)["when"]:
                    found[one["job"]] = {"when": one["when"], "folder": folder}
        except (EnvironmentError, ValueError, KeyError, TypeError, AttributeError):      # a file that isn't a report says nothing
            continue
    return found


def new_folder(base, name):
    """the path of a folder that isn't there yet, so nothing is ever written over."""
    path, n = os.path.join(base, name), 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(base, u"%s (%d)" % (name, n))
    return path


def build(app, recipe, standards, templates, folder, reports, how, where=u"revit", code=None, listen=None, leave_out=()):
    """build and save every small part that isn't in leave_out. templates = {template name: path}. folder = where the families go, reports = where the one
    report goes. {"rows": [{"family", "result", "saved", "why", "done"}], "folder", "file", "text", "problems"}"""
    rows, when, versions = [], u"" + time.strftime("%Y-%m-%d %H:%M"), {}
    title = u"%s v%s %s %s set" % (recipe["id"], recipe["version"], where, when.replace(u":", u""))
    each, out = os.path.join(reports, title), {"rows": rows, "folder": folder, "file": None, "text": None, "problems": []}
    for f in [f for f in small_parts(recipe) if f["name"] not in leave_out]:
        row = {"family": f["name"], "result": u"BROKE", "saved": None, "why": u"", "done": None}
        rows.append(row)
        doc = None
        try:
            doc = app.NewFamilyDocument(templates[f["template"]])
            row["done"] = run.run(doc, recipe, standards, f["name"], each, how, where, code, listen, try_hollow=False, try_round=False, try_swap=False)
            r = row["done"]["report"]
            row["result"], versions = r["result"], r["versions"]
            bad = [c for c in r["cases"] if c.get("faults")]
            if r["break"]:
                row["why"] = u"Step %s, %s: %s" % (r["break"]["step_number"], r["break"]["step"], r["break"]["error"])
            elif bad:
                row["why"] = u"%d of %d test sizes went wrong." % (len(bad), len([c for c in r["cases"] if not c.get("skipped")]))
            else:
                save(doc, folder, f["name"], row)
        except Exception as ex:                      # one part that fails must not cost the others
            row["why"] = u"%s" % ex
        finally:
            close(doc, row)
        out["problems"] = [p for r in rows if r["done"] for p in r["done"]["problems"]]
        try:                                         # after every part, so a click that stops halfway leaves what it has
            finish(out, recipe, reports, title, where, when, versions)
        except Exception as ex:
            out["problems"].append(u"The report of the set could not be saved in %s (%s). The report of each part is in %s." % (reports, ex, each))
    return out


def save(doc, folder, name, row):
    if not os.path.isdir(folder):
        os.makedirs(folder)
    path = os.path.join(folder, name + u".rfa")
    doc.SaveAs(path)
    if not os.path.isfile(path):
        raise IOError(u"Revit raised no error, but there is no file at %s." % path)
    row["saved"] = path
    catalog = row["done"]["catalog"]
    if catalog:                                      # Revit looks for it beside the family
        shutil.copy(catalog, folder)


def close(doc, row):
    if doc is None:
        return
    try:
        doc.Close(False)
    except Exception as ex:
        row["why"] = (row["why"] + u" Its file could not be closed: %s" % ex).strip()


def finish(out, recipe, reports, title, where, when, versions):
    """one file to upload, with every part's own report in it, and the same to read."""
    if not os.path.isdir(reports):
        os.makedirs(reports)
    parts = [{"family": r["family"], "result": r["result"], "saved": bool(r["saved"]), "why": r["why"]} for r in out["rows"]]
    done = [r["done"]["report"] for r in out["rows"] if r["done"]]
    whole = {"format": FORMAT, "where": where, "when": when, "utc": u"" + time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "versions": versions,
             "recipe": {"id": recipe["id"], "version": recipe["version"], "fingerprint": R.fingerprint(recipe)}, "folder": os.path.basename(out["folder"]),
             "parts": parts, "reports": done}
    path = os.path.join(reports, title)
    with io.open(path + u".json", "w", encoding="utf-8") as f:
        f.write(report.as_json(whole))
    out["file"] = path + u".json"
    lines = [u"%s: %s%s%s" % (p["family"], p["result"], u", saved" if p["saved"] else u", not saved", u". " + p["why"] if p["why"] else u"") for p in parts]
    with io.open(path + u".txt", "w", encoding="utf-8") as f:
        f.write(u"\n".join(lines + [u"\n\n%s\n" % (u"=" * 60) + report.as_text(r) for r in done]))
    out["text"] = path + u".txt"


def load_too(left):
    """where the parts that were left out come from. left = {family: folder, None when only the person knows it}."""
    places = {}
    for name in sorted(left):
        places.setdefault(left[name], []).append(name)
    return [u"Load %s too, from %s." % (u" and ".join(places[p]), p or u"where you saved it" if len(places[p]) < 2 or p else u"where you saved them")
            for p in sorted(places, key=lambda p: p or u"")]


def unfinished(done, recipe, name):
    """why a saved part can't be used yet, or None. A setting that a person can make in it is a step, no reason."""
    r = done["report"]
    if r["result"] == report.PASSED or r.get("look") or r["result"] != report.INCOMPLETE:
        return None
    rest = dict(r, refused=[x for x in r["refused"] if not x.get("why")])
    return None if r["refused"] and not run.left_open(rest) else run.summary(done, recipe, name)[0]


def summary(out, recipe, left=None):
    """(headline, [what to do now]) in plain words. left = the parts left out, see load_too."""
    rows, open_yet, by_hand, tables = out["rows"], [], [], False
    kept = [r for r in rows if r["saved"]]
    for r in kept:
        one, why = r["done"]["report"], unfinished(r["done"], recipe, r["family"])
        tables = tables or bool(r["done"]["catalog"])
        if why:
            open_yet.append(u"Don't load %s yet. %s" % (r["family"], why))
            continue
        ticks = [n for g in one.get("to_lock") or [] for n in g["names"]]
        hand = [x["why"] for x in one["refused"] if x.get("why")] + ([u"Look at %s first: Revit had to be asked twice there" % u", ".join(
            l["name"] for l in one["look"])] if one.get("look") else []) + ([u"In Family Types, tick Lock beside %s" % u", ".join(ticks)] if ticks else [])
        if hand:
            by_hand.append(u"Open %s.rfa. %s. Then save it." % (r["family"], u". ".join(hand)))
    steps = [u"Upload the one report to the family page: %s" % out["file"] if out["file"] else u"The report could not be saved. Send a picture of this page."]
    if kept:
        steps.append(u"The parts are in this folder: %s" % out["folder"])
    steps += open_yet + by_hand
    if len(kept) < len(rows):
        stuck = [r["family"] for r in rows if r["done"] and CATEGORY in ((r["done"]["report"]["break"] or {}).get("error") or u"")]
        other = [r["family"] for r in rows if not r["saved"] and r["family"] not in stuck]
        for n in stuck:                              # nothing to wait for: a person makes the file and switches it, and builds that one part
            f = R.family_of(recipe, n)
            steps.append(u"%s: use File > New > Family and pick %s. In Create > Family Category and Parameters pick %s. Then click Build Family, pick %s, and save it as %s.rfa in %s." % (
                n, f["template"], f["category"], n, n, out["folder"]))
        if other:
            steps.append(u"%s went wrong and %s not saved. Wait for a new file for %s." % (
                u" and ".join(other), u"was" if len(other) == 1 else u"were", u"it" if len(other) == 1 else u"them"))
        return u"%d of %d parts are built and saved.%s" % (len(kept), len(rows), u" %d of those isn't finished." % len(open_yet) if len(open_yet) == 1 else
                                                           u" %d of those aren't finished." % len(open_yet) if open_yet else u""), steps
    if open_yet:
        return u"All %d parts are saved, but %s finished." % (len(rows), u"1 isn't" if len(open_yet) == 1 else u"%d aren't" % len(open_yet)), steps
    names = [r["family"] for r in rows] + list(left or {})
    for f in [f for f in recipe["families"] if [n for n in R.needs(f) if n in names]][:1]:
        steps += [u"Use File > New > Family and pick %s." % f["template"],
                  u"Use Insert > Load Family. Open that folder, select every family in it, and click Open. Leave out any with a number at the end of its name, like .0001: those are Revit's own backups."] + (
                  [u"If Revit opens a Specify Types window, select every row in it and click OK."] if tables else []) + load_too(left or {}) + [
                  u"Click Build Family again and pick %s." % f["name"]]
    return u"All %d parts are built, tested and saved." % len(rows), steps
