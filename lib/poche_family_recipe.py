# -*- coding: utf-8 -*-
"""Reads a family recipe (format dlg-recipe/1) and works out what follows from it: whether it may be
built, where each plane sits, which plane holds each face, and which sizes to test.

Nothing here touches Revit, so the button, the simulator and the tests share it. The format itself is
written down in the project's "Recipe format.md". Lengths are in mm.
"""
import hashlib
import io
import json
import math
import re

FORMAT = u"dlg-recipe/1"
COVERED = ("format", "id", "standards", "version", "main", "sizes", "families")
AXES = u"XYZ"
SIDES = {u"X": (u"Left", u"Right"), u"Y": (u"Front", u"Back"), u"Z": (u"Bottom", u"Top")}
GUID = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$", re.I)
OPENING = ((u"left", u"X"), (u"right", u"X"), (u"bottom", u"Z"), (u"top", u"Z"))      # the sides of a hole in the wall
OPEN = (u"corners", u"none", u"arc")                 # held by nothing we know: judged by their corners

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


def part_print(recipe, family):
    """a fingerprint of one family alone: how it is drawn, the sizes it names and the version of the standards. The same in two
    recipes means the same family. Words about where a size comes from don't count."""
    named, look = set(), [family]
    while look:
        v = look.pop()
        if isinstance(v, dict):
            look += list(v) + list(v.values())
        elif isinstance(v, (list, tuple)):
            look += v
        elif isinstance(v, (TEXT, str)):
            named.add(v)
    sizes = dict((n, dict((k, x) for k, x in s.items() if k not in ("source", "assumed"))) for n, s in recipe["sizes"].items() if n in named)
    line = one_line({"family": dict((k, v) for k, v in family.items() if k != "description"), "sizes": sizes, "standards": recipe["standards"]})
    return u"sha256:" + hashlib.sha256(line.encode("utf-8")).hexdigest()


def whole_print(recipe, family):
    """a fingerprint of a family with every family inside it, all the way down. The same as part_print() when nothing is inside."""
    inside = sorted(set(whole_print(recipe, family_of(recipe, n)) for n in needs(family)))
    if not inside:
        return part_print(recipe, family)
    return u"sha256:" + hashlib.sha256(u"\n".join([part_print(recipe, family)] + inside).encode("utf-8")).hexdigest()


def version_line(recipe, family):
    """what a family says about itself, in the parameter Poche Version."""
    return u"%s v%s %s" % (recipe["id"], recipe["version"], whole_print(recipe, family).split(u":")[1][:8])


def why_not(recipe, standards):
    """every reason this recipe may not be built, in plain words. Empty means it may."""
    if recipe.get("format") != FORMAT:
        return [u"This file is not a recipe in the format %s." % FORMAT]
    out = []
    if recipe.get("example"):
        out.append(u"It is marked as an example, so it can never be built.")
    if recipe["standards"] > standards["version"]:
        out.append(u"It was written against standards version %s. The button holds version %s." % (
            recipe["standards"], standards["version"]))
    elif recipe["standards"] < standards["version"] and uses_changed(recipe, standards):
        out.append(u"It was written against standards version %s. What it uses has changed in version %s, so it has to be checked again." % (
            recipe["standards"], standards["version"]))
    most = ((standards.get("model_limits") or {}).get("plane_limit") or {}).get("max")
    for f in recipe["families"] if most and recipe["standards"] >= 2 else []:          # a rule since version 2
        if own_planes(f) > most:
            out.append(u"%s has %d reference planes of its own. The limit is %d: split it into smaller families." % (f["name"], own_planes(f), most))
    now = fingerprint(recipe)
    for key, who in (("tables_approved", u"The yes to the tables"), ("check_stamp", u"The page's check stamp")):
        entry = recipe["approval"].get(key)
        if not entry:
            out.append(who + u" is missing.")
        elif entry.get("fingerprint") != now:
            out.append(who + u" was for an earlier version. The recipe has changed since.")
    return out


def own_planes(family):
    """how many planes the recipe adds to the template's, as a person sees them in the family."""
    return sum(len(p.get("pair") or [1]) for p in family["planes"])


def uses_changed(recipe, standards):
    """does a recipe for an older version of the standards use a part that would now build something else? The standards list
    those parts. No list, or a name nobody knows, counts as yes."""
    parts = ((standards.get("next_version") or {}).get("changed_parts") or {}).get("list")
    if not isinstance(parts, list):
        return True
    for part in parts:
        m = re.match(u"^(templates|object_styles)/([^/]+)(?:/(subcategories|fill_types)/(.+))?$", part)
        kind, of, what, name = m.groups() if m else (None, None, None, None)
        if kind == u"templates" and not what and of in standards["templates"]:
            if [f for f in recipe["families"] if f["template"] == of]:
                return True
        elif kind == u"object_styles" and what and name in (standards["object_styles"]["categories"].get(of) or {}).get(what, {}):
            if [f for f in recipe["families"] if f["category"] == of and name in words_in([f.get(k) for k in ("solids", "fills", "lines")])]:
                return True
        else:                                        # "parameters" touches every recipe
            return True
    return False


def words_in(v):
    """every text somewhere inside a list or a dictionary."""
    if isinstance(v, (TEXT, str)):
        return [v]
    inside = v.values() if isinstance(v, dict) else v if isinstance(v, (list, tuple)) else []
    return [w for x in inside for w in words_in(x)]


# ------------------------------------------------------------------ finding things in it
def family_of(recipe, name):
    hit = [f for f in recipe["families"] if f["name"] == name]
    if not hit:
        raise RecipeError(u"The recipe has no family called '%s'." % name)
    return hit[0]


def swaps(family):
    """[parameter] of the family type parameters: each one picks which family sits in the placements that name it."""
    return [p for p in family["parameters"] if p["kind"] == u"family_type"]


def swapped(family, name):
    """the placements that a family type parameter swaps."""
    return [n for n in family.get("nested", []) if n.get("swap") == name]


def needs(family):
    """names of the families that must be loaded before this one is built, with every one that a swap can put in place."""
    return sorted(set([n["family"] for n in family.get("nested", [])] + [c["family"] for p in swaps(family) for c in p["choices"]]))


def not_built_yet(family):
    """parts of the format that the engine can't build. Named before anything is made."""
    out = []
    if family.get("fixed") or numbers_in([family.get(k) for k in ("solids", "fills", "lines")]):
        out.append(u"a family drawn with numbers in place of planes")
    if family.get("fills") and family["kind"] == "3d":
        out.append(u"fills in a 3D family")
    if [f for f in family.get("fills", []) for loop in [f["outline"]] + (f.get("holes") or []) if isinstance(loop, dict)]:
        out.append(u"a circle as a fill's outline or hole")
    if [l for l in family.get("lines", []) if (family["kind"] == "3d") != bool(l.get("on"))]:
        out.append(u"a line that doesn't say which plane it lies on" if family["kind"] == "3d" else u"a line on a plane of its own in a 2D family")
    if family.get("arrays"):
        out.append(u"arrays")
    if [m for m in family.get("moves", []) if m["kind"] == "turn" and m["method"] != "viewer_only"]:
        out.append(u"turning parts")
    if [p for p in family["parameters"] if p.get("shared") and not GUID.match(p.get("guid") or u"")]:
        out.append(u"shared parameters without the office's id")
    if [h for n in family.get("nested", []) for h in n["holds"] if h["how"] != "lock"]:
        out.append(u"nested parts held by a work plane or an offset")
    flat = [n for n in family.get("nested", []) if n.get("on")]
    if flat and family["kind"] != "3d":
        out.append(u"a nested part on a plane of its own in a 2D family")
    if [n for n in flat if n["on"] in [name for name, _ in references(family)]]:
        out.append(u"a 2D part on a plane that the recipe makes")        # nothing but its view holds it there
    if [n for n in flat if n.get("links") or n.get("swap")]:
        out.append(u"links or a swap on a 2D part in a 3D family")
    if [n for n in flat if len(set(h["axis"] for h in n["holds"])) != 2 or len(n["holds"]) != 2]:
        out.append(u"a 2D part in a 3D family that isn't held to two planes")
    if swaps(family) and family["kind"] != "3d":
        out.append(u"a swapped part in a 2D family")
    in_wall = family.get("opening") or [p for p in family.get("planes", []) if p.get("template_face")]
    if in_wall and [k for k in ("solids", "fills", "lines") if family.get(k)] + [n for n in family.get("nested", []) if n.get("on")]:
        out.append(u"solids, lines or 2D parts in a family that sits in the wall. Put them in a part of their own")
    if in_wall and swaps(family) or swaps(family) and given(family):
        out.append(u"a swapped part in a family that sits in a wall")
    return out


def numbers_in(v, spot=False):
    """every number that stands where the name of a plane or of a size belongs. A person can't edit a part drawn that way."""
    if isinstance(v, dict):
        return [n for k, w in v.items() for n in numbers_in(w, k in ("x", "y", "z", "between", "radius"))]
    if isinstance(v, (list, tuple)):
        return [n for w in v for n in numbers_in(w, spot)]
    return [v] if spot and isinstance(v, (int, float)) else []


def axes(family):
    """a 2D family has no heights."""
    return u"XYZ" if family["kind"] == "3d" else u"XY"


def origin_planes(family, standards):
    """{axis: name} of the template's own planes."""
    return standards["templates"][family["template"]]["origin_planes"]


def fixed_planes(family, standards):
    """{name: (axis, mm)} of the planes a wall template holds to its wall. A recipe may start from them."""
    fixed = standards["templates"][family["template"]].get("planes_fixed") or {}
    return dict((name, (p["axis"], float(p["at"]))) for name, p in fixed.items())


def wall_faces(family, standards):
    """{plane: (which face, mm along Y)} of the planes that the recipe holds to a face of the template's wall."""
    faces = (standards["templates"][family["template"]].get("host_wall") or {}).get("faces") or {}
    return dict((p["name"], (p["template_face"], float(faces[p["template_face"]]))) for p in family["planes"] if p.get("template_face"))


def given(family):
    """{plane: Is Reference word} of the template's own planes that the recipe takes over, such as the sides of an opening."""
    out = {}
    for p in family["planes"]:
        if p.get("template_plane"):
            words = p["template_plane"]
            out.update(zip(p.get("pair") or [p["name"]], words if isinstance(words, list) else [words]))
    return out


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


def to_lock(family):
    """[(group, [names])] of the sizes a person ticks under Lock in Revit's Family Types: the typed ones measured from a
    plane that another size moves. Dragging that other plane then can't change them. A size from a pinned plane stays free,
    and Revit greys out the ones with a formula. A script can't set that tick (FamilyManager.SetParameterLocked refuses
    these categories)."""
    params, where = dict((p["name"], p) for p in family["parameters"]), {}       # where = plane: (planes it hangs on, its size)
    dims = []
    for p in family["planes"]:
        size = p.get("size") or p.get("distance")
        start = p["midway_between"] if "midway_between" in p else [p.get("from") or p.get("centred_on")]
        for name in p["pair"] if "pair" in p else [p.get("name") or p.get("template_plane")]:
            where[name] = start, size
        if size:
            dims.append((size, start))
    labels = set(size for size, _ in dims)
    typed = lambda n: n in params and params[n]["kind"] in ("length", "angle") and params[n].get("formula") is None and not params[n].get("locked")

    def behind(size, seen=()):
        """the typed sizes on a dimension that a size comes from, itself or through its formula."""
        if size in seen or size not in params:
            return set()
        if typed(size):
            return set([size]) & labels
        return set(n for word in reads(params[size].get("formula") or u"", list(params)) for n in behind(word, seen + (size,)))

    def movers(plane, seen=()):
        if plane not in where or plane in seen:
            return set()
        start, size = where[plane]
        return behind(size).union(*[movers(n, seen + (plane,)) for n in start])

    held = set(size for size, start in dims if typed(size) and any(movers(n) - set([size]) for n in start))
    out = []
    for p in family["parameters"]:
        if p["name"] in held:
            if p["group"] not in [g for g, _ in out]:
                out.append((p["group"], []))
            [names for g, names in out if g == p["group"]][0].append(p["name"])
    return out


def plain(v):
    return int(v) if v is True or v is False else v


def reads(formula, names):
    """the parameters a formula mentions."""
    longest = sorted(names, key=len, reverse=True)
    if not longest:
        return []
    found = re.findall(r"(?<![A-Za-z0-9_])(?:%s)(?![A-Za-z0-9_])" % u"|".join(re.escape(n) for n in longest),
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
def planes(family, standards, params, thicker=0.0):
    """{plane: (axis, position)} from the placing rules. params = {name: value} with formulas worked out. thicker = how much each
    face of the host wall lies further out than in the template."""
    faces = wall_faces(family, standards)
    at = dict((name, (axis, 0.0)) for axis, name in origin_planes(family, standards).items())
    at.update(fixed_planes(family, standards))
    for p in family["planes"]:
        if "pair" in p:
            centre, half = at[p["centred_on"]][1], params[p["size"]] / 2.0
            at[p["pair"][0]] = (p["axis"], centre - half)
            at[p["pair"][1]] = (p["axis"], centre + half)
        elif "midway_between" in p:
            a, b = p["midway_between"]
            at[p["name"]] = (p["axis"], (at[a][1] + at[b][1]) / 2.0)
        elif p.get("template_face"):
            mm = faces[p["name"]][1]
            at[p["name"]] = (p["axis"], mm + (thicker if mm > 0 else -thicker))
        else:
            at[p["name"]] = (p["axis"], at[p["from"]][1] + p["direction"] * float(params[p["distance"]]))
    return at


def references(family):
    """[(plane, Is Reference word)] of every plane the recipe makes or takes over."""
    out = []
    for p in family["planes"]:
        names, words = p.get("pair") or [p["name"]], p.get("template_plane") or p.get("is_reference") or u"weak"
        out += list(zip(names, words if isinstance(words, list) else [words] * len(names)))
    return out


def plane_types(family, standards):
    """[(plane, type)] of every reference plane, the first that fits: "pinned" the template's own, "part" a nested part is held
    there, "cut" the recipe says that only the drawing ends there, "curve" an arc turns about it and nothing runs along it,
    "size" all others. An arc or a straight side may end on a curve's plane."""
    cut = set(n for p in family["planes"] if p.get("type") == u"cut" for n in p.get("pair") or [p.get("name")])
    part = set(v for n in family.get("nested", []) for v in [h.get("plane") for h in n["holds"]] + [n.get("on")])
    rounded, used = set(), set()
    shapes = [outline(s) for s in family.get("solids", [])] + [region(f) for f in family.get("fills", [])]
    for shape in shapes:
        used.update(shape.get("between") or [])
        for loop in shape["loops"]:
            used.update(side["plane"] for side in loop["sides"] if side["held_by"] not in (u"arc", u"corners"))
            for c in loop["corners"]:
                rounded.update(about(c["arc"]) or ())
    for l in family.get("lines", []):
        (rounded if l.get("arc") else used).update(h[1] for h in line_holds(l) if h[2] in (u"centre", u"line"))
        used.add(l.get("on"))
    out = [(n, u"pinned") for _, n in sorted(origin_planes(family, standards).items())]
    for name, _ in references(family):
        out.append((name, u"part" if name in part else u"cut" if name in cut else u"curve" if name in rounded - used else u"size"))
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
def outline(solid, sizes=None):
    """a box or an extrusion as one shape:
    {"along", "between", "flat": the two other axes,
     "loops": [{"hole": 0 for the outside or the number of the hole,
                "corners": [{"at": [plane, plane], "offset": [mm, mm], "loose", "arc": None or (radius in mm, centre). An arc
                             round a point has no radius of its own: (None, (plane, plane))}],
                "sides": [{"id": lock id, "plane": plane or None, "held_by", "k": the flat axis it sits across}],
                "circle": None or the radius in mm}]}. A circle has no corners, and its two "sides" are its centre.
    sizes = the recipe's sizes. Without them an arc has no radius."""
    name = solid["name"]
    if solid["kind"] == "box":
        x, y = solid["x"], solid["y"]
        corners = [(x[0], y[0]), (x[1], y[0]), (x[1], y[1]), (x[0], y[1])]
        sides = [(u"Front", y[0], 1), (u"Right", x[1], 0), (u"Back", y[1], 1), (u"Left", x[0], 0)]
        return {"along": u"Z", "between": solid["z"], "flat": [u"X", u"Y"], "loops": [{
            "hole": 0, "circle": None, "corners": [{"at": list(c), "offset": [0, 0], "loose": False, "arc": None} for c in corners],
            "sides": [{"id": u"%s/%s" % (name, side), "plane": plane, "held_by": u"align", "k": k} for side, plane, k in sides]}]}
    if solid["kind"] != "extrusion":
        raise RecipeError(u"'%s' is a %s. The engine builds boxes and extrusions." % (name, solid["kind"]))
    flat = [a for a in AXES if a != solid["along"]]
    loops = []
    for hole, profile in enumerate([solid["profile"]] + (solid.get("holes") or [])):
        if isinstance(profile, dict):
            loops.append({"hole": hole, "corners": [], "circle": sizes[profile["radius"]]["value"] if sizes else 0.0, "sides": [
                {"id": u"%s/%scentre %s" % (name, u"hole %d " % hole if hole else u"", a), "plane": profile["centre"][a.lower()],
                 "held_by": u"centre", "k": k} for k, a in enumerate(flat)]})
            continue
        corners = []
        for c in profile:
            arc, about = c.get("arc"), (c.get("arc") or {}).get("about")
            if about:
                arc = None, tuple(about[a.lower()] for a in flat)
            elif arc:
                arc = sizes[arc["radius"]]["value"] if sizes else None, arc["centre"]
            corners.append({"at": [c[a.lower()] for a in flat], "offset": c.get("offset") or [0, 0],
                            "loose": bool(c.get("unlocked")),
                            "arc": arc})
        sides = []
        for i, c in enumerate(corners):
            d = corners[(i + 1) % len(corners)]
            shared = [k for k in (0, 1) if c["at"][k] == d["at"][k] and not (c["loose"] or d["loose"] or c["arc"])]
            sides.append({"id": u"%s/%sside %d" % (name, u"hole %d " % hole if hole else u"", i + 1),
                          "plane": c["at"][shared[0]] if shared else None, "k": shared[0] if shared else None,
                          "held_by": u"arc" if c["arc"] else u"align" if shared else u"corners"})
        loops.append({"hole": hole, "corners": corners, "sides": sides, "circle": None})
    return {"along": solid["along"], "between": solid["between"], "flat": flat, "loops": loops}


def region(fill, sizes=None):
    """a 2D fill as the same kind of shape. A straight side on one plane is held by it."""
    shape = outline({"name": fill["name"], "kind": u"extrusion", "along": u"Z", "between": [], "profile": fill["outline"],
                     "holes": fill.get("holes")}, sizes)
    for loop in shape["loops"]:
        for side in loop["sides"]:
            if side["held_by"] == u"align":
                side["held_by"] = u"fill_edge"
    return shape


def side_lines(fill):
    """[(hole, corner, line name or None)] of a fill's sides, each from that corner to the next. None = no line is drawn."""
    named = lambda c: c.get("line") or fill.get("subcategory")
    return [(hole, i, None if named(c) == u"none" else named(c))
            for hole, loop in enumerate([fill["outline"]] + (fill.get("holes") or [])) for i, c in enumerate(loop)]


def loose_ends(loop):
    """[(corner, flat axis)] of a loop that no straight side holds: the ends of its arcs and of its slanted sides."""
    n, sides = len(loop["corners"]), loop["sides"]
    return [(i, k) for i in range(n) for k in (0, 1) if k not in (sides[i]["k"], sides[i - 1]["k"])]


def slant_ends(loop):
    """the same for a solid, but only at the ends of a slanted side whose corners lie on plane crossings. A bent plate built well in
    Revit with the ends of its arcs left alone, so those stay as they are."""
    sides = loop["sides"]
    plain = lambda c: not (c["loose"] or c["arc"] or any(c["offset"]))
    return [(i, k) for i, k in loose_ends(loop) if plain(loop["corners"][i]) and
            u"corners" in (sides[i]["held_by"], sides[i - 1]["held_by"]) and u"arc" not in (sides[i]["held_by"], sides[i - 1]["held_by"])]


def corner_points(loop, at):
    """the corners of one loop in mm, on the two flat axes."""
    return [[at[c["at"][k]][1] + c["offset"][k] for k in (0, 1)] for c in loop["corners"]]


def centre(loop, at):
    """the centre of a round loop in mm, on the two flat axes."""
    return [at[side["plane"]][1] for side in loop["sides"]]


def about(arc):
    """the two planes that cross at the centre of an arc round a point, or None for an arc with a fixed radius."""
    return arc[1] if arc and isinstance(arc[1], tuple) else None


def round_point(c, a, b, name):
    """(the point half way along the arc from a to b round the point c, the short way, and its radius)."""
    far = [math.sqrt((p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2) for p in (a, b)]
    way = [a[i] + b[i] - 2.0 * c[i] for i in (0, 1)]
    long = math.sqrt(way[0] ** 2 + way[1] ** 2)
    if abs(far[0] - far[1]) > 0.01 or long < 0.01:
        raise RecipeError(u"The ends of the arc '%s' are %.3f and %.3f mm from its centre. They should be equally far, and "
                          u"less than half a circle apart." % (name, far[0], far[1]))
    return [c[i] + way[i] / long * far[0] for i in (0, 1)], far[0]


def side_middle(loop, i, flat, at):
    """the point half way along the arc that is one side of a loop, in mm."""
    points, arc = corner_points(loop, at), loop["corners"][i]["arc"]
    a, b = points[i], points[(i + 1) % len(points)]
    if about(arc):
        return round_point([at[p][1] for p in about(arc)], a, b, loop["sides"][i]["id"])[0]
    return arc_middle(a, b, arc, flat)


def arc_middle(a, b, arc, flat):
    """the point half way along the arc from a to b. arc = (radius, centre), such as (300, u"-Y")."""
    radius, centre = arc
    across = [b[0] - a[0], b[1] - a[1]]
    chord = math.sqrt(across[0] ** 2 + across[1] ** 2)
    k = flat.index(centre[1])
    square = [-across[1], across[0]]                 # at a right angle to the straight line, then turned to the centre
    if chord < 1e-9 or chord >= 2.0 * radius or abs(square[k]) < 1e-9:
        raise RecipeError(u"An arc of radius %s can't join two corners %.4f mm apart, with its centre to %s." % (
            radius, chord, centre))
    way = 1 if (square[k] > 0) == (centre[0] == u"+") else -1
    rise = radius - math.sqrt(radius ** 2 - chord ** 2 / 4.0)
    return [(a[i] + b[i]) / 2.0 - way * square[i] / chord * rise for i in (0, 1)]


def arc_reach(a, middle, b):
    """the furthest points of an arc along the two axes: where it passes straight left, right, below or above
    its centre. For an arc of less than half a circle."""
    ax, ay, bx, by = middle[0] - a[0], middle[1] - a[1], b[0] - a[0], b[1] - a[1]
    d = 2.0 * (ax * by - ay * bx)
    if abs(d) < 1e-9:
        return []
    m, n = ax * ax + ay * ay, bx * bx + by * by
    c = [(by * m - ay * n) / d, (ax * n - bx * m) / d]
    radius = math.sqrt(c[0] ** 2 + c[1] ** 2)
    side = lambda p: bx * p[1] - by * p[0]
    out = []
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        p = [c[0] + dx * radius, c[1] + dy * radius]
        if side(p) * side([ax, ay]) > 0:             # on the arc's side of the straight line between its ends
            out.append([a[0] + p[0], a[1] + p[1]])
    return out


def reach(shape, at):
    """[[low, high], [low, high]] of the whole outline on the two flat axes, arcs included."""
    loop = shape["loops"][0]
    if loop["circle"] is not None:
        return [[v - loop["circle"], v + loop["circle"]] for v in centre(loop, at)]
    points = corner_points(loop, at)
    every = list(points)
    for i, c in enumerate(loop["corners"]):
        if c["arc"]:
            a, b = points[i], points[(i + 1) % len(points)]
            every += arc_reach(a, side_middle(loop, i, shape["flat"], at), b)
    return [[min(p[k] for p in every), max(p[k] for p in every)] for k in (0, 1)]


# ------------------------------------------------------------------ the lock table
def locks(family):
    """one line per held face or nested part: {"id", "plane", "held_by", "axis"}. Recipe format, section 8."""
    out = []

    def add(key, plane, how, axis=None):
        out.append({"id": key, "plane": plane or u"-", "held_by": how, "axis": axis})
    for s in family.get("solids", []):
        shape = outline(s)
        if s["kind"] == "box":
            held = dict((side["id"].split(u"/")[-1], side["plane"]) for side in shape["loops"][0]["sides"])
            held.update(zip(SIDES[u"Z"], shape["between"]))
            for axis in AXES:
                for side in SIDES[axis]:
                    add(u"%s/%s" % (s["name"], side), held[side], u"align", axis)
            continue
        for side, plane in zip(SIDES[shape["along"]], shape["between"]):
            add(u"%s/%s" % (s["name"], side), plane, u"align", shape["along"])
        for loop in shape["loops"]:
            if loop["circle"] is not None:
                for side in loop["sides"]:
                    add(side["id"], side["plane"], side["held_by"], shape["flat"][side["k"]])
            for i, (c, side) in enumerate(zip(loop["corners"], loop["sides"])):
                if c["loose"]:
                    add(corner_id(s["name"], loop["hole"], i), None, u"none")
                add(side["id"], side["plane"], side["held_by"], side["plane"] and shape["flat"][side["k"]])
    for line in family.get("lines", []):
        if line.get("on"):                           # held by the sketch it is drawn in, not by a lock
            add(line["name"] + u"/on", line["on"], u"sketch_plane", [a for a in AXES if a not in line_axes(line)][0])
        for hold in line_holds(line):
            add(*hold)
        if line.get("arc"):
            add(line["name"] + u"/arc", None, u"arc")
    for f in family.get("fills", []):
        shape = region(f)
        for loop in shape["loops"]:
            for i, side in enumerate(loop["sides"]):
                add(side["id"], side["plane"], side["held_by"], side["plane"] and shape["flat"][side["k"]])
                for axis, plane in zip(shape["flat"], loop["corners"] and about(loop["corners"][i]["arc"]) or ()):
                    add(u"%s centre %s" % (side["id"], axis), plane, u"centre", axis)
    for n in family.get("nested", []):
        if n.get("on"):                              # a 2D part lies in a view of its 3D family. The view holds it there, not a lock
            add(n["name"] + u"/on", n["on"], u"sketch_plane", [a for a in AXES if a not in [h["axis"] for h in n["holds"]]][0])
        for h in n["holds"]:
            how = {"lock": u"nested_ref", "work_plane": u"work_plane", "offset": u"offset"}[h["how"]]
            add(u"%s/%s" % (n["name"], h["axis"]), h.get("plane"), how, h["axis"])
    for p in [p for p in family["planes"] if p.get("template_face")]:
        add(p["name"] + u"/face", p["name"], u"wall_face", p["axis"])
    for side, axis in OPENING if family.get("opening") else ():
        add(u"Opening/" + side, family["opening"][side], u"opening_edge", axis)
    return out


def is_open(family, key):
    """does the recipe say that the build may do without this lock? It names one, or every lock of a part, such as "Bolt/*"."""
    names = [l["id"] for l in family.get("locks") or [] if l.get("open")]
    return bool([n for n in names if n == key or n.endswith(u"*") and key.startswith(n[:-1])])


def line_axes(line):
    """the two axes a line runs in: X and Y in a 2D family. In a 3D family it lies on a plane or the level, "on", and its
    points name the other two."""
    spot = line["circle"]["centre"] if line.get("circle") else line["from"]
    return [a for a in AXES if a.lower() in spot]


def line_holds(line):
    """[(lock id, plane, how, axis)] of a drawn line. Straight along an axis: the whole line, then each end to the plane
    across it. Sloped, or an arc: each end to two planes. A circle, or an arc round a point: the centre to two planes too."""
    name, both = line["name"], line_axes(line)
    middle = line["circle"]["centre"] if line.get("circle") else (line.get("arc") or {}).get("about")
    centre = [(u"%s/centre %s" % (name, a), middle[a.lower()], u"centre", a) for a in both] if middle else []
    if line.get("circle"):
        return centre
    ends = ((u"start", line["from"]), (u"end", line["to"]))
    along = [a for a in both if line["from"][a.lower()] == line["to"][a.lower()]]
    if len(along) == 2:
        raise RecipeError(u"The line '%s' starts and ends at the same point." % name)
    if line.get("arc") or not along:
        how = u"arc_end" if line.get("arc") and line.get("on") else u"line_end"
        return [(u"%s/%s %s" % (name, end, a), at[a.lower()], how, a) for end, at in ends for a in both] + centre
    across = both[1] if along[0] == both[0] else both[0]
    return [(name + u"/line", line["from"][along[0].lower()], u"line", along[0])] + [
        (u"%s/%s" % (name, end), at[across.lower()], u"line_end", across) for end, at in ends]


def line_shape(line, at, sizes):
    """where a drawn line runs, in mm, in its own two axes: {"ends": two points, or none for a circle, "middle": the point half way along an arc,
    "centre": of a circle, "radius"}."""
    both = line_axes(line)
    spot = lambda c: [at[c[a.lower()]][1] for a in both]
    if line.get("circle"):
        return {"ends": [], "middle": None, "centre": spot(line["circle"]["centre"]), "radius": sizes[line["circle"]["radius"]]["value"]}
    ends, arc = [spot(line["from"]), spot(line["to"])], line.get("arc")
    if arc and arc.get("about"):                     # round a point that sits on two planes, the short way
        middle, radius = round_point(spot(arc["about"]), ends[0], ends[1], line["name"])
        return {"ends": ends, "middle": middle, "centre": None, "radius": radius}
    radius = sizes[arc["radius"]]["value"] if arc else None
    return {"ends": ends, "middle": arc and arc_middle(ends[0], ends[1], (radius, arc["centre"]), both),
            "centre": None, "radius": radius}


def corner_id(name, hole, i):
    return u"%s/%scorner %d" % (name, u"hole %d " % hole if hole else u"", i + 1)


# ------------------------------------------------------------------ type catalog
def catalog(recipe, family):
    """the text of the type catalog, or None when the family has none. Recipe format, section 15. A family with a swapped part
    has none: how a catalog writes a family type hasn't been tried, and without it every type would get the first family."""
    if swaps(family) or not family.get("catalog", len(family["types"]) >= 6):
        return None
    unit = {u"length": u"##LENGTH##MILLIMETERS", u"angle": u"##ANGLE##DEGREES"}
    columns = [p for p in family["parameters"] if not p["instance"] and not p.get("locked") and not p.get("from_host")
               and p["kind"] != u"material" and (p.get("size") is not None or p.get("value") is not None)]
    if not columns:
        raise RecipeError(u"'%s' asks for a type catalog, but has no size that a type can set." % family["name"])
    rows = [[u""] + [p["name"] + unit.get(p["kind"], u"##OTHER##") for p in columns]]
    for t in family["types"]:
        now = values(recipe, family, t["name"])
        rows.append([t["name"]] + [short(now[p["name"]]) for p in columns])
    for cell in [c for row in rows for c in row]:
        if u"," in cell or u'"' in cell or any(ord(c) > 126 or ord(c) < 32 for c in cell):
            raise RecipeError(u"'%s' can't go in a type catalog. Use plain letters, no comma and no quote mark." % cell)
    return u"".join(u",".join(row) + u"\r\n" for row in rows)


def short(v):
    """a number with at most 4 decimals and no trailing zeros. Text stays as it is. A family and its type as Revit writes them."""
    if isinstance(v, dict):
        return u"%s : %s" % (v["family"], v["type"])
    if isinstance(v, (TEXT, str)):
        return u"" + v
    v = (u"%.4f" % v).rstrip(u"0").rstrip(u".")
    return u"0" if v == u"-0" else v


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
                on = plain(p["value"])               # the recipe's own value, not the type's
                rows.append((p["name"] + (u" off" if on else u" on"), {p["name"]: 0 if on else 1}, {}))
        rows += [(own["name"], own["set"], own.get("expect") or {}) for own in family.get("tests", [])]
        for name, change, expect in rows:
            out.append({"name": u"%s / %s" % (t["name"], name), "type": t["name"], "expect": expect,
                        "set": dict((k, plain(v)) for k, v in change.items()), "skipped": skip.get(name)})
    return out
