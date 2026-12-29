# -*- coding: utf-8 -*-
"""Wall, ceiling, floor and roof types as plain data: what the survey keeps, and how it reads on screen.

No Revit in here. poche_types_revit.py reads the model into this shape:

    {"format": "poche-types", "version": 1, "model": name, "revit": "2025", "exported": "2026-12-29 09:00", "units": "mm",
     "types": [{"group": "Walls", "family": "Basic Wall", "name": .., "kind": "Basic", "function": "Interior",
                "width": 152.4, "fire_rating": .., "type_mark": .., "layers": [layer], "params": {name: text}, "texts": [names of the typed ones],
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


# ---- a rated name needs its listing ----
RATED_NAME = re.compile(r"\d[a-z]?R\d(?![A-Za-z0-9])")      # the office's way: the name ends in R and a digit
LISTING = re.compile(r"\bULC\W{0,3}(?:CAN\W{0,3})?[A-Z]{0,3}\W?\d", re.I)


def no_listing(t):
    """True when the name or mark says rated and no parameter of the type gives a ULC number. Only ever flagged: Poche
    never fills one in."""
    if not any(RATED_NAME.search(x or u"") for x in (t["name"], t.get("type_mark"))):
        return False
    texts = [t.get("fire_rating") or u""] + list(t.get("params", {}).values())
    return not any(LISTING.search(x) for x in texts)


# ---- bringing types from one project into another ----
def _wall_ends(t):
    return (t.get("function"), t.get("wraps_at_openings"), t.get("wraps_at_ends")) if t["group"] == u"Walls" else ()


def differences(a, b):
    """what is not the same between two types of one name, in words. Empty when they match."""
    def layers(t):
        return [(x["function"], x["material"], round(x["mm"], 1), x["core"], x["wraps"], x["variable"]) for x in t["layers"]]
    out = []
    if layers(a) != layers(b):
        out.append(u"layers")
    if _wall_ends(a) != _wall_ends(b):
        out.append(u"function or wrapping")
    if (a.get("fire_rating") or u"") != (b.get("fire_rating") or u""):
        out.append(u"fire rating")
    if (a.get("type_mark") or u"") != (b.get("type_mark") or u""):
        out.append(u"type mark")
    return out


def _same_place(t):
    return (t["group"], (t.get("family") or u"").lower(), t["name"].lower())


def compare(theirs, ours):
    """[(type, "new" | "same" | "different", [what differs])] for every type of the other project"""
    here = dict((_same_place(t), t) for t in ours)
    rows = []
    for t in theirs:
        mine = here.get(_same_place(t))
        diff = differences(t, mine) if mine is not None else []
        rows.append((t, u"new" if mine is None else u"different" if diff else u"same", diff))
    return rows


def materials_of(types):
    return sorted(set(x["material"] for t in types for x in t["layers"] if x["material"]), key=natural)


def checked(asked, now):
    """after the copy: [(name, [what is wrong])] for each type asked for. now = this project's types, read again"""
    here = dict((_same_place(t), t) for t in now)
    rows = []
    for t in asked:
        mine = here.get(_same_place(t))
        if mine is None:
            rows.append((t["name"], [u"not found here under this name"]))
            continue
        wrong = [u"%s not the same" % x for x in differences(t, mine)]
        lost = sorted(n for n in t["params"] if n not in mine["params"])
        if lost:
            wrong.append(u"this project has no value for: %s" % u", ".join(lost))
        # only typed text is compared word for word: a number is shown in each project's own units
        other = [n for n in sorted(t.get("texts", [])) if n in mine["params"] and mine["params"][n] != t["params"][n]]
        wrong += [u"%s says \u201c%s\u201d, not \u201c%s\u201d" % (n, mine["params"][n], t["params"][n]) for n in other]
        if t.get("stayed"):
            wrong.append(u"Revit kept this from %s: %s" % (t["start"], u", ".join(t["stayed"])))
        rows.append((t["name"], wrong))
    return rows
