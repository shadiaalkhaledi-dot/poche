# -*- coding: utf-8 -*-
"""Reads a family recipe (format dlg-recipe/1) and works out what follows from it: whether it may be
built, where each plane sits, which plane holds each face, and which sizes to test.

Nothing here touches Revit, so the button, the simulator and the tests share it. The format itself is
written down in the project's "Recipe format.md". Lengths are in mm.
"""
import hashlib
import io
import json
import re

FORMAT = u"dlg-recipe/1"
COVERED = ("format", "id", "standards", "version", "main", "sizes", "families")
AXES = u"XYZ"
SIDES = {u"X": (u"Left", u"Right"), u"Y": (u"Front", u"Back"), u"Z": (u"Bottom", u"Top")}
OPEN = (u"corners", u"none", u"fill_edge")

try:
    TEXT, WHOLE = unicode, (int, long)               # noqa: F821  IronPython 2.7
except NameError:
    TEXT, WHOLE = str, (int,)


class RecipeError(Exception):
    """The recipe can't be built as it is written."""


def load(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ fingerprint and approval
def one_line(v):
    """the text the fingerprint is made from. Same steps as the project's fingerprint.py."""
    if v is None:
        return u"null"
    if v is True or v is False:
        return u"true" if v else u"false"
    if isinstance(v, WHOLE + (float,)):
        n = int(round(v * 10000.0))
        if abs(v * 10000.0 - n) > 1e-6:
            raise RecipeError(u"The number %s has more than 4 decimal places." % v)
        return u"%d" % n
    if isinstance(v, (TEXT, str)):
        if any(ord(c) < 32 or ord(c) == 127 for c in v):
            raise RecipeError(u"There is a line break or a tab inside the text '%s'." % v)
        return u'"' + v.replace(u"\\", u"\\\\").replace(u'"', u'\\"') + u'"'
    if isinstance(v, (list, tuple)):
        return u"[" + u",".join(one_line(x) for x in v) + u"]"
    return u"{" + u",".join(one_line(k) + u":" + one_line(v[k]) for k in sorted(v) if k != "note") + u"}"


def fingerprint(recipe):
    line = one_line(dict((k, recipe[k]) for k in COVERED if k in recipe))
    return u"sha256:" + hashlib.sha256(line.encode("utf-8")).hexdigest()


def why_not(recipe, standards):
    """every reason this recipe may not be built, in plain words. Empty means it may."""
    if recipe.get("format") != FORMAT:
        return [u"This file is not a recipe in the format %s." % FORMAT]
    out = []
    if recipe.get("example"):
        out.append(u"It is marked as an example, so it can never be built.")
    if recipe["standards"] != standards["version"]:
        out.append(u"It was written against standards version %s. The button holds version %s." % (
            recipe["standards"], standards["version"]))
    now = fingerprint(recipe)
    for key, who in (("tables_approved", u"The yes to the tables"), ("check_stamp", u"The page's check stamp")):
        entry = recipe["approval"].get(key)
        if not entry:
            out.append(who + u" is missing.")
        elif entry.get("fingerprint") != now:
            out.append(who + u" was for an earlier version. The recipe has changed since.")
    return out


# ------------------------------------------------------------------ finding things in it
def family_of(recipe, name):
    hit = [f for f in recipe["families"] if f["name"] == name]
    if not hit:
        raise RecipeError(u"The recipe has no family called '%s'." % name)
    return hit[0]


def not_built_yet(family):
    """parts of the format that the engine can't build. Named before anything is made."""
    out = []
    if family["kind"] != "3d":
        out.append(u"2D families")
    if family.get("arrays"):
        out.append(u"arrays")
    if [m for m in family.get("moves", []) if m["kind"] == "turn" and m["method"] != "viewer_only"]:
        out.append(u"turning parts")
    if [p for p in family["parameters"] if p.get("shared")]:
        out.append(u"shared parameters")
    if [h for n in family.get("nested", []) for h in n["holds"] if h["how"] != "lock"]:
        out.append(u"nested parts held by a work plane or an offset")
    return out


def origin_planes(family, standards):
    """{axis: name} of the template's own planes."""
    return standards["templates"][family["template"]]["origin_planes"]


# ------------------------------------------------------------------ parameters
def values(recipe, family, type_name=None):
    """{name: value} of every typed parameter, for one type. Yes/no as 1 or 0."""
    out = {}
    for p in family["parameters"]:
        if p.get("size") is not None:
            out[p["name"]] = recipe["sizes"][p["size"]]["value"]
        elif p.get("value") is not None:
            out[p["name"]] = plain(p["value"])
    for t in family["types"]:
        if t["name"] == type_name:
            out.update((k, plain(v)) for k, v in t["set"].items())
    return out


def plain(v):
    return int(v) if v is True or v is False else v


def reads(formula, names):
    """the parameters a formula mentions."""
    longest = sorted(names, key=len, reverse=True)
    if not longest:
        return []
    found = re.findall(r"(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])" % u"|".join(re.escape(n) for n in longest),
                       re.sub(r'"[^"]*"', u"", formula))
    return sorted(set(found))


def formulas(family):
    """formula parameters in an order where each one only reads what came before it."""
    left = [p for p in family["parameters"] if p.get("formula") is not None]
    names = [p["name"] for p in family["parameters"]]
    out = []
    while left:
        waiting = set(p["name"] for p in left)
        ready = [p for p in left if not waiting & set(reads(p["formula"], names))]
        if not ready:
            raise RecipeError(u"These formulas read each other in a circle: %s." % u", ".join(sorted(waiting)))
        out += ready
        left = [p for p in left if p not in ready]
    return out


# ------------------------------------------------------------------ planes
def planes(family, standards, params):
    """{plane: (axis, position)} from the three placing rules. params = {name: value} with formulas worked out."""
    at = dict((name, (axis, 0.0)) for axis, name in origin_planes(family, standards).items())
    for p in family["planes"]:
        if "pair" in p:
            centre, half = at[p["centred_on"]][1], params[p["size"]] / 2.0
            at[p["pair"][0]] = (p["axis"], centre - half)
            at[p["pair"][1]] = (p["axis"], centre + half)
        elif "midway_between" in p:
            a, b = p["midway_between"]
            at[p["name"]] = (p["axis"], (at[a][1] + at[b][1]) / 2.0)
        else:
            at[p["name"]] = (p["axis"], at[p["from"]][1] + p["direction"] * float(params[p["distance"]]))
    return at


def references(family):
    """[(plane, Is Reference word)] of every plane the recipe makes."""
    out = []
    for p in family["planes"]:
        names, words = p.get("pair") or [p["name"]], p.get("is_reference") or u"weak"
        out += list(zip(names, words if isinstance(words, list) else [words] * len(names)))
    return out


def reference_plane(family, standards, word):
    """the plane of a nested family that carries an Is Reference word."""
    home = {u"centre_lr": u"X", u"centre_fb": u"Y"}
    hit = [n for n, w in references(family) if w == word]
    if hit:
        return hit[0]
    if word in home:
        return origin_planes(family, standards)[home[word]]
    raise RecipeError(u"'%s' has no plane marked %s." % (family["name"], word))


# ------------------------------------------------------------------ solids
def outline(solid):
    """a box or an extrusion as one shape:
    {"along", "between", "flat": the two other axes, "corners": [{"at": [plane, plane], "offset": [mm, mm], "loose"}],
     "sides": [(lock id, plane or None)]}"""
    name = solid["name"]
    if solid["kind"] == "box":
        x, y = solid["x"], solid["y"]
        corners = [(x[0], y[0]), (x[1], y[0]), (x[1], y[1]), (x[0], y[1])]
        return {"along": u"Z", "between": solid["z"], "flat": [u"X", u"Y"],
                "corners": [{"at": list(c), "offset": [0, 0], "loose": False} for c in corners],
                "sides": [(u"%s/Front" % name, y[0]), (u"%s/Right" % name, x[1]),
                          (u"%s/Back" % name, y[1]), (u"%s/Left" % name, x[0])]}
    if solid["kind"] != "extrusion":
        raise RecipeError(u"'%s' is a %s. The engine builds boxes and extrusions." % (name, solid["kind"]))
    flat = [a for a in AXES if a != solid["along"]]
    corners = [{"at": [c[a.lower()] for a in flat], "offset": c.get("offset") or [0, 0], "loose": bool(c.get("unlocked"))}
               for c in solid["profile"]]
    sides = []
    for i, c in enumerate(corners):
        d = corners[(i + 1) % len(corners)]
        shared = [c["at"][k] for k in (0, 1) if c["at"][k] == d["at"][k] and not (c["loose"] or d["loose"])]
        sides.append((u"%s/side %d" % (name, i + 1), shared[0] if shared else None))
    return {"along": solid["along"], "between": solid["between"], "flat": flat, "corners": corners, "sides": sides}


def corner_points(shape, at):
    """the corners in mm, on the two flat axes."""
    return [[at[c["at"][k]][1] + c["offset"][k] for k in (0, 1)] for c in shape["corners"]]


# ------------------------------------------------------------------ the lock table
def locks(family):
    """one line per held face or nested part: {"id", "plane", "held_by", "axis"}. Recipe format, section 8."""
    out = []

    def add(key, plane, how, axis=None):
        out.append({"id": key, "plane": plane or u"-", "held_by": how, "axis": axis})
    for s in family.get("solids", []):
        shape = outline(s)
        if s["kind"] == "box":
            held = dict((key.split(u"/")[-1], plane) for key, plane in shape["sides"])
            held.update(zip(SIDES[u"Z"], shape["between"]))
            for axis in AXES:
                for side in SIDES[axis]:
                    add(u"%s/%s" % (s["name"], side), held[side], u"align", axis)
            continue
        for side, plane in zip(SIDES[shape["along"]], shape["between"]):
            add(u"%s/%s" % (s["name"], side), plane, u"align", shape["along"])
        for key, plane in shape["sides"]:
            add(key, plane, u"align" if plane else u"corners", plane and shape["flat"][side_axis(shape, key)])
        for i, c in enumerate(shape["corners"]):
            if c["loose"]:
                add(u"%s/corner %d" % (s["name"], i + 1), None, u"none")
    for n in family.get("nested", []):
        for h in n["holds"]:
            how = {"lock": u"nested_ref", "work_plane": u"work_plane", "offset": u"offset"}[h["how"]]
            add(u"%s/%s" % (n["name"], h["axis"]), h.get("plane"), how, h["axis"])
    return out


def side_axis(shape, key):
    """0 or 1: which flat axis a straight side sits across."""
    i = [k for k, _ in shape["sides"]].index(key)
    a, b = shape["corners"][i], shape["corners"][(i + 1) % len(shape["corners"])]
    return 0 if a["at"][0] == b["at"][0] else 1


# ------------------------------------------------------------------ test cases
def cases(recipe, family):
    """the standard cases, then the recipe's own, for every type. Recipe format, section 11.
    [{"name", "type", "set", "expect", "skipped"}]"""
    out, typed = [], []
    for p in family["parameters"]:
        size = recipe["sizes"].get(p.get("size"))
        if size and size.get("min") is not None and size.get("max") is not None:
            typed.append((p["name"], size["min"], size["max"]))
    skip = dict((s["case"], s["reason"]) for s in family.get("skip", []))
    for t in family["types"]:
        rows = [(u"normal", {}, {})]
        for name, low, high in typed:
            rows += [(name + u" min", {name: low}, {}), (name + u" max", {name: high}, {})]
        rows.append((u"all min", dict((n, low) for n, low, _ in typed), {}))
        rows.append((u"all max", dict((n, high) for n, _, high in typed), {}))
        for p in family["parameters"]:
            if p["kind"] == "yesno" and p.get("value") is not None:
                on = plain(values(recipe, family, t["name"])[p["name"]])
                rows.append((p["name"] + (u" off" if on else u" on"), {p["name"]: 0 if on else 1}, {}))
        rows += [(own["name"], own["set"], own.get("expect") or {}) for own in family.get("tests", [])]
        for name, change, expect in rows:
            out.append({"name": u"%s / %s" % (t["name"], name), "type": t["name"], "expect": expect,
                        "set": dict((k, plain(v)) for k, v in change.items()), "skipped": skip.get(name)})
    return out
