# -*- coding: utf-8 -*-
"""The doors of a model as plain data: what Survey Doors keeps, and how it reads on screen.

No Revit in here. poche_doortypes_revit.py reads the model into this shape:

    {"format": "poche-doors", "version": 1, "model": name, "revit": "2025", "exported": "2026-12-29 09:00", "units": "mm",
     "families": [{"name": .., "placement": "OneLevelBasedHosted", "shared": bool, "in_place": bool, "problems": [text],
                   "types": [{"name": .., "uid": .., "params": {name: text}, "count": placed, "inside": placed in other doors}]}],
     "doors": [{"uid": .., "family": .., "type": .., "wall": wall type or "", "phase": .., "demolished": bool, "option": bool,
                "picks": {parameter: "Family : Type"}, "parts": ["Family : Type"], "params": {name: text}}],
     "parameters": {name: {"instance": bool, "shared": id or None}},
     "schedules": [{"name": .., "columns": [[heading, field name, kind]]}],
     "links": [{"name": .., "loaded": .., "doors": n}], "problems": [text], "not_read": placed doors that failed}

"picks" are the door's own drop-downs that hold a family type, such as the leaf and the frame. "parts" are the shared
families really placed inside the door. Values are as Revit shows them, in the project's own units.
"""
import poche_types as T

FORMAT, VERSION = u"poche-doors", 1


def one_name(family, kind):
    """Family : Type, or the one name when both are the same"""
    return family if not kind or kind == family else u"%s : %s" % (family, kind)


def file_name(model, stamp):
    return T.file_name(model, stamp).replace(u"Types", u"Doors", 1)


def _tally(words):
    """[(word, how often)], the most used first"""
    n = {}
    for w in words:
        n[w] = n.get(w, 0) + 1
    return sorted(n.items(), key=lambda x: (-x[1], T.natural(x[0])))


def makeups(doors):
    """the doors sorted by how they are made: the same family, type, picks and parts. The most used first."""
    groups = {}
    for d in doors:
        key = (d["family"], d["type"], tuple(sorted(d["picks"].items())), tuple(sorted(d["parts"])))
        groups.setdefault(key, []).append(d)
    out = [{"name": one_name(k[0], k[1]), "picks": list(k[2]), "parts": _tally(k[3]), "doors": g} for k, g in groups.items()]
    return sorted(out, key=lambda m: (-len(m["doors"]), T.natural(m["name"]), m["picks"], m["parts"]))


def made_of(m):
    """the grey line under a make-up: what is picked, else what is inside"""
    if m["picks"]:
        return u" \u00b7 ".join(u"%s %s" % (k, v) for k, v in m["picks"])
    return u" \u00b7 ".join(u"%s%s" % (v, u" \u00d7 %d" % n if n > 1 else u"") for v, n in m["parts"]) or u"no parts of its own"


def values(m, most=6):
    """what opens under a make-up: [(parameter, its values and how many doors have each)]"""
    rows, total = [], len(m["doors"])
    if m["picks"] and m["parts"]:
        rows.append((u"Inside", u", ".join(u"%s%s" % (v, u" \u00d7 %d" % n if n > 1 else u"") for v, n in m["parts"])))
    walls = _tally([d["wall"] or u"(not in a wall)" for d in m["doors"]])
    names = set(k for d in m["doors"] for k in d["params"]) - set(k for k, _ in m["picks"])
    for name, said in [(u"In wall", walls)] + [(k, _tally([d["params"].get(k, u"(empty)") for d in m["doors"]]))
                                               for k in sorted(names, key=T.natural)]:
        if len(said) == 1:
            text = said[0][0]
        elif len(said) > most and len(said) > total / 2.0:
            text = u"%d different values" % len(said)
        else:
            text = u", ".join(u"%s (%d)" % x for x in said[:most])
            if len(said) > most:
                text += u" and %d more" % (len(said) - most)
        rows.append((name, text))
    return rows


def used(f):
    return sum(t["count"] for t in f["types"]), sum(t["inside"] for t in f["types"])


def families(data):
    """the placed ones first, then the parts inside doors, then the unused"""
    return sorted(data["families"], key=lambda f: (0 if used(f)[0] else 1 if used(f)[1] else 2, T.natural(f["name"])))


def family_words(f):
    placed, inside = used(f)
    said = [u"%d placed" % placed] if placed else []
    if inside:
        said.append(u"%d inside doors" % inside)
    return u", ".join(said) or u"not used"


def problems(data):
    return [u"%s: %s" % (f["name"], p) for f in data["families"] for p in f["problems"]] + data["problems"]
