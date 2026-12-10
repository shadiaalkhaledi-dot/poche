# -*- coding: utf-8 -*-
"""Rename views on sheets to  <prefix> - <current name>,  one prefix per sheet collection.

Before a view is renamed, its current name goes into Title on Sheet (only when Title on
Sheet is empty), so what prints on the sheet does not change. A Title on Sheet that is
already filled in is never overwritten.

Pure Python: no Revit here, so it can be tested on its own. The button script feeds it
plain dicts and applies what it returns.
"""

SEP = u" - "
NO_COLLECTION = u"(no sheet collection)"
# characters Revit refuses in view names
INVALID = u'\\:{}[]|;<>?`~'


def clean_prefix(text):
    """(prefix without the characters Revit refuses, the characters removed)."""
    t = (text or u"").strip()
    bad = u"".join(sorted(set(c for c in t if c in INVALID)))
    for c in bad:
        t = t.replace(c, u"")
    t = t.strip().rstrip(u"-").strip()
    return t, bad


def strip_prefix(name, prefixes):
    """(name without a leading '<p> - ' for any p in prefixes, the prefix found or None)."""
    for p in sorted((p for p in prefixes if p), key=len, reverse=True):
        head = p + SEP
        if name.upper().startswith(head.upper()):
            return name[len(head):], p
    return name, None


def plan(items, prefixes, old_prefixes=None, other_names=()):
    """items: [{id, name, title, collection}]  (title = Title on Sheet, '' when empty)
    prefixes: {collection: prefix}  ('' or missing = leave that collection alone)
    old_prefixes: {collection: [prefixes used before]}: stripped so a rerun replaces, not stacks
    other_names: names of every view that is not in items (Revit names must be unique)

    Returns items with: new (name or None), set_title (text or None), status, note."""
    old_prefixes = old_prefixes or {}
    taken = set(n.upper() for n in other_names)
    out = []
    # names that stay as they are hold their spot first
    staying = []
    for it in items:
        r = dict(it)
        p = (prefixes.get(it[u"collection"]) or u"").strip()
        r[u"prefix"] = p
        if not p:
            r.update(new=None, set_title=None, status=u"skip", note=u"no prefix for this collection")
        else:
            base, found = strip_prefix(it[u"name"], [p] + list(old_prefixes.get(it[u"collection"], [])))
            r[u"base"] = base
            if found == p:
                r.update(new=None, set_title=None, status=u"already", note=u"already starts with " + p + SEP)
            else:
                r.update(status=u"rename", note=(u"replaces " + found + SEP) if found else u"")
        out.append(r)
        if r[u"status"] != u"rename":
            staying.append(r[u"name"])
    taken |= set(n.upper() for n in staying)
    for r in out:
        if r[u"status"] != u"rename":
            continue
        new = r[u"prefix"] + SEP + r[u"base"]
        n, k = new, 2
        while n.upper() in taken:
            n = u"%s (%d)" % (new, k)
            k += 1
        if n != new:
            r[u"note"] = (r[u"note"] + u"; " if r[u"note"] else u"") + u"another view has that name"
        taken.add(n.upper())
        r[u"new"] = n
        title = (r.get(u"title") or u"").strip()
        # the exact name the sheet prints today (old prefix and all): the sheet must not change
        r[u"set_title"] = None if title else r[u"name"]
    return out


def example(prefix, name):
    """What one view name becomes, for the dialog's grey line."""
    p, _bad = clean_prefix(prefix)
    return (p + SEP + name) if p else u"Left as it is"
