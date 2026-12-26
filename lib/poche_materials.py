# -*- coding: utf-8 -*-
"""Which material each of a family's material parameters gets, for the Family Materials button. No Revit in here.

The rule: a material that is already in the project is used, and one is created only when there isn't one.

What each parameter wants comes from a materials list (format poche-materials/1), a data file that never goes into
this repository:
  {"format": "poche-materials/1", "version": 1,
   "families": ["start of a family name", ...]        the families this list is for. Without it, all of them
   "parameters": {"<material parameter>": "<material name>"},
   "materials": {"<material name>": {
       "near":         [["word", "word"], ...]   a project material with all the words of one group is offered instead
       "color":        [r, g, b],
       "transparency": 0 to 100,
       "class", "category", "description": text,
       "cut_pattern":  drafting pattern name, or "<Solid fill>",
       "cut_color":    [r, g, b],
       "look_from":    [appearance or material names, best first]   its rendered look is copied from the first one found
   }}}
"""
import io
import json
import os
import re

FORMAT = u"poche-materials/1"
SOLID = u"<Solid fill>"
BIGGEST = 1000000                                    # bytes. A list is far smaller
FORBIDDEN = u"{}[]|;<>?`~"                           # what Revit refuses in a material's name


def plain(name):
    """a name without capitals, spaces and signs, so 05_Stainless Steel_Satin and 05 Stainless-Steel Satin are one."""
    return re.sub(r"[\W_]+", u"", (name or u"").lower(), flags=re.UNICODE)


def faults(data):
    """every reason a list can't be used, in plain words. Empty means it can."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return [u"This is not a materials list."]
    parameters, materials = data.get("parameters"), data.get("materials")
    if not isinstance(parameters, dict) or not isinstance(materials, dict):
        return [u"The list has no parameters or no materials."]
    out = [u"%s wants %s, which the list doesn't describe." % (p, m) for p, m in sorted(parameters.items())
           if m not in materials]
    for name, m in sorted(materials.items()):
        if any(c in FORBIDDEN for c in name):
            out.append(u"%s has a sign Revit refuses in a name." % name)
        for key in ("color", "cut_color"):
            c = m.get(key)
            if (c is None and key == "color") or (c is not None and (
                    len(c) != 3 or not all(isinstance(x, int) and 0 <= x <= 255 for x in c))):
                out.append(u"%s: %s must be three whole numbers from 0 to 255." % (name, key))
        t = m.get("transparency", 0)
        if not isinstance(t, int) or not 0 <= t <= 100:
            out.append(u"%s: transparency must be a whole number from 0 to 100." % name)
    return out


def read(path):
    """a list from disk, or None when the file is something else."""
    try:
        if os.path.getsize(path) > BIGGEST:
            return None
        with io.open(path, encoding="utf-8-sig") as f:
            data = json.loads(f.read())
    except (IOError, OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("format") == FORMAT else None


def newest(folders):
    """(path, list) with the highest version in these folders, the newest file first when versions are equal.
    (None, None) without one."""
    hits = []
    for folder in folders:
        if os.path.isdir(folder):
            for n in os.listdir(folder):
                if n.lower().endswith(".json") and u"material" in n.lower():
                    path = os.path.join(folder, n)
                    data = read(path)
                    if data:
                        hits.append((data.get("version", 0), os.path.getmtime(path), path, data))
    if not hits:
        return None, None
    best = max(hits, key=lambda h: h[:2])
    return best[2], best[3]


def wanted(parameter, data):
    """the material name the list gives this parameter, or None."""
    for name, material in data["parameters"].items():
        if plain(name) == plain(parameter):
            return material
    return None


def covers(family, data):
    """is the list for this family? One parameter name, such as Hardware, can mean another finish in another family."""
    starts = data.get("families")
    return starts is None or any(family.lower().startswith(s.lower()) for s in starts)


def same(name, project):
    """the project's own material with this name, exact first, then without looking at capitals, spaces and signs."""
    if name in project:
        return name
    hits = sorted(n for n in project if plain(n) == plain(name))
    return hits[0] if hits else None


def near(name, data, project):
    """materials in the project that may serve instead. Names in the numbered form (05_...) come first."""
    groups = data["materials"][name].get("near") or []
    hits = [n for n in project if any(g and all(w.lower() in n.lower() for w in g) for g in groups)]
    return sorted(hits, key=lambda n: (re.match(r"\d\d_", n) is None, len(n), n.lower()))


def plan(empty, data, project):
    """[{"parameter", "wants", "do", "material", "near"}] for the parameters that have an empty slot.
    do is "use" (it is in the project), "ask" (something close is), "create", or "pick" (the list doesn't know it)."""
    rows = []
    for parameter in empty:
        name = wanted(parameter, data)
        row = {"parameter": parameter, "wants": name, "near": [], "material": None}
        if name is None:
            row["do"] = u"pick"
        else:
            row["material"] = same(name, project)
            row["near"] = [] if row["material"] else near(name, data, project)
            row["do"] = u"use" if row["material"] else u"ask" if row["near"] else u"create"
            row["material"] = row["material"] or (name if row["do"] == u"create" else None)
        rows.append(row)
    return rows


def to_create(rows):
    """each new material once, in the order of the parameters."""
    out = []
    for r in rows:
        if r["do"] == u"create" and r["material"] not in out:
            out.append(r["material"])
    return out


def as_text(result):
    """the report that goes back to whoever wrote the list."""
    lines = [u"FAMILY MATERIALS", u"family     %s" % result["family"], u"list       version %s" % result["version"],
             u"when       %s" % result["when"], u"result     %s" % result["result"], u"", u"PARAMETERS"]
    for r in result["rows"]:
        lines.append(u"%s: %s%s, %d of %d set" % (r["parameter"], r["material"] or u"left empty",
                     u" (created)" if r["do"] == u"create" else u"", r["held"], r["slots"]))
    for title, key in ((u"ALREADY HAD A MATERIAL, LEFT ALONE", "kept"), (u"NOTES", "notes")):
        if result[key]:
            lines += [u"", title] + result[key]
    return u"\n".join(lines) + u"\n"
