# -*- coding: utf-8 -*-
"""Build the families of a recipe in the simulator, with the engine the Poché button uses.

    python build_family.py <recipe.json> [--standards <standards.json>] [--family <name>] [--out <folder>]

Families are built in the order of the recipe. Each finished one is loaded into the next, the way you
load it by hand. Approval isn't asked for here: the simulator is where a recipe is tried out first."""
import io
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "..", "lib")
for _p in (HERE, LIB):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import hosts
import poche_family_recipe as R
import poche_family_report as report
import simulate
import standin
import walls

STANDARDS = "/mnt/project-files/Family standards/standards.json"
ENGINE = os.path.join(LIB, "poche_family_engine.py")
LAUNCH = os.path.join(HERE, "launch_engine.py")


def template_of(templates, standards, family):
    """the empty family as the person hands it over. Where the standards allow it, they have switched its category first."""
    entry = standards["templates"][family["template"]]
    out = templates.get(family["template"]) or templates[entry.get("category", family["category"])]
    if family["category"] in entry.get("category_by_hand", []) and not walls.is_based(entry):
        out = dict(out, category=family["category"], builtin="OST_" + family["category"])
    return out


def build(recipe, standards, name, families=(), engine_folder=LIB, prepare=None):
    """(report, finished family or None). prepare(sim) changes how the simulated Revit behaves, for a test."""
    family = R.family_of(recipe, name)
    call_list, templates = simulate.data()
    sim = hosts.new_sim(call_list, template_of(templates, standards, family), "pyrevit", families)
    if walls.is_based(standards["templates"][family["template"]]):
        walls.put_wall(sim.state, entry=standards["templates"][family["template"]])
    if prepare:
        prepare(sim)
    names = {"DOC": sim.document, "RECIPE": recipe, "STANDARDS": standards, "NAME": name,
             "WHEN": time.strftime("%Y-%m-%d %H:%M")}
    result = hosts.run_script(LAUNCH, sim, [engine_folder], names, watch=os.path.join(engine_folder, "poche_family_engine.py"))
    return merged(result, recipe, name), sim.state


def merged(result, recipe, name):
    """the engine's own report, with what only the simulator knows added: what is not known, and how sure each call is."""
    r, sim = result.out, result.sim
    if r is None:                                    # stopped on something the simulator has no answer for
        r = simulate.report_of(result)
        r["job"] = name
        r["recipe"] = {"id": recipe["id"], "version": recipe["version"], "fingerprint": R.fingerprint(recipe), "family": name}
        return r
    b = r["break"]
    if b and sim.refusals:
        hit = sim.refusals[-1]
        if hit["error"].startswith(b["error"]):
            b.update(call=hit["call"], kind=hit["kind"], why=hit["why"])
    unknown = [dict(n) for n in sim.notes.values()]
    sure = dict((k, len([v for v in sim.used.values() if v == k])) for k in standin.LABELS)
    versions = dict(r["versions"], simulator=simulate.VERSION, Revit="2025", host=sim.host)
    out = report.make_report("simulator", name, r["when"], versions, b, r["refused"], r["log"], r["cases"], unknown, sure,
                             r["recipe"], locks=r["locks"], by_hand=r["by_hand"], late=r["late"], to_place=r["to_place"], to_link=r["to_link"],
                             unproven=sorted(k for k, v in sim.used.items() if v in ("seen", "assumed")))
    out.update((k, r[k]) for k in ("revit_said", "dropped", "without", "to_lock", "by_hand", "to_place", "placed", "choices", "standards", "learned", "made", "outlines", "angles", "formulas", "shared", "found_hidden", "plane_types"))
    return out


def build_all(recipe, standards, only=None, engine_folder=LIB):
    """[(name, report)] for every 3D family, stopping at the first one that breaks."""
    out, families = [], []
    for f in recipe["families"]:
        r, state = build(recipe, standards, f["name"], families, engine_folder)
        if only in (None, f["name"]):
            out.append((f["name"], r))
        if r["break"] or not r["cases"] or f["name"] == only:
            break
        families.append((f["name"], state))
    return out


def file_name(r):
    return u"%s v%s %s %s" % (r["recipe"]["family"], r["recipe"]["version"], r["where"], r["when"].replace(":", ""))


def main(args):
    standards, only, out, paths = STANDARDS, None, None, []
    while args:
        a = args.pop(0)
        if a in ("--standards", "--family", "--out"):
            v = args.pop(0)
            standards, only, out = (v if a == "--standards" else standards, v if a == "--family" else only,
                                    v if a == "--out" else out)
        else:
            paths.append(a)
    if len(paths) != 1:
        return __doc__
    recipe = R.load(paths[0])
    for name, r in build_all(recipe, R.load(standards), only):
        print(report.as_text(r))
        if out:
            print("Saved: " + report.save(r, os.path.join(out, recipe["id"]), file_name(r)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
