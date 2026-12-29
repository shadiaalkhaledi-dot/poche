# -*- coding: utf-8 -*-
"""Poché print-set logic: pure Python, no Revit imports, so it can be tested
outside Revit. Used by Print Sets > Survey and Print Sets > Organize.

Works on IronPython 2.7 and CPython 3.
"""
import io
import csv

# Characters Revit does not allow in element names.
INVALID_CHARS = u'\\:{}[]|;<>?`~'
PLAN_COLUMNS = [u"id", u"current_name", u"new_name", u"action", u"group", u"reason"]
ACTIONS = (u"keep", u"rename", u"delete")
TEMP_PREFIX = u"~poche~"


def _u(t):
    if t is None:
        return u""
    try:
        return unicode(t)  # noqa: F821 (IronPython / Py2)
    except NameError:
        return str(t)


# ---- name transforms ------------------------------------------------------
def transform(name, op, a=u"", b=u""):
    """Return the new name for one operation.
    op: prefix | suffix | replace | upper | strip
    """
    name = _u(name)
    if op == u"prefix":
        return _u(a) + name
    if op == u"suffix":
        return name + _u(a)
    if op == u"replace":
        return name.replace(_u(a), _u(b)) if a else name
    if op == u"upper":
        return name.upper()
    if op == u"strip":
        return u" ".join(name.split())
    raise ValueError(u"unknown operation: %s" % op)


def bad_chars(name):
    return u"".join(sorted(set(c for c in _u(name) if c in INVALID_CHARS)))


# ---- which set belongs to a revision ----------------------------------------
def closest(sets, sheets):
    """(set key, share 0..1): the set whose sheets match these best (shared / all in either), or (None, 0.0).
    sets: {key: sheet ids}. Used by Survey (set beside each revision) and Issue Check (the set it proposes)."""
    want = set(sheets)
    best, score = None, 0.0
    for sid in sorted(sets):
        have = set(sets[sid])
        if not have or not want:
            continue
        j = float(len(want & have)) / len(want | have)
        if j > score:
            best, score = sid, j
    return best, score


# ---- plan building and validation -------------------------------------------
class Change(object):
    def __init__(self, set_id, current, new_name=None, action=u"keep", group=u"", reason=u""):
        self.id = _u(set_id)
        self.current = _u(current)
        self.new = _u(new_name) if new_name not in (None, u"") else self.current
        self.action = _u(action).strip().lower() or u"keep"
        self.group = _u(group)
        self.reason = _u(reason)
        self.status = u"ok"       # ok | unchanged | blocked
        self.problem = u""

    @property
    def renames(self):
        return self.action == u"rename" and self.new != self.current

    def __repr__(self):
        return u"<Change %s %s %r->%r %s %s>" % (self.id, self.action, self.current,
                                                 self.new, self.status, self.problem)


def validate(changes):
    """Mark each Change ok / unchanged / blocked. Returns the same list.

    Rules:
      - action must be keep, rename or delete
      - a rename needs a non-empty name without Revit's forbidden characters
      - final names must be unique across every set that is kept or renamed
        (a deleted set frees its name; a swap A<->B is allowed)
    """
    for c in changes:
        c.status, c.problem = u"ok", u""
        if c.action not in ACTIONS:
            c.status, c.problem = u"blocked", u"unknown action '%s'" % c.action
            continue
        if c.action == u"rename":
            c.new = c.new.strip()
            if not c.new:
                c.status, c.problem = u"blocked", u"new name is empty"
            elif bad_chars(c.new):
                c.status, c.problem = u"blocked", u"not allowed in names: %s" % bad_chars(c.new)
            elif c.new.startswith(TEMP_PREFIX):
                c.status, c.problem = u"blocked", u"name is reserved"
            elif c.new == c.current:
                c.action, c.status = u"keep", u"unchanged"
        elif c.action == u"keep":
            c.new = c.current
            c.status = u"unchanged"

    # uniqueness of the names that will exist afterwards
    final = {}
    for c in changes:
        if c.action == u"delete" or c.status == u"blocked":
            name = c.current if c.status == u"blocked" and c.action != u"delete" else None
        else:
            name = c.new
        if name is None:
            continue
        final.setdefault(name.lower(), []).append(c)
    for name, group in final.items():
        if len(group) > 1:
            for c in group:
                if c.action == u"rename" and c.status == u"ok":
                    c.status = u"blocked"
                    c.problem = u"name already used by %d other set(s)" % (len(group) - 1)
    return changes


def operations(changes):
    """Ordered operations for the valid changes, as few as possible.

    1. one ("delete", [ids], None) for every delete (one Revit call)
    2. renames straight to their final name whenever that name is free;
       a temporary name is used only to break a real swap/cycle (A<->B).
    Returns a list of (kind, set_id_or_ids, name).
    """
    ok = [c for c in changes if c.status == u"ok"]
    ops = []
    dels = [c.id for c in ok if c.action == u"delete"]
    if dels:
        ops.append((u"delete", dels, None))
    # names in use after the deletes
    current = dict((c.id, c.current) for c in changes if not (c.status == u"ok" and c.action == u"delete"))
    used = dict((n.lower(), sid) for sid, n in current.items())
    pending = [c for c in ok if c.renames]
    while pending:
        progressed = False
        for c in list(pending):
            holder = used.get(c.new.lower())
            if holder is None or holder == c.id:
                ops.append((u"rename", c.id, c.new))
                used.pop(current[c.id].lower(), None)
                current[c.id] = c.new
                used[c.new.lower()] = c.id
                pending.remove(c)
                progressed = True
        if not progressed:
            # every remaining target is held by another pending set: a cycle
            c = pending[0]
            temp = TEMP_PREFIX + c.id
            ops.append((u"rename", c.id, temp))
            used.pop(current[c.id].lower(), None)
            current[c.id] = temp
            used[temp.lower()] = c.id
    return ops


def summary(changes):
    s = {u"rename": 0, u"delete": 0, u"unchanged": 0, u"blocked": 0}
    for c in changes:
        if c.status == u"blocked":
            s[u"blocked"] += 1
        elif c.status == u"unchanged":
            s[u"unchanged"] += 1
        elif c.action == u"delete":
            s[u"delete"] += 1
        elif c.renames:
            s[u"rename"] += 1
    return s


# ---- CSV plan (opens in Excel) ------------------------------------------------
def _q(v):
    v = _u(v)
    if any(ch in v for ch in u',"\r\n') or v != v.strip():
        v = u'"' + v.replace(u'"', u'""') + u'"'
    return v


def write_plan(path, changes):
    """.xlsx (dropdowns, locked id columns) or .csv (UTF-8 with BOM), by extension."""
    rows = [(c.id, c.current, c.new, c.action, c.group, c.reason) for c in changes]
    if path.lower().endswith(".xlsx"):
        import poche_xlsx
        poche_xlsx.write_table(path, PLAN_COLUMNS, rows,
                               widths={0: 11, 1: 44, 2: 52, 3: 11, 4: 18, 5: 48},
                               dropdowns={3: list(ACTIONS)}, locked_cols={0, 1})
        return
    lines = [u",".join(PLAN_COLUMNS)]
    for r in rows:
        lines.append(u",".join(_q(x) for x in r))
    with io.open(path, "w", encoding="utf-8-sig", newline=u"") as f:
        f.write(u"\r\n".join(lines) + u"\r\n")


def _read_rows(path):
    if path.lower().endswith(".xlsx"):
        import poche_xlsx
        headers, body = poche_xlsx.read_table(path)
        return [headers] + body
    try:
        with io.open(path, "r", encoding="utf-8-sig") as f:
            text = f.read()
    except UnicodeDecodeError:
        # Excel's plain "CSV" save uses the Windows code page, not UTF-8
        with io.open(path, "r", encoding="cp1252") as f:
            text = f.read()
    return list(csv.reader(text.splitlines()))


def read_plan(path, sets_by_id):
    """Read a plan (.xlsx or .csv). sets_by_id: {id: current name in the model}.
    Returns (changes, warnings). Rows are matched by id; the model's current
    name wins over the CSV's current_name column. Sets missing from the CSV
    are kept.
    """
    rows = _read_rows(path)
    warnings = []
    if not rows:
        return [], [u"the plan file is empty"]
    head = [h.strip().lower() for h in rows[0]]
    missing = [c for c in (u"id", u"new_name", u"action") if c not in head]
    if missing:
        return [], [u"plan is missing column(s): %s" % u", ".join(missing)]
    ix = dict((h, i) for i, h in enumerate(head))

    def cell(r, k):
        i = ix.get(k)
        return _u(r[i]).strip() if i is not None and i < len(r) else u""

    seen = {}
    for n, r in enumerate(rows[1:], 2):
        if not any(x.strip() for x in r):
            continue
        sid = cell(r, u"id")
        if sid not in sets_by_id:
            warnings.append(u"row %d: set id %s is not in this model, skipped" % (n, sid or u"(blank)"))
            continue
        if sid in seen:
            warnings.append(u"row %d: set id %s appears twice, later row skipped" % (n, sid))
            continue
        current = sets_by_id[sid]
        csv_current = cell(r, u"current_name")
        if csv_current and csv_current.strip() != current.strip():
            warnings.append(u"row %d: set was renamed since the plan was made (now '%s')" % (n, current))
        action = cell(r, u"action").lower() or u"keep"
        new = cell(r, u"new_name") or current
        if action == u"keep" and new != current:
            action = u"rename"
        seen[sid] = Change(sid, current, new, action, cell(r, u"group"), cell(r, u"reason"))
    changes = [seen.get(sid) or Change(sid, name) for sid, name in sets_by_id.items()]
    changes.sort(key=lambda c: c.current.lower())
    return changes, warnings
