# -*- coding: utf-8 -*-
"""Rename views on sheets to  <prefix> - <current name>,  one prefix per sheet collection.

Before a view is renamed, its current name goes into Title on Sheet (only when Title on
Sheet is empty), so what prints on the sheet does not change. A Title on Sheet that is
already filled in is never overwritten.

Pure Python: no Revit here, so it can be tested on its own. The button script feeds it
plain dicts and applies what it returns.
"""

import json
import re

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


def has_prefix(name, prefix):
    """True when the name already carries the prefix: at the start ('PK5.3 - PLAN' for PK5.3, and for PK),
    or as a whole word anywhere ('CD_PK3_DEMO_...' for PK3). Case doesn't matter."""
    n, p = (name or u"").strip().upper(), (prefix or u"").strip().upper()
    if not p:
        return False
    if n.startswith(p):
        return True
    return re.search(u"(?<![A-Z0-9])%s(?![A-Z0-9])" % re.escape(p), n) is not None


LEAD = re.compile(u"^\\s*([A-Za-z]{1,6}\\d+(?:\\.\\d+)*)(?=\\s*[-_ ])")


def detect_prefix(names, share=0.5):
    """The package tag most of a collection's views already carry (PK3 in 'CD_PK3_...', PK5.3 in 'PK5.3 - ...'), or ''."""
    counts = {}
    for n in names:
        tag = parse(n)[1]
        if tag:
            counts[tag.upper()] = counts.get(tag.upper(), 0) + 1
    if not counts or not names:
        return u""
    tag, n = sorted(counts.items(), key=lambda kv: -kv[1])[0]
    return tag if float(n) / len(names) >= share else u""


def pick_style(collection_names, project_style, share=0.5):
    """The collection's own form when most of its views use one, else the project's."""
    st = detect_style(collection_names)
    return st if st[u"count"] and float(st[u"count"]) / max(1, st[u"of"]) >= share else project_style


def tally(names, prefix, style=None):
    """(to rename, already right) for one collection with this prefix (in the given form, if any)."""
    p, _bad = clean_prefix(prefix)
    if not p:
        return 0, 0
    if style is not None:
        ok = len([n for n in names if compose(style, p, n).upper() == n.strip().upper()])
    else:
        ok = len([n for n in names if has_prefix(n, p)])
    return len(names) - ok, ok


# ---- the project's own naming convention ---------------------------------------------------------
# Two forms are recognised: "CD_PK3_ENLARGED ELEVATION" (a short lead, the package tag, the rest, joined
# by "_") and "PK5.3 - PLAN DETAIL 1" (the tag, " - ", the rest). The form most views on sheets already use
# wins, and every renamed view is written in it, so a collection never ends up with two conventions.
TAG = u"[A-Za-z]{1,5}\\d+(?:\\.\\d+)*[A-Za-z]?"    # PK3, PK5.3, QT5C
DASH_RE = re.compile(u"^\\s*(%s)\\s*-\\s*(.+)$" % TAG)
LEAD_RE = re.compile(u"^\\s*([A-Za-z]{1,3})_(%s)_(.+)$" % TAG)
TAGU_RE = re.compile(u"^\\s*(%s)_(.+)$" % TAG)


def parse(name):
    """(lead, tag, rest): 'PK3 - CD_PH1_DEMO' -> ('CD', 'PH1', 'DEMO'); 'PK5.3 - PLAN' -> ('', 'PK5.3', 'PLAN');
    'LEVEL 1 PLAN' -> ('', '', 'LEVEL 1 PLAN'). A leading 'TAG - ' (an earlier rename) is taken off first."""
    n = (name or u"").strip()
    dash_tag = u""
    m = DASH_RE.match(n)
    if m:
        dash_tag, n = m.group(1), m.group(2).strip()
    m = LEAD_RE.match(n)
    if m:
        return m.group(1), m.group(2), m.group(3).strip()
    m = TAGU_RE.match(n)
    if m:
        return u"", m.group(1), m.group(2).strip()
    return u"", dash_tag, n


def detect_style(names):
    """{'form': 'lead' or 'dash', 'lead': 'CD', 'count': views in that form, 'of': all views}."""
    lead, dash, leads = 0, 0, {}
    for n in names:
        if LEAD_RE.match((n or u"").strip()):
            lead += 1
            k = LEAD_RE.match(n.strip()).group(1).upper()
            leads[k] = leads.get(k, 0) + 1
        elif DASH_RE.match((n or u"").strip()):
            dash += 1
    if lead > dash:
        top = sorted(leads.items(), key=lambda kv: -kv[1])[0][0]
        return {u"form": u"lead", u"lead": top, u"count": lead, u"of": len(names)}
    return {u"form": u"dash", u"lead": u"", u"count": dash, u"of": len(names)}


def style_text(style):
    return (u"%s_<package>_<name>" % style[u"lead"]) if style[u"form"] == u"lead" else u"<package> - <name>"


def compose(style, tag, name):
    """The name in the project's form with this package tag in the package slot."""
    lead, _old, rest = parse(name)
    if style[u"form"] == u"lead":
        return u"%s_%s_%s" % (lead or style[u"lead"], tag, rest)
    return u"%s%s%s" % (tag, SEP, rest)


def plan(items, prefixes, old_prefixes=None, other_names=(), style=None):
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
        elif style is not None:
            sty = style.get(it[u"collection"]) if u"form" not in style else style
            target = compose(sty, p, it[u"name"])
            r[u"target"] = target
            if target.upper() == it[u"name"].strip().upper():
                r.update(new=None, set_title=None, status=u"already", note=u"already in the project's form")
            else:
                _l, old_tag, _r = parse(it[u"name"])
                r.update(status=u"rename", note=(u"package %s replaced by %s" % (old_tag, p))
                         if old_tag and old_tag.upper() != p.upper() else u"")
        else:
            base, found = strip_prefix(it[u"name"], [p] + list(old_prefixes.get(it[u"collection"], [])))
            r[u"base"] = base
            if found == p or (found is None and has_prefix(it[u"name"], p)):
                r.update(new=None, set_title=None, status=u"already", note=u"already has " + p)
            else:
                r.update(status=u"rename", note=(u"replaces " + found + SEP) if found else u"")
        out.append(r)
        if r[u"status"] != u"rename":
            staying.append(r[u"name"])
    taken |= set(n.upper() for n in staying)
    for r in out:
        if r[u"status"] != u"rename":
            continue
        new = r.get(u"target") or (r[u"prefix"] + SEP + r[u"base"])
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


def as_json(data):
    """json in plain letters: \u00e9 is written as an escape. IronPython's own json.dumps stops at the first accent."""
    return re.sub(u"[^\x00-\x7f]", lambda m: u"\\u%04x" % ord(m.group(0)), u"" + json.dumps(data, ensure_ascii=False))
