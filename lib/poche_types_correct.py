# -*- coding: utf-8 -*-
"""Corrects words on wall, ceiling, floor and roof types from a list file, in one undo step.

The list is kept outside this code:
    {"format": "poche-types-corrections", "version": 1, "name": .., "model": the project's name,
     "fixes": [{"group": "Walls", "type": .., "parameter": the name Revit shows, "was": .., "now": .., "why": ..}]}
Only typed text, the type's own name (parameter "Type Name"), and how thick a layer is (parameter "Layer 1 thickness", in mm,
counted from the outside in or the top down). A fix is made only where the type still says what the list
says it said, and only in the project that the list is for. So a list can't change another project, or undo someone's edit.

API used, checked against the Revit API 2025 reference:
  Element: Parameters, Name; Parameter: Definition, IsReadOnly, StorageType, AsString, Set; Document.Regenerate; Transaction
  HostObjAttributes.GetCompoundStructure, SetCompoundStructure; CompoundStructure: GetLayers, SetLayerWidth
"""
import io
import json
import os
import re

from pyrevit import DB
from poche_names import name_of
import poche_types as T
import poche_types_revit as R

FORMAT, NAME = u"poche-types-corrections", u"Type Name"
BIGGEST = 5000000
LAYER = re.compile(u"^Layer ([1-9][0-9]?) thickness$")
MM = re.compile(u"^[0-9]{1,4}([.][0-9])?$")
BAD = u'\\/:{}[]|;<>?`~'


def words(text):
    """one way to write line breaks, so two texts can be compared"""
    return (text or u"").replace(u"\r\n", u"\n").replace(u"\r", u"\n").strip()


def read(path):
    """a list from disk, or None when the file is something else"""
    try:
        if os.path.getsize(path) > BIGGEST:
            return None
        with io.open(path, encoding="utf-8-sig") as f:
            data = json.loads(f.read())
    except (IOError, OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("format") == FORMAT else None


def newest(folders, model):
    """(the list for this project with the highest version or None, the projects that other lists are for)"""
    best, others = None, set()
    for folder in folders:
        for n in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            data = read(os.path.join(folder, n)) if n.lower().endswith(".json") else None
            if data is None:
                continue
            if data.get("model") != model:
                others.add(u"%s" % (data.get("model") or u"no project"))
            elif best is None or data.get("version", 0) > best.get("version", 0):
                best = data
    return best, sorted(others)


def faults(data):
    """what is wrong with the list itself, in words"""
    out, seen = [], set()
    for f in data.get("fixes") or []:
        texts = [f.get(k) for k in ("type", "parameter", "was", "now")]
        if [x for x in texts if not isinstance(x, type(u""))] or not texts[0] or not texts[1]:
            out.append(u"%s: a fix needs a type, a parameter, what it says and what it should say." % (f.get("type") or u"A fix"))
            continue
        key = (f.get("group"), f["type"], f["parameter"])
        if key in seen:
            out.append(u"%s: %s is in the list twice." % (f["type"], f["parameter"]))
        seen.add(key)
        if f.get("group") not in [g for g, _, _ in R.KINDS]:
            out.append(u"%s: it is not a wall, ceiling, floor or roof." % f["type"])
        if f["parameter"] == NAME and (not f["now"].strip() or [c for c in f["now"] if c in BAD]):
            out.append(u"%s: Revit refuses the name %s." % (f["type"], f["now"]))
        if LAYER.match(f["parameter"]) and not (MM.match(f["was"]) and MM.match(f["now"]) and float(f["now"]) > 0):
            out.append(u"%s: %s needs a number in mm." % (f["type"], f["parameter"]))
    return out if data.get("fixes") else [u"The list has no fixes."]


def _types(doc, group):
    cls = [c for g, c, _ in R.KINDS if g == group][0]
    return list(DB.FilteredElementCollector(doc).OfClass(getattr(DB, cls)))


def _parameter(t, name):
    """(the parameter, why it can't be used)"""
    found = [p for p in t.Parameters if p.Definition.Name == name]
    if len(found) > 1:                                 # two can show the same name: the one that says something
        found = [p for p in found if p.StorageType == DB.StorageType.String and p.AsString()] or found
    if len(found) != 1:
        return None, u"it has no %s" % name if not found else u"it has %d fields called %s" % (len(found), name)
    if found[0].StorageType != DB.StorageType.String:
        return None, u"%s is not a text" % name
    if found[0].IsReadOnly:
        return None, u"%s can't be changed" % name
    return found[0], None


def _layer(t, name):
    """(the type's layers, which one this is), or an error in words"""
    i, layers = int(LAYER.match(name).group(1)) - 1, t.GetCompoundStructure()
    if layers is None or i >= len(list(layers.GetLayers())):
        raise ValueError(u"it has no layer %d" % (i + 1))
    return layers, i


def said(t, name):
    """what the type says now"""
    if name == NAME:
        return name_of(t)
    if LAYER.match(name):
        layers, i = _layer(t, name)
        return T.number(list(layers.GetLayers())[i].Width * R.MM)
    p, why = _parameter(t, name)
    if why:
        raise ValueError(why)
    return p.AsString() or u""


def plan(doc, fixes):
    """(fixes to make, each with its "element", [fixes that are right already], [(fix, why it is left alone)])"""
    todo, right, left = [], [], []
    for f in fixes:
        types = _types(doc, f["group"])
        mine = [t for t in types if name_of(t) == f["type"]]
        renamed = f["parameter"] == NAME and not mine and [t for t in types if name_of(t) == f["now"]]
        if renamed:
            right.append(f)
            continue
        # a list that also renames the type still finds it after that
        after = [g["now"] for g in fixes if (g["group"], g["type"], g["parameter"]) == (f["group"], f["type"], NAME)]
        mine = mine or [t for t in types if name_of(t) in after]
        if len(mine) != 1:
            left.append((f, u"there is no such type here" if not mine else u"%d types have this name" % len(mine)))
            continue
        try:
            now = words(said(mine[0], f["parameter"]))
        except ValueError as ex:
            left.append((f, u"%s" % ex))
            continue
        if now == words(f["now"]):
            right.append(f)
        elif now != words(f["was"]):
            left.append((f, u"it says \u201c%s\u201d, which is not what the list expected" % (now or u"nothing")))
        elif f["parameter"] == NAME and [t for t in types if name_of(t).lower() == f["now"].lower() and t.Id != mine[0].Id]:
            left.append((f, u"another type is called %s already" % f["now"]))
        else:
            todo.append(dict(f, element=mine[0], before=now))
    return todo, right, left


def _check(todo):
    for f in todo:
        now = words(said(f["element"], f["parameter"]))
        if now != words(f["now"]):
            raise ValueError(u"%s: %s says \u201c%s\u201d after the change" % (f["type"], f["parameter"], now))


def correct(doc, todo):
    """make these fixes and read them back. None when it worked, else why nothing was changed"""
    change, doing = DB.Transaction(doc, u"Poch\u00e9: correct types"), u""
    change.Start()
    try:
        for f in todo:
            doing = u"%s, %s: " % (f["type"], f["parameter"])
            if f["parameter"] == NAME:
                f["element"].Name = f["now"].strip()
            elif LAYER.match(f["parameter"]):
                layers, i = _layer(f["element"], f["parameter"])
                layers.SetLayerWidth(i, float(f["now"]) / R.MM)
                f["element"].SetCompoundStructure(layers)
            else:
                p, why = _parameter(f["element"], f["parameter"])
                if why:
                    raise ValueError(why)
                if not p.Set(words(f["now"]).replace(u"\n", u"\r\n")):
                    raise ValueError(u"Revit didn't take the words")
        doc.Regenerate()
        doing = u""
        _check(todo)
        if change.Commit() != DB.TransactionStatus.Committed:
            return u"Revit did not keep the change."
    except Exception as ex:
        if change.HasStarted() and not change.HasEnded():
            change.RollBack()
        return u"%s%s" % (doing, ex)
    return None
