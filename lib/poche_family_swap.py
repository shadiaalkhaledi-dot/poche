# -*- coding: utf-8 -*-
"""Can a nested part be swapped for another family, and do its locks and links stay?

Asked before a family with nested parts is built, when a second family of the same category is loaded too, and undone
before the build. A small family is built by the family engine: one placed part, locked at its centres to three planes and
linked by what both families have. Then its type is tied to a family type parameter, and it is swapped there and back.
After each swap the planes move and the linked sizes change, and every answer is read from the placed part.

NOT PROVEN IN REVIT YET, and Autodesk's reference doesn't say which setting takes a family type parameter: both that
could are tried. If neither works the part is swapped directly, so the locks and links still get their answer.
Calls checked against Revit's reference: FamilyManager: AddParameter(name, group, category, instance) Set(parameter,
ElementId) CanElementParameterBeAssociated AssociateElementParameterToFamilyParameter GetAssociatedFamilyParameter
FamilyInstance.Symbol  FamilySymbol.Family  Element: Category IsValidObject  GeometryInstance.GetInstanceGeometry
"""
from pyrevit import DB

import poche_family_engine as engine
import poche_family_recipe as R
from poche_names import name_of

MM = engine.MM
SWAP = u"whether a nested part can be swapped for another family and keep its locks and links"
HOST, PART, CHOICE = u"Poche Swap Test", u"Swapped part", u"Poche Swap Choice"
STARTS = {u"X": 40.0, u"Y": 30.0, u"Z": 300.0}       # mm: where the three planes stand
BY = 7.0                                             # mm: how far they move


def loaded(doc):
    return list(DB.FilteredElementCollector(doc).OfClass(DB.FamilySymbol))


def others(doc, family):
    """[symbol], one for each loaded family of the same category as the first nested part that the family doesn't use."""
    used = [n["family"] for n in family.get("nested", [])]
    mine = [s for s in loaded(doc) if used and name_of(s.Family) == used[0]]
    if not mine:
        return []
    out = {}
    for s in sorted(loaded(doc), key=name_of):
        name = name_of(s.Family)
        if name not in used and s.Category is not None and name_of(s.Category) == name_of(mine[0].Category):
            out.setdefault(name, s)
    return [out[k] for k in sorted(out)]


def unused(doc, recipe, family):
    """names of the loaded families of the same kind that the family doesn't use, not even inside another one. One that
    was only loaded for this trial has to be taken out by hand before the family is saved."""
    inside, look = set(), [family]
    while look:
        for name in [n["family"] for n in look.pop().get("nested", [])]:
            if name not in inside:
                inside.add(name)
                look += [f for f in recipe["families"] if f["name"] == name]
    return [n for n in [name_of(s.Family) for s in others(doc, family)] if n not in inside]


def why_not_tried(doc, family):
    """for the report, when the trial had nothing to swap with."""
    first, more = family["nested"][0]["family"], [name_of(s.Family) for s in others(doc, family)]
    if not more:
        return u"Not run. No second family is loaded that could take the place of %s." % first
    return u"Not run. Loaded, but without the references or links to take the place of %s: %s." % (first, u", ".join(more))


def in_both(doc, symbol, nested):
    """the links of a placement that the other family can take too, by placing it for a moment. None if it doesn't have
    the references that hold the part."""
    change = DB.Transaction(doc, "Poche: look at a loaded family")
    change.Start()
    try:
        if not symbol.IsActive:
            symbol.Activate()
            doc.Regenerate()
        part = doc.FamilyCreate.NewFamilyInstance(DB.XYZ.Zero, symbol, DB.Structure.StructuralType.NonStructural)
        doc.Regenerate()
        for h in nested["holds"]:
            if len(list(part.GetReferences(getattr(DB.FamilyInstanceReferenceType, engine.NESTED_REF[h["ref"]])))) != 1:
                return None
        return [l for l in nested.get("links", []) if part.LookupParameter(l["nested"]) is not None]
    finally:
        engine.undo(change)


def small_recipe(recipe, family, standards, nested, links):
    """a made-up family with one placement of the part, and the recipe's own family for that part beside it."""
    sizes, planes, holds, params, skip = dict(recipe["sizes"]), [], [], [], []
    values = R.values(recipe, family, family["types"][0]["name"])
    origin = R.origin_planes(family, standards)
    for h in nested["holds"]:
        axis = h["axis"]
        size, plane = u"Poche Swap " + axis, u"Poche Swap Plane " + axis
        sizes[size] = {"kind": "length", "value": STARTS[axis], "min": STARTS[axis] - BY, "max": STARTS[axis] + BY}
        params.append({"name": size, "kind": "length", "instance": False, "group": "Dimensions", "size": size, "tooltip": size})
        planes.append({"name": plane, "axis": axis, "from": origin[axis], "direction": 1, "distance": size})
        holds.append({"axis": axis, "how": "lock", "ref": h["ref"], "plane": plane})
    for p in family["parameters"]:
        if p["name"] in [l["host"] for l in links]:
            plain = dict((k, p[k]) for k in ("name", "kind", "instance", "group", "tooltip", "size", "value") if p.get(k) is not None)
            if p.get("formula") is not None:         # here it is only a size to link, so its usual answer will do
                if p["name"] not in values and p["kind"] != u"yesno":
                    skip.append(p["name"])           # its usual answer isn't known here, and a wrong size could break the part
                    continue
                plain["value"] = values.get(p["name"], 1)
            params.append(plain)
    links = [l for l in links if l["host"] not in skip]
    host = {"name": HOST, "kind": "3d", "category": family["category"], "template": family["template"],
            "settings": family.get("settings") or {}, "parameters": params, "planes": planes, "solids": [],
            "nested": [{"name": PART, "family": nested["family"], "type": nested["type"], "holds": holds, "links": links}],
            "types": [{"name": HOST, "set": {}}]}
    return dict(recipe, id=u"trial", sizes=sizes, families=[R.family_of(recipe, nested["family"]), host])


def swap(doc, recipe, standards, family, where, when, versions, listen, say):
    """([rows for the report's "learned"], undone). Nothing is asked when no second family is loaded."""
    out, nested = [], (family.get("nested") or [None])[0]
    if nested is None or not [f for f in recipe["families"] if f["name"] == nested["family"]]:
        return out, True

    def told(asked, expected, answer):
        say(u"swap: %s: %s" % (asked, answer))
        out.append({"settles": SWAP, "asked": asked, "expected": expected, "answer": answer})
    other, links = None, None
    try:
        for s in others(doc, family):
            links = in_both(doc, s, nested)
            if links:
                other = s
                break
    except Exception as ex:
        told(u"looking at the other loaded families", u"no error", engine.first_line(ex))
    if other is None or doc.IsModifiable:            # modifiable = the look itself could not be undone
        return out, not doc.IsModifiable
    small = small_recipe(recipe, family, standards, nested, links)
    r = engine.build(doc, small, standards, HOST, where, when, versions, listen, trial=True,
                     say=lambda text: say(u"swap, " + text), also=lambda b: there_and_back(b, small, other, told))
    if r["break"]:
        told(u"the whole trial", u"no error", u"%s: %s" % (r["break"]["item"], r["break"]["error"]))
    for c in [c for c in r["cases"] if c.get("faults")]:
        told(u"the trial before any swap, " + c["name"].split(u" / ")[-1], u"no faults", u" ".join(c["faults"]))
    for l in r["late"]:
        told(u"the trial before any swap, " + l["name"].split(u" / ")[-1], u"right at once", u"right when Revit was asked twice")
    return out, r["break"]["undone"] if r["break"] else True


def there_and_back(b, recipe, other, told):
    nested, part = b.nested[PART]
    links = nested["links"]
    own = part.Symbol
    if not other.IsActive:
        other.Activate()
    choice, tied, why = None, None, []
    try:
        b.item = u"making a family type parameter"
        choice = b.fm.AddParameter(CHOICE, DB.GroupTypeId.Construction, own.Category, False)
        b.fm.Set(choice, own.Id)
    except Exception as ex:
        why.append(u"%s: %s" % (b.item, engine.first_line(ex)))
    for setting in () if why else (u"ELEM_TYPE_PARAM", u"ELEM_FAMILY_AND_TYPE_PARAM"):
        try:
            b.item = u"tying " + setting
            b.fm.AssociateElementParameterToFamilyParameter(part.get_Parameter(getattr(DB.BuiltInParameter, str(setting))), choice)
            tied = setting
            break
        except Exception as ex:
            why.append(u"%s: %s" % (setting, engine.first_line(ex)))
    told(u"can the part's type be tied to a family type parameter", u"yes, by ELEM_TYPE_PARAM",
         u"yes, by " + tied if tied else u"no. " + u" ".join(why))
    after_swap(b, recipe, part, own, links, told, u"before any swap")
    for symbol in (other, own):
        b.item = u"swapping to " + name_of(symbol.Family)
        if tied:
            b.fm.Set(choice, symbol.Id)
        else:
            part.Symbol = symbol
        b.doc.Regenerate()
        after_swap(b, recipe, part, symbol, links, told,
                   u"after swapping%s to %s" % (u"" if tied else u" directly", name_of(symbol.Family)))


def after_swap(b, recipe, part, symbol, links, told, now):
    """read everything from the placed part. now = when this is, for the report."""
    name = name_of(symbol.Family)
    if not part.IsValidObject:
        told(now + u", the placed part", name, u"it is gone")
        return
    told(now + u", the placed part", name, name_of(part.Symbol.Family))
    locks = [e for what, e, _ in b.kept if what.startswith(u"Lock " + PART)]
    told(now + u", locks still there", len(locks), len([e for e in locks if e.IsValidObject and e.IsLocked]))
    lost = [l["nested"] for l in links if not still_linked(b, part, l)]
    told(now + u", links lost", u"none", u", ".join(lost) or u"none")

    axes = sorted(STARTS)
    at = place_of(part)
    for axis in axes:
        b.set(u"Poche Swap " + axis, STARTS[axis] + BY)
    b.doc.Regenerate()
    told(now + u", the planes moved %g mm on X, Y and Z. The part moved" % BY, u", ".join([u"%g" % BY] * 3),
         u", ".join(u"%g" % (round(q - p, 2) + 0.0) for p, q in zip(at, place_of(part))))

    params = dict((p["name"], p) for p in R.family_of(recipe, HOST)["parameters"])
    usual, before, changed, stayed = {}, volume(part), [], []
    for l in links:
        size = recipe["sizes"].get(params[l["host"]].get("size")) or {}
        if params[l["host"]]["kind"] != u"length" or size.get("max") is None or size["max"] == size["value"]:
            continue
        usual[l["host"]] = b.read(l["host"])
        b.set(l["host"], size["max"])
        changed.append((l["nested"], size["max"]))
    b.doc.Regenerate()
    for inner, want in changed:
        q = part.LookupParameter(inner)
        if q is None or abs(q.AsDouble() * MM - want) > engine.NEAR:
            stayed.append(inner)
    told(now + u", linked sizes that didn't follow (%d changed)" % len(changed), u"none", u", ".join(stayed) or u"none")
    told(now + u", the part's own shape changed with them", u"yes", u"yes" if abs(volume(part) - before) > 1 else u"no")
    for host, v in usual.items():
        b.set(host, v)
    for axis in axes:
        b.set(u"Poche Swap " + axis, STARTS[axis])
    b.doc.Regenerate()


def still_linked(b, part, link):
    q = part.LookupParameter(link["nested"])
    f = q and b.fm.GetAssociatedFamilyParameter(q)
    return bool(f) and f.Definition.Name == link["host"]


def place_of(part):
    p = part.Location.Point
    return [p.X * MM, p.Y * MM, p.Z * MM]


def volume(part):
    """mm3 of everything in the placed part."""
    out = 0.0
    for g in part.get_Geometry(DB.Options()) or []:
        for s in g.GetInstanceGeometry() if isinstance(g, DB.GeometryInstance) else [g]:
            if isinstance(s, DB.Solid):
                out += s.Volume * MM ** 3
    return out
