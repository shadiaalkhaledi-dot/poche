# -*- coding: utf-8 -*-
"""Wall, ceiling, floor and roof types as plain data: what the survey keeps, and how it reads on screen.

No Revit in here. poche_types_revit.py reads the model into this shape:

    {"format": "poche-types", "version": 1, "model": name, "revit": "2025", "exported": "2026-12-29 09:00", "units": "mm",
     "types": [{"group": "Walls", "family": "Basic Wall", "name": .., "kind": "Basic", "function": "Interior",
                "width": 152.4, "fire_rating": .., "type_mark": .., "layers": [layer], "params": {name: text},
                "used": {"count": 3, "length_m": .., "area_m2": .., "phases": {phase: n}, "demolished": n, "in_options": n,
                         "in_stacked": n}, "stack": [{"type": .., "height": ..}], "problems": [text]}],
     "materials": {name: {parameter: text}}, "in_place": {"Walls": n}, "links": [{"name": .., "loaded": .., "Walls": n}]}

A layer, from the outside in (walls) or the top down (the others):
    {"function": "Finish1", "material": name or None (by category), "mm": 15.9, "core": bool, "wraps": bool,
     "variable": bool, "structural": bool}
"""
import re

FORMAT, VERSION = u"poche-types", 1
GROUPS = [u"Walls", u"Ceilings", u"Floors", u"Roofs"]


def natural(text):
    """a sort key: W2 comes before W10"""
    return [(0, int(x), u"") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", (text or u"").lower()) if x]


def count(t):
    return (t.get("used") or {}).get("count", 0)


def ordered(types, group):
    """one group's types: the used ones first, then by name"""
    return sorted([t for t in types if t["group"] == group], key=lambda t: (count(t) == 0, natural(t["name"])))


def number(v):
    """152.0 -> 152, 15.9 -> 15.9"""
    s = u"%.1f" % v
    return s[:-2] if s.endswith(u".0") else s


def layer_words(layer):
    w = layer.get("mm") or 0
    return u"%s %s" % (number(w) if w else u"membrane", layer.get("material") or u"(by category)")


def function_words(layer):
    """Finish2 -> Finish 2, with "core" beside it when the layer is in the core"""
    words = re.sub(r"(\d)$", r" \1", layer.get("function") or u"")
    return words + (u", core" if layer.get("core") else u"")


def inside(t):
    """what opens under a type: [(left word, text)], its layers from the outside in (or the top down), then the rest"""
    rows = [(function_words(x), layer_words(x)) for x in t.get("layers", [])]
    rows += [(u"Stacked", u"%s, %s mm high" % (x["type"], number(x["height"]))) for x in t.get("stack", [])]
    if t.get("function"):
        rows.append((u"Wall function", t["function"]))
    return rows + [(k, t["params"][k]) for k in sorted(t.get("params", {}), key=natural)]


def meta(t):
    """the grey line under a type: width, layers, rating"""
    parts = []
    if t.get("width"):
        parts.append(u"%s mm" % number(t["width"]))
    if t.get("layers"):
        parts.append(u"%d layer%s" % (len(t["layers"]), u"" if len(t["layers"]) == 1 else u"s"))
    elif t.get("kind") in (u"Stacked", u"Curtain"):
        parts.append(t["kind"].lower())
    if t.get("type_mark"):
        parts.append(u"mark %s" % t["type_mark"])
    if t.get("fire_rating"):
        parts.append(u"rating %s" % t["fire_rating"])
    return u" \u00b7 ".join(parts)


def used_words(t):
    n = count(t)
    return u"%d placed" % n if n else u"not used"


def totals(data):
    """[(group, how many types, how many are used)], only groups that have types"""
    rows = []
    for g in GROUPS:
        mine = [t for t in data["types"] if t["group"] == g]
        if mine:
            rows.append((g, len(mine), len([t for t in mine if count(t)])))
    return rows


def problems(data):
    return [u"%s: %s" % (t["name"], p) for t in data["types"] for p in t.get("problems", [])]


def file_name(model, stamp):
    """a safe file name. stamp: 2026-12-29 0905"""
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', u"_", model or u"model").strip(u" .")[:90] or u"model"
    return u"Types %s %s.json" % (safe, stamp)
