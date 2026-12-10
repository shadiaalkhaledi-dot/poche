# -*- coding: utf-8 -*-
"""name_of(el): an element's name, safely, for every Poché tool.

IronPython (pyRevit) can raise "AttributeError: Name" when reading .Name on some Revit elements,
element TYPES above all (RevitLinkType, FamilySymbol, tag types). name_of tries .Name, then the
type-name parameters, then the Element.Name property itself, and returns u"" rather than failing.
Only for reading: setting a name (view.Name = ...) stays as it is.
"""


def name_of(el):
    if el is None:
        return u""
    try:
        v = el.Name
        if v is not None:
            return u"%s" % v
    except Exception:
        pass
    try:
        from pyrevit import DB
    except Exception:
        return u""
    for bip in ("ALL_MODEL_TYPE_NAME", "SYMBOL_NAME_PARAM", "ELEM_TYPE_PARAM"):
        try:
            p = el.get_Parameter(getattr(DB.BuiltInParameter, bip))
            v = p.AsString() if p is not None else None
            if v:
                return u"%s" % v
        except Exception:
            pass
    try:
        return u"%s" % DB.Element.Name.__get__(el)
    except Exception:
        return u""
