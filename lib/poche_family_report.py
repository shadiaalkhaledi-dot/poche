# -*- coding: utf-8 -*-
"""One report for a family build, the same in the Revit simulator and in Revit.

make_report() gives a plain dictionary (format dlg-report/1), as_text() the readable version and
save() writes both. Nothing in here touches Revit, so it runs in IronPython 2.7 and in Python 3.
"""
import io
import json
import os

FORMAT = u"dlg-report/1"
STEPS = [u"template and category", u"family type", u"parameters", u"reference planes", u"dimensions and labels",
         u"subcategories", u"solids", u"locks", u"nested parts and links", u"visibility and detail levels",
         u"formulas", u"types", u"tests"]
KINDS = [u"script fault", u"wrong call", u"Revit refused it", u"a size that breaks", u"a formula"]

BROKE, FAILED, INCOMPLETE, CLEAN, PASSED = (u"BROKE", u"FAIL", u"INCOMPLETE", u"NO DIFFERENCE EXPECTED", u"PASS")


def text_of(value):
    return u"%s" % (value,)


def classify(kind_of_error, error, call=u"", namespace=u""):
    """which of the five kinds of fault this is."""
    words, call = text_of(error).lower(), text_of(call)
    if call.endswith(u"SetFormula") or u"formula" in words:
        return u"a formula"
    if (u"no method matches" in words or u"cannot be read" in words or u"has no attribute" in words
            or u"expected " in words and u", got " in words or u"overload" in words or u"takes exactly" in words):
        return u"wrong call"
    if u"too small" in words or u"tolerance" in words or u"must stay above zero" in words or kind_of_error == "SizeError":
        return u"a size that breaks"
    if text_of(namespace).startswith(u"Autodesk"):
        return u"Revit refused it"
    return u"script fault"


def make_break(step, error, error_type=u"", kind=None, call=u"", item=u"", lines=(), made=(), undone=True, why=u"",
               namespace=u""):
    """what the report says about the thing that stopped the build."""
    return {"step": step, "step_number": STEPS.index(step) + 1 if step in STEPS else None, "steps": len(STEPS),
            "call": call, "item": item, "lines": list(lines), "error": text_of(error), "error_type": error_type,
            "kind": kind or classify(error_type, error, call, namespace), "why": why,
            "made": [{"step": m.get("step"), "what": m.get("what"), "name": m.get("name") or u""} for m in made],
            "undone": undone}


def make_report(where, job, when, versions, broke=None, refused=(), log=(), cases=(), not_known=(), sure=None,
                recipe=None, output=()):
    """where = "simulator" or "revit". cases = [{"name", "numbers", "faults"}]. The result is worked out here,
    so neither side can call a run better than it was."""
    faults = [c for c in cases if c.get("faults")]
    if broke:
        result = BROKE
    elif faults:
        result = FAILED
    elif where != "revit":
        result = INCOMPLETE if not_known else CLEAN      # the simulator never says PASS
    else:
        result = PASSED if cases and not refused else INCOMPLETE
    return {"format": FORMAT, "where": where, "job": job, "when": when, "versions": dict(versions), "recipe": recipe,
            "result": result, "break": broke, "refused": list(refused), "log": list(log), "cases": list(cases),
            "not_known": list(not_known), "sure": sure or {}, "output": [text_of(o) for o in output]}


def count_made(made):
    order, seen = [], {}
    for m in made:
        what = m["what"] or u"thing"
        if what not in seen:
            order.append(what)
        seen[what] = seen.get(what, 0) + 1
    return u", ".join(u"%d %s" % (seen[w], w) for w in order)


def as_text(r):
    """the report in plain words, the break first."""
    out = [u"%s: %s" % (r["job"], r["result"]),
           u"%s, %s" % (u"Revit simulator" if r["where"] == "simulator" else u"Revit", r["when"]),
           u"Versions: " + u", ".join(u"%s %s" % (k, v) for k, v in sorted(r["versions"].items()))]
    if r["recipe"]:
        out.append(u"Recipe: %s version %s" % (r["recipe"].get("id"), r["recipe"].get("version")))
    b = r["break"]
    if b:
        out += [u"", u"WHERE IT BROKE"]
        out.append(u"Step %s of %s, %s" % (b["step_number"], b["steps"], b["step"]) if b["step_number"] else u"Before step 1")
        if b["call"] or b["item"]:
            out.append(u"Doing: " + u", ".join(x for x in (b["call"], b["item"]) if x))
        if b["lines"]:
            out.append(u"Script lines: " + u", ".join(text_of(n) for n in b["lines"]))
        out.append(u"Error: " + b["error"])
        if b["why"]:
            out.append(u"Why: " + b["why"])
        out.append(u"Kind of fault: " + b["kind"])
        out.append(u"Made before it broke: " + (count_made(b["made"]) or u"nothing"))
        out.append(u"Everything was undone. The family was not changed." if b["undone"] else
                   u"NOT undone. Close the family without saving.")
    if r["refused"]:
        out += [u"", u"REFUSED, BUT THE SCRIPT CARRIED ON (%d)" % len(r["refused"])]
        for x in r["refused"]:
            out.append(u"- line %s, %s: %s%s" % (x.get("line"), x.get("call"), x.get("error"),
                                                 u" (%s)" % x["why"] if x.get("why") else u""))
    if r["cases"]:
        bad = [c for c in r["cases"] if c.get("faults")]
        out += [u"", u"TEST SIZES: %d, with faults: %d" % (len(r["cases"]), len(bad))]
        for c in bad:
            out.append(u"- " + c["name"])
            out += [u"    " + text_of(f) for f in c["faults"]]
    if r["not_known"]:
        out += [u"", u"NOT KNOWN YET (%d)" % len(r["not_known"])]
        for n in r["not_known"]:
            out.append(u"- %s%s" % (n["what"], u". " + n["settle"] if n.get("settle") else u""))
    if r["sure"]:
        out += [u"", u"Revit calls used, by how sure we are: " + u", ".join(
            u"%s %d" % (k, r["sure"][k]) for k in (u"revit", u"reference", u"seen", u"assumed") if r["sure"].get(k))]
    if r["output"]:
        out += [u"", u"WHAT THE SCRIPT SAID"] + r["output"]
    return u"\n".join(out) + u"\n"


def save(r, folder, name):
    """write <name>.json and <name>.txt. Returns the path of the readable one."""
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(os.path.join(folder, name + u".json"), "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps(r, indent=1, sort_keys=True))
    path = os.path.join(folder, name + u".txt")
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(as_text(r))
    return path
