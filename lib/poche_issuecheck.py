# -*- coding: utf-8 -*-
"""Issue Check: what to fix before a revision goes out. Pure Python, no Revit, testable on its own.

One issue = one revision and the print set it goes out with. Five checks, each written once:
  set     sheets that carry the revision but aren't in the print set
  rev     sheets in the print set that don't show the revision as their current one
  clouds  clouds on another revision that was never issued, clouds with no tag, clouds on no sheet
  titles  views that would print a working name because Title on Sheet is empty
  number  sheet numbers used twice, here or in a link (the rule itself is Sheet Clash's: poche_sheetcheck)

How it differs from Sheet Clash > Quick Check: Quick Check looks at every sheet in every model, any day,
and keeps a history. Issue Check looks at one issue and keeps nothing.

Revit gives every cloud a revision (RevisionCloud.RevisionId; the newest one unless changed), so "a cloud
with no revision" can't exist. What does happen is a cloud left on the wrong revision, and that is checked.

run: what poche_sheetcheck_revit.read_run gives (host model first)
extra = {"revisions": [{"seq", "number", "date", "description", "issued", "visibility"}],
         "clouds": [{"id", "seq", "view", "view_id", "sheets": [sheet uids], "tagged"}],
         "views": [{"id", "name", "title", "sheet": uid, "shown": bool}]}
"""
import re

import poche_printsets as P
import poche_sheetcheck as SC
import poche_ui as ui
import poche_viewnames as V

DUP_RULES = (u"NUM-DUP-DISC", u"NUM-DUP-X", u"NUM-DUP-IN")
CHECKS = [   # key, short label for the strip, heading, what it says when nothing is found
    (u"set", u"Not in set", u"Not in the print set", u"Every sheet with this revision is in the print set."),
    (u"rev", u"Revision", u"Wrong current revision", u"Every sheet in the print set shows this revision."),
    (u"clouds", u"Clouds", u"Clouds", u"Every cloud is on the right revision, tagged and on a sheet."),
    (u"titles", u"Titles", u"Views without a title", u"No view prints a working name."),
    (u"number", u"Numbers", u"Sheet numbers used twice", u"Every sheet number in this issue is used once."),
]

MOST = 40      # rows shown per check; the rest as one line of numbers


def s_(n):
    return u"" if n == 1 else u"s"


def natural(text):
    return [(0, int(p), u"") if p.isdigit() else (1, 0, p.lower()) for p in re.split(r"(\d+)", text or u"") if p]


def rev_name(r):
    """'Rev 7 · 90% Review'. The sequence number is the fallback: with numbering per sheet there is no other."""
    head = u"Rev %s" % r[u"number"] if r.get(u"number") else u"Seq %s" % r[u"seq"]
    return u" · ".join(x for x in (head, r.get(u"description")) if x)


# ---- what is being issued ---------------------------------------------------------------------
def host_sheets(run):
    host = run[u"models"][0][u"key"]
    return [s for s in run[u"sheets"] if s[u"model"] == host and not s.get(u"placeholder")]


def carrying(sheets, seq):
    return [s for s in sheets if seq in [r[u"seq"] for r in s.get(u"revision_list") or []]]


def propose_revision(run, extra):
    """The newest revision on a sheet that isn't marked Issued; if all are issued, the newest on a sheet."""
    sheets = host_sheets(run)
    used = [r for r in sorted(extra[u"revisions"], key=lambda r: -r[u"seq"]) if carrying(sheets, r[u"seq"])]
    still_open = [r for r in used if not r.get(u"issued")]
    return (still_open or used or [None])[0]


def propose_set(run, seq):
    """The print set whose sheets match this revision's best, or None when even the best shares under half
    (Survey calls that "no print set" too). A wrong guess would bury the real problems."""
    sets = run[u"models"][0].get(u"print_sets") or {}
    best, share = P.closest(sets, [s[u"uid"] for s in carrying(host_sheets(run), seq)])
    return best if share >= 0.5 else None


def set_rows(run, seq):
    """[(set name, sheets in it, of those with this revision)], best match first."""
    want = set(s[u"uid"] for s in carrying(host_sheets(run), seq))
    rows = [(name, len(set(uids)), len(want & set(uids)))
            for name, uids in (run[u"models"][0].get(u"print_sets") or {}).items()]
    return sorted(rows, key=lambda r: (-(float(r[2]) / (len(want) + r[1] - r[2]) if r[2] else 0), natural(r[0])))


# ---- views without a title --------------------------------------------------------------------
# Names Revit makes by itself, and copies.
DEFAULT_NAMES = re.compile(r"^(section|elevation|detail|drafting|view|3d view)[\s:]*(\d+[a-z]?( - [a-z])?)?$"
                           r"|^\{|^(plan )?callout of\b|\bcopy( \d+)?$|- dependent", re.I)


def working_name(name):
    """True when a view's name wasn't written to be read on a sheet: 'Section 12', 'Callout of Level 1',
    'Level 1 Copy 1', 'CD_PK3_PLAN'."""
    n = (name or u"").strip()
    return bool(DEFAULT_NAMES.search(n) or u"_" in n or V.parse(n)[1])


# ---- the check ----------------------------------------------------------------------------------
def check(run, extra, seq, set_name, ignore=None):
    """{"issue": {...}, "found": {check key: [row]}, "notes": {check key: [text]}, "part": [check key], "total": n}
    row = {"level": "blocked"/"attention", "lead": text, "id": element id or None, "name", "why"}"""
    revs = dict((r[u"seq"], r) for r in extra[u"revisions"])
    rev = revs[seq]
    host = run[u"models"][0]
    sheets = host_sheets(run)
    by_uid = dict((s[u"uid"], s) for s in sheets)
    in_set = set(u for u in (host.get(u"print_sets") or {}).get(set_name, []) if u in by_uid)
    has_rev = set(s[u"uid"] for s in carrying(sheets, seq))
    issue = in_set | has_rev
    found = dict((c[0], []) for c in CHECKS)
    notes = dict((c[0], []) for c in CHECKS)
    part = set()                       # checks that couldn't look at everything: never called Clear
    order = lambda uids: sorted(uids, key=lambda u: natural(by_uid[u][u"number"]))

    def add(kind, level, lead, eid, name, why):
        found[kind].append({u"level": level, u"lead": lead, u"id": eid, u"name": name, u"why": why})

    def on(s):
        return s[u"number"], s[u"eid"], s[u"name"]

    # 1. with the revision, not in the set
    if set_name is None:
        notes[u"set"].append(u"Not checked: no print set was picked.")
        notes[u"rev"].append(u"Not checked: no print set was picked.")
        part.update([u"set", u"rev"])
    else:
        for u in order(has_rev - in_set):
            n, e, name = on(by_uid[u])
            add(u"set", u"blocked", n, e, name, u"Shows this revision, but won't print with the set.")

        # 2. in the set, but the title block shows another revision
        for u in order(in_set):
            s = by_uid[u]
            n, e, name = on(s)
            cur = s.get(u"current") or {}
            if u not in has_rev:
                add(u"rev", u"attention", n, e, name, u"Still at %s." % rev_name(cur) if cur else u"Has no revision at all.")
            elif cur and cur[u"seq"] > seq:
                add(u"rev", u"blocked", n, e, name, u"Already at %s, a later revision." % rev_name(cur))

    # 3. clouds: on the wrong revision, no tag, or on no sheet. One row per view and reason.
    marks_issued = any(r.get(u"issued") for r in extra[u"revisions"])
    groups, order_g, unsure = {}, [], 0
    for c in extra[u"clouds"]:
        here = [u for u in c[u"sheets"] if u in issue]
        why = []
        if c[u"seq"] == seq:
            if not c[u"sheets"]:
                why.append((u"attention", u"on a view that is on no sheet, so nobody will see %s"))
            elif not c.get(u"tagged"):
                why.append((u"attention", u"with no revision tag"))
        elif here and not (revs.get(c[u"seq"]) or {}).get(u"issued") and \
                (revs.get(c[u"seq"]) or {}).get(u"visibility") != u"Hidden":      # a hidden revision doesn't print
            if marks_issued:
                other = revs.get(c[u"seq"])
                why.append((u"blocked", u"on %s, which was never issued" % (rev_name(other) if other else u"another revision")))
            else:
                unsure += 1
        for level, text in why:
            k = (c[u"view_id"], text)
            if k not in groups:
                groups[k] = (level, c, [])
                order_g.append(k)
            groups[k][2].append(c)
    rows = []
    for k in order_g:
        level, c, cs = groups[k]
        nums = sorted(set(by_uid[u][u"number"] for x in cs for u in x[u"sheets"] if u in by_uid), key=natural)
        text = k[1]
        if u"%s" in text:
            text = text % (u"it" if len(cs) == 1 else u"them")
        rows.append((level != u"blocked", natural(nums[0]) if nums else [(2, 0, u"")], {
            u"level": level, u"lead": u", ".join(nums) or u"No sheet", u"id": cs[0][u"id"], u"name": c[u"view"],
            u"why": u"%d cloud%s %s." % (len(cs), s_(len(cs)), text)}))
    found[u"clouds"] = [r[2] for r in sorted(rows, key=lambda r: r[:2])]
    if unsure:
        part.add(u"clouds")
        notes[u"clouds"].append(u"%d cloud%s on these sheets %s on another revision. No revision in this model is marked "
                                u"Issued, so Poché can't tell old clouds from misplaced ones."
                                % (unsure, s_(unsure), u"is" if unsure == 1 else u"are"))
    vis = rev.get(u"visibility")
    if vis in (u"Hidden", u"TagVisible"):
        found[u"clouds"].insert(0, {u"level": u"blocked", u"lead": u"All", u"id": None, u"name": rev_name(rev),
                                    u"why": u"This revision's Show setting hides its clouds%s."
                                            % (u" and tags" if vis == u"Hidden" else u"")})

    # 4. no Title on Sheet: Revit prints the view's own name instead
    readable = 0
    for v in sorted([v for v in extra[u"views"] if v[u"sheet"] in issue and v.get(u"shown", True)
                     and not (v.get(u"title") or u"").strip()],
                    key=lambda v: (natural(by_uid[v[u"sheet"]][u"number"]), natural(v[u"name"]))):
        if working_name(v[u"name"]):
            add(u"titles", u"attention", by_uid[v[u"sheet"]][u"number"], v[u"id"], v[u"name"],
                u"Title on Sheet is empty, so this name prints.")
        else:
            readable += 1
    if readable:
        notes[u"titles"].append(u"%d more view%s %s an empty Title on Sheet, but the view name reads fine in print."
                                % (readable, s_(readable), u"has" if readable == 1 else u"have"))

    looked = len([v for v in extra[u"views"] if v[u"sheet"] in issue and v.get(u"shown", True)])
    notes[u"titles"].append(u"%d view%s with a printed title looked at." % (looked, s_(looked)))
    if not looked:
        part.add(u"titles")            # nothing looked at is not the same as nothing wrong

    # 5. numbers: Sheet Clash's own rule over every model, then only the numbers this issue uses.
    #    Working sheets (Z*, *XX* ...) are left out as Sheet Clash does, unless they are in this issue.
    pats = [p for p, _w in SC.DEFAULT_IGNORE] if ignore is None else ignore
    mine = lambda s: s[u"model"] == host[u"key"] and s[u"uid"] in issue
    kept = dict(run)
    kept[u"sheets"] = [dict(s) for s in run[u"sheets"] if mine(s) or not SC.is_working(s[u"number"], pats)]
    res = SC.check(kept, {}, None)
    hits = {}                          # sheet -> True when Sheet Clash calls any of its clashes a Block
    for f in res[u"flags"]:
        if f[u"rule"] in DUP_RULES:
            k = (f[u"model"], f[u"uid"])
            hits[k] = hits.get(k, False) or f[u"severity"] == u"Block"
    names = dict((m[u"key"], m[u"name"]) for m in run[u"models"])
    for s in sorted([s for s in kept[u"sheets"] if mine(s) and (s[u"model"], s[u"uid"]) in hits],
                    key=lambda s: natural(s[u"number"])):
        others = [o for o in kept[u"sheets"] if o[u"norm"] == s[u"norm"] and
                  (o[u"model"], o[u"uid"]) != (s[u"model"], s[u"uid"])]
        add(u"number", u"blocked" if hits[(s[u"model"], s[u"uid"])] else u"attention", s[u"number"], s[u"eid"], s[u"name"], u"Also %s." % u"; ".join(
            u"%s %s in %s" % (o[u"number"], o[u"name"], u"this model" if o[u"model"] == host[u"key"] else names[o[u"model"]])
            for o in others))
    away = [m[u"name"] for m in run[u"models"] if not m.get(u"loaded")]
    if away:
        part.add(u"number")
        notes[u"number"].append(u"Not loaded, so not checked: %s." % u", ".join(away))

    skipped = len(run[u"sheets"]) - len(kept[u"sheets"])
    if skipped:
        notes[u"number"].append(u"%d working sheet%s left out (Z…, XX… and numbers with no digits)." % (skipped, s_(skipped)))

    return {u"issue": {u"revision": rev, u"set": set_name, u"sheets": len(issue), u"in_set": len(in_set),
                       u"with_rev": len(has_rev), u"links": len([m for m in run[u"models"][1:] if m.get(u"loaded")])},
            u"found": found, u"notes": notes, u"part": sorted(part), u"total": sum(len(v) for v in found.values())}


# ---- the page (Poché output window) -------------------------------------------------------------
def page(res, link=None):
    """HTML for the results. link(element id, text) makes a click-to-open link; None = plain text."""
    link = link or (lambda eid, text: ui.esc(text))
    i, n = res[u"issue"], res[u"total"]
    title = u"%d thing%s to look at" % (n, s_(n)) if n else u"Nothing found"
    sub = u"%s · %s · %d sheet%s" % (rev_name(i[u"revision"]),
                                     u"print set %s" % i[u"set"] if i[u"set"] else u"no print set",
                                     i[u"sheets"], s_(i[u"sheets"]))
    out = []
    for key, short, head, clean in CHECKS:
        rows, notes = res[u"found"][key], res[u"notes"][key]
        h = [u'<div class="dt-label">%s%s</div><div class="dt-rows">' % (ui.esc(head), u" · %d" % len(rows) if rows else u"")]
        for r in rows[:MOST]:
            lead = link(r[u"id"], r[u"lead"]) if r[u"id"] else ui.esc(r[u"lead"])
            h.append(u'<div class="dt-row"><div style="width:110px;flex-shrink:0;font-weight:500">%s</div>'
                     u'<div class="dt-main"><div>%s</div><div class="dt-meta">%s</div></div>'
                     u'<div class="dt-right">%s%s</div></div>'
                     % (lead, ui.esc(r[u"name"]), ui.esc(r[u"why"]), ui.dot(r[u"level"]),
                        u"Fix" if r[u"level"] == u"blocked" else u"Look"))
        if len(rows) > MOST:
            h.append(u'<div class="dt-row"><div class="dt-main dt-meta">%d more like these: %s</div></div>' % (
                len(rows) - MOST, ui.esc(u", ".join(r[u"lead"] for r in rows[MOST:]))))
        if not rows and key not in res[u"part"]:
            h.append(u'<div class="dt-row"><div class="dt-main dt-meta">%s</div><div class="dt-right">%sClear</div></div>'
                     % (ui.esc(clean), ui.dot("ok")))
        for t in notes:
            h.append(u'<div class="dt-row"><div class="dt-main dt-meta">%s</div></div>' % ui.esc(t))
        out.append(u"".join(h) + u"</div>")
    worst = lambda rows: "blocked" if any(r[u"level"] == u"blocked" for r in rows) else "attention" if rows else None
    return u'<div class="dt-page">%s%s%s<div class="dt-foot">Click a number to open it. Nothing in the model was ' \
           u'changed. Press Issue Check again after fixing.</div></div>' % (
               ui.header(u"Issue Check", title, sub),
               ui.stats([(len(res[u"found"][c[0]]), c[1], worst(res[u"found"][c[0]])) for c in CHECKS]), u"".join(out))
