# -*- coding: utf-8 -*-
"""A list of wall and ceiling types to make, as a data file. No Revit in here.

The file never goes into this repository: it holds an office's or a project's own types.
  {"format": "poche-types-library", "version": 1, "name": "what the list is",
   "materials": {"<material name>": {"near": [["word", "word"], ...]}},   as in poche_materials: what may serve instead
   "types": [{"set": "the heading it is picked under", "group": "Walls" or "Ceilings", "name": .., "function": "Interior",
              "fire_rating": as printed, "description": .., "comments": .., "check": what is still open, or absent,
              "layers": [{"function": "Finish2", "material": name or None, "mm": 16, "core": false}]}],
   "held": [{"name": .., "why": ..}]}
Layers run from the outside in, or the top down for a ceiling.
"""
import io
import json
import os

import poche_materials as M

FORMAT = u"poche-types-library"
FUNCTIONS = (u"Structure", u"Substrate", u"Insulation", u"Finish1", u"Finish2", u"Membrane")
WALLS = (u"Interior", u"Exterior", u"Coreshaft", u"Soffit")
FORBIDDEN = M.FORBIDDEN + u"\\:"


def faults(data):
    """every reason the list can't be used, in plain words"""
    out, seen = [], set()
    for t in data.get("types") or []:
        name, layers = t.get("name") or u"", t.get("layers") or []
        say = lambda words: out.append(u"%s: %s" % (name or u"A type without a name", words))
        if not name or any(c in FORBIDDEN for c in name):
            say(u"Revit refuses this name.")
        if (t.get("group"), name.lower()) in seen:
            say(u"it is in the list twice.")
        seen.add((t.get("group"), name.lower()))
        if t.get("group") not in (u"Walls", u"Ceilings"):
            say(u"it is not a wall or a ceiling.")
        if t.get("group") == u"Walls" and t.get("function") not in WALLS:
            say(u"it has no wall function.")
        core = [i for i, x in enumerate(layers) if x.get("core")]
        if not core or core != list(range(core[0], core[-1] + 1)):
            say(u"it needs one unbroken core.")
        for x in layers:
            mm = x.get("mm")
            if x.get("function") not in FUNCTIONS:
                say(u"a layer has no function.")
            elif not isinstance(mm, (int, float)) or (mm == 0) != (x["function"] == u"Membrane") or mm < 0:
                say(u"a layer has no thickness.")
            if x.get("material") and x["material"] not in (data.get("materials") or {}):
                say(u"%s is not described." % x["material"])
    return out if data.get("types") else [u"The list has no types."]


def read(path):
    """a list from disk, or None when the file is something else"""
    try:
        if os.path.getsize(path) > M.BIGGEST:
            return None
        with io.open(path, encoding="utf-8-sig") as f:
            data = json.loads(f.read())
    except (IOError, OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("format") == FORMAT else None


def newest(folders):
    """the list with the highest version in these folders, or None"""
    best = None
    for folder in folders:
        for n in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            data = read(os.path.join(folder, n)) if n.lower().endswith(".json") else None
            if data and (best is None or data.get("version", 0) > best.get("version", 0)):
                best = data
    return best


def as_type(entry):
    """an entry in the shape of poche_types, so both ways of bringing types share their words"""
    layers = [{"function": x["function"], "material": x.get("material"), "mm": float(x["mm"]), "core": bool(x.get("core")),
               "wraps": True, "variable": False} for x in entry["layers"]]
    t = {"id": u"%s %s" % (entry["group"], entry["name"]), "set": entry.get("set") or entry["group"], "group": entry["group"],
         "name": entry["name"], "type_mark": entry["name"], "fire_rating": entry.get("fire_rating") or u"", "layers": layers,
         "width": sum(x["mm"] for x in layers), "used": {}, "check": entry.get("check"),
         "params": dict((k, entry[v]) for k, v in ((u"Description", "description"), (u"Type Comments", "comments"))
                        if entry.get(v))}
    t["texts"] = sorted(t["params"])
    if entry["group"] == u"Walls":
        t.update(function=entry["function"], wraps_at_openings=u"None", wraps_at_ends=u"None")
    return t


def already(t, ours):
    """the project's own type with this name, or with this type mark. None when there is none"""
    mine = [o for o in ours if o["group"] == t["group"]]
    for get in (lambda o: o["name"], lambda o: o.get("type_mark")):
        for o in mine:
            if M.plain(get(o)) == M.plain(t["name"]):
                return o
    return None


def materials(types, data, project):
    """{material the list wants: (the project's own or None, [close ones])}"""
    out = {}
    for x in (x for t in types for x in t["layers"] if x["material"]):
        if x["material"] not in out:
            mine = M.same(x["material"], project)
            out[x["material"]] = (mine, [] if mine else M.near(x["material"], data, project))
    return out


def with_materials(t, chosen):
    """the type with this project's materials on its layers"""
    return dict(t, layers=[dict(x, material=chosen.get(x["material"])) for x in t["layers"]])
