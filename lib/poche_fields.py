# -*- coding: utf-8 -*-
"""Study Schedule without Revit: what a filter says about one element, why a family is missing, and the words on the page.

A filter answers True (lets it through), False (keeps it out) or None: we can't be sure how Revit reads it. None is never
shown as a reason. What Revit really lists is read too, so a wrong guess here shows up (disagree)."""

FORMAT, VERSION = u"poche-schedule/1", 1
ASKS = {"HasParameter": u"parameter exists", "Equal": u"equals", "NotEqual": u"does not equal", "GreaterThan": u"is greater than",
        "GreaterThanOrEqual": u"is greater than or equal to", "LessThan": u"is less than",
        "LessThanOrEqual": u"is less than or equal to", "Contains": u"contains", "NotContains": u"does not contain",
        "BeginsWith": u"begins with", "NotBeginsWith": u"does not begin with", "EndsWith": u"ends with",
        "NotEndsWith": u"does not end with", "HasValue": u"has a value", "HasNoValue": u"has no value",
        "IsAssociatedWithGlobalParameter": u"is tied to global parameter",
        "IsNotAssociatedWithGlobalParameter": u"is not tied to global parameter"}
NO_VALUE = ("HasParameter", "HasValue", "HasNoValue")
SOURCES = {"built-in": u"Built into Revit", "shared": u"Shared parameter", "project": u"Project parameter, not shared",
           "calculated": u"Worked out in the schedule", "combined": u"Several parameters in one column", "unknown": u"Not known"}


def plural(n, one, many=None):
    return u"%d %s" % (n, one if n == 1 else many or one + u"s")


def file_name(name, when):
    return u"Schedule %s %s.json" % (u"".join(u"_" if c in u'<>:"/\\|?*' else c for c in name).strip(u" ."), when)


def _words(ask, has, wants):
    pairs = [(has, wants), (has.lower(), wants.lower())]
    bare = ask.replace("Not", "")
    said = set({"Equal": a == b, "Contains": b in a, "BeginsWith": a.startswith(b), "EndsWith": a.endswith(b)}[bare]
               for a, b in pairs)
    if len(said) > 1:                                    # only capitals differ: Revit decides
        return None
    return said.pop() != ("Not" in ask)


def passes(ask, found, value, wants):
    """found: the element has this parameter. value: None (empty), text, a number, or an id as ("id", text)."""
    if ask == "HasParameter":
        return bool(found)
    if not found:
        return None
    if ask in ("HasValue", "HasNoValue"):
        return None if value == u"" else (value is not None) == (ask == "HasValue")
    if value is None or wants is None:
        return None
    text = type(u"")
    if isinstance(value, text) and isinstance(wants, text):
        return _words(ask, value, wants) if ask.replace("Not", "") in ("Equal", "Contains", "BeginsWith", "EndsWith") else None
    if isinstance(value, tuple) and isinstance(wants, tuple):
        return {"Equal": value == wants, "NotEqual": value != wants}.get(ask)
    if isinstance(value, (text, tuple)) or isinstance(wants, (text, tuple)):
        return None
    same = abs(value - wants) < 1e-6
    return {"Equal": same, "NotEqual": not same, "GreaterThan": value > wants and not same, "LessThan": value < wants and not same,
            "GreaterThanOrEqual": value > wants or same, "LessThanOrEqual": value < wants or same}.get(ask)


def filter_words(f):
    said = u"%s %s" % (f["field"], ASKS.get(f["ask"], f["ask"]))
    return said if f["ask"] in NO_VALUE else u"%s %s" % (said, f["value"] or u"(empty)")


def source_words(f, category):
    """where a field comes from, and who has to bring it"""
    said = SOURCES.get(f["source"], f["source"])
    if f["source"] not in ("shared", "project"):
        return said
    if f["bound"] and category in f["bound"]:
        return u"%s \u00b7 the project gives it to %s" % (said, category)
    if f["bound"]:
        return u"%s \u00b7 the project gives it to %s, not to %s" % (said, u", ".join(f["bound"]), category)
    return u"%s \u00b7 the family has to bring it" % said


def family_name(g):
    return g["family"] + (u" (inside another)" if g["inside"] else u"")


def missing(data, g):
    """the fields this family doesn't have at all, those that a filter needs first. Room fields aren't the family's."""
    out = []
    for f in data["fields"]:
        s = g["fields"].get(f["key"])
        if s and s["lacks"] and not s["filled"] and not s["empty"]:
            out.append((f, s))
    return sorted(out, key=lambda x: (not x[0]["filtered"], x[0]["hidden"], x[0]["order"]))


def why(data, g):
    """[reason]: why some of these aren't in the schedule. Empty when all are."""
    out = []
    if g["shown"] >= g["placed"]:
        return out
    for f, no in zip(data["filters"], g["stopped"]):
        if no:
            out.append(u"The filter \u201c%s\u201d keeps out %s." % (filter_words(f), u"all of them" if no == g["placed"] else u"%d" % no))
    if g["other_phase"]:
        out.append(u"%d not shown by the schedule's phase and phase filter." % g["other_phase"])
    if g["other_option"]:
        out.append(u"%d in a design option that isn't the main one." % g["other_option"])
    if not out:
        doubt = [filter_words(f) for f, n in zip(data["filters"], g["unsure"]) if n]
        out.append(u"The reason isn't clear from the settings." + (u" Look at: %s." % u"; ".join(doubt) if doubt else u""))
    return out


def field_words(f, s):
    """what one family has for one field"""
    if s["lacks"] and not s["filled"] and not s["empty"]:
        said = u"doesn't have it"
        if s["namesake"]:
            said += u", only another one with the same name (%s)" % u", ".join(s["namesake"])
        return said
    parts = [u"%s (%d)" % (v, n) for v, n in s["values"][:3]]
    if len(s["values"]) > 3:
        parts.append(u"and %d more" % (len(s["values"]) - 3))
    if s["empty"]:
        parts.append(u"empty (%d)" % s["empty"])
    if s["lacks"]:
        parts.append(u"doesn't have it (%d)" % s["lacks"])
    return u", ".join(parts) + (u" \u00b7 %s" % u" and ".join(s["where"]) if s["where"] else u"")
