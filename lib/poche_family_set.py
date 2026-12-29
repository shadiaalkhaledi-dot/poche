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


def small_parts(recipe):
    """the families of a recipe that need no other family first."""
    return [f for f in recipe["families"] if not R.needs(f)]


def built_before(reports, recipe):
    """{family: {"when", "folder"}} for the small parts that a report in this folder says were built right in Revit, at the
    same test sizes. folder = the name of the set's folder, None for one built by itself. It doesn't say the file still exists,
    so a person decides. An older part is caught later: the bigger family checks its values when it goes in."""
    sizes = dict((f["name"], sorted(c["name"] for c in R.cases(recipe, f))) for f in small_parts(recipe))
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
                all_of = [(r, None)] if r["result"] == report.PASSED else []
            for one, folder in all_of:
                same = sorted(c["name"] for c in one["cases"]) == sizes.get(one["job"])
                if same and one["when"] >= found.get(one["job"], one)["when"]:
                    found[one["job"]] = {"when": one["when"], "folder": folder}
        except (EnvironmentError, ValueError, KeyError, TypeError):      # a file that isn't a report says nothing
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


def summary(out, recipe, left=None):
    """(headline, [what to do now]) in plain words. left = the parts left out, see load_too."""
    rows = out["rows"]
    kept = [r for r in rows if r["saved"]]
    steps = []
    for r in kept:
        one = r["done"]["report"]
        ticks = [n for _, names in report.to_tick(one) for n in names]
        hand = [x["why"] for x in one["refused"] if x.get("why")] + ([u"In Family Types, tick Lock beside %s" % u", ".join(ticks)] if ticks else [])
        if hand:
            steps.append(u"Open %s.rfa. %s. Then save it." % (r["family"], u". ".join(hand)))
    upload = u"Upload the one report to the family page: %s" % out["file"] if out["file"] else u"The report could not be saved. Send a picture of this page."
    if len(kept) < len(rows):
        steps.append(u"The parts that went wrong were not saved. Wait for a new file for them.")
        return u"%d of %d parts are built and saved." % (len(kept), len(rows)), [upload] + steps
    names = [r["family"] for r in rows] + list(left or {})
    for f in [f for f in recipe["families"] if [n for n in R.needs(f) if n in names]][:1]:
        steps += [u"Use File > New > Family and pick %s." % f["template"],
                  u"Use Insert > Load Family. Open the folder below, select every family in it, and click Open: %s" % out["folder"]] + load_too(left or {}) + [
                  u"Click Build Family again and pick %s." % f["name"]]
    return u"All %d parts are built, tested and saved." % len(rows), [upload] + steps
