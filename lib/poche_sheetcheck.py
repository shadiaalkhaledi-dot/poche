# -*- coding: utf-8 -*-
"""Sheet Clash: single-run rules over sheets read from the host model and its links.

Read-only by design: this module only looks at plain data. The button script reads Revit
(never writes to it) and hands over a run:

run = {
  "run_id": "2026-12-10T1452Z", "utc": "...", "local": "...", "label": "Bid" or "",
  "models": [{"key", "name", "path", "is_host", "loaded", "has_collections",
              "collections": [names], "print_sets": {name: [uid, ...]}}],
  "sheets": [{"model", "uid", "number", "name", "placeholder", "in_list", "collection",
              "revisions": [descriptions], "titleblocks", "views", "schedules"}],
}
settings = {"roster": [...], "pattern": regex or "", "issue_labels": [...],
            "disciplines": {prefix: discipline}}

check(run, settings, labelled_runs) -> {"flags": [...], "models": {key: {...}}, "na": [rule ids]}
History rules (renumbered, reused, moved...) live in the HTML engines; they share the
fixture in tests/fixtures/sheetcheck_fixture.json and the normalization below.
"""
import re
import fnmatch

RULES = [
    # id, severity, scope, description
    (u"NUM-DUP-DISC", u"Block", u"run", u"Same number in two models of the same discipline"),
    (u"NUM-DUP-X", u"Warn", u"run", u"Same number in models of different disciplines (usually a wrong prefix)"),
    (u"NUM-DUP-IN", u"Block", u"run", u"Same number twice in one model once normalized (M42.7.60 and M42.07.60). Warn when each is in its own sheet collection"),
    (u"DISC-PREFIX", u"Warn", u"run", u"Number prefix doesn't match the model's discipline"),
    (u"MODEL-UNASSIGNED", u"Warn", u"run", u"Loaded model that matches no roster row"),
    (u"MODEL-MISSING", u"Warn", u"run", u"Roster model marked expected is missing or unloaded"),
    (u"NUM-FMT", u"Warn", u"run", u"Number doesn't match the project pattern, or has leading zeros or spaces"),
    (u"NUM-BLOCK", u"Block", u"run", u"Number outside the block allocated to its model"),
    (u"NAME-DUP", u"Warn", u"run", u"Same sheet name in two models"),
    (u"COL-NONE", u"Warn", u"run", u"Sheet in no sheet collection"),
    (u"COL-EMPTY", u"Info", u"run", u"Empty sheet collection"),
    (u"TB-NONE", u"Warn", u"run", u"No title block"),
    (u"TB-MULTI", u"Warn", u"run", u"More than one title block"),
    (u"SHEET-EMPTY", u"Info", u"run", u"No views and no schedules placed"),
    (u"PLACEHOLDER-IN-SET", u"Warn", u"run", u"Placeholder sheet inside a collection"),
    (u"LIST-HIDDEN", u"Warn", u"run", u"Appears In Sheet List is off, but the sheet is in a collection"),
    (u"LIST-HIDDEN-REV", u"Warn", u"run", u"Appears In Sheet List is off, but the sheet carries a revision (issued, yet left out of sheet lists)"),
    (u"REV-ORPHAN-ISSUE", u"Warn", u"run", u"Carries an issue revision, but wasn't in that issue's labelled run"),
    (u"PSET-MISSING", u"Warn", u"run", u"Carries an issue revision, but isn't in the print set of that name"),
]
SEVERITY = dict((r[0], r[1]) for r in RULES)
# the same in a few words, for the window and the page. The codes stay in the Excel, where the Rules tab explains them
WORDS = {
    u"NUM-DUP-DISC": u"Used twice, same discipline", u"NUM-DUP-X": u"Used twice, different disciplines",
    u"NUM-DUP-IN": u"Used twice in this model", u"DISC-PREFIX": u"Prefix of another discipline",
    u"MODEL-UNASSIGNED": u"Model not in the roster", u"MODEL-MISSING": u"Expected model not loaded",
    u"NUM-FMT": u"Number written differently", u"NUM-BLOCK": u"Outside its number block", u"NAME-DUP": u"Name used twice",
    u"COL-NONE": u"In no collection", u"COL-EMPTY": u"Empty collection", u"TB-NONE": u"No title block",
    u"TB-MULTI": u"Several title blocks", u"SHEET-EMPTY": u"Nothing on it", u"PLACEHOLDER-IN-SET": u"Placeholder in a collection",
    u"LIST-HIDDEN": u"Left out of sheet lists", u"LIST-HIDDEN-REV": u"Issued, left out of sheet lists",
    u"REV-ORPHAN-ISSUE": u"Not in that issue's run", u"PSET-MISSING": u"Not in the print set",
}
COLLECTION_RULES = (u"COL-NONE", u"COL-EMPTY", u"PLACEHOLDER-IN-SET", u"LIST-HIDDEN")

DEFAULT_DISCIPLINES = {u"A": u"Architectural", u"S": u"Structural", u"M": u"Mechanical", u"P": u"Plumbing",
                       u"FP": u"Fire Protection", u"E": u"Electrical", u"C": u"Civil", u"L": u"Landscape",
                       u"I": u"Interiors", u"G": u"General", u"T": u"Telecom"}


# ---- numbers ---------------------------------------------------------------------------------
def norm_number(raw):
    """Upper case, trimmed, inner spaces collapsed, leading zeros dropped in each number
    (M42.07.60 -> M42.7.60). Compare on this; always keep the raw value too."""
    s = re.sub(r"\s+", u" ", (raw or u"").strip().upper())
    return re.sub(r"\d+", lambda m: u"%d" % int(m.group(0)), s)


def prefix(raw):
    """Leading letters of a sheet number: 'M42.9.02' -> 'M', 'FP-101' -> 'FP'."""
    m = re.match(r"\s*([A-Za-z]+)", raw or u"")
    return m.group(1).upper() if m else u""


def discipline_of_prefix(p, disciplines=None):
    d = disciplines or DEFAULT_DISCIPLINES
    while p:
        if p in d:
            return d[p]
        p = p[:-1]
    return u""


def padding_usage(numbers):
    """Where each series is written WITHOUT a leading zero: {(letters, series so far)}.
    'M42.7.11' adds ('M', (42, 7)): the series M42.7 is written '7', so 'M42.07.60' is the odd one out."""
    plain = set()
    for raw in numbers:
        parts = re.findall(r"\d+", raw or u"")
        for i, d in enumerate(parts):
            if d == u"%d" % int(d):
                plain.add((prefix(raw), tuple(int(x) for x in parts[:i + 1])))
    return plain


def fmt_problems(raw, pattern, usage=None):
    out = []
    if raw != raw.strip() or u"  " in raw:
        out.append(u"spaces")
    if usage is not None:
        parts = re.findall(r"\d+", raw or u"")
        for i, d in enumerate(parts):
            if len(d) > 1 and d[0] == u"0" and (prefix(raw), tuple(int(x) for x in parts[:i + 1])) in usage:
                shown = u".".join(u"%d" % int(x) for x in parts[:i + 1])
                out.append(u"leading zero in '%s': the same series is written %s%s elsewhere in this model"
                           % (d, prefix(raw), shown))
    if pattern and not re.match(pattern, (raw or u"").strip()):
        out.append(u"doesn't match %s" % pattern)
    return out


# ---- working sheets (not real drawings) -------------------------------------------------------
# Patterns match the sheet NUMBER, case-insensitive, * = anything. "(no digits)" = a number without a digit
# (SMP, SMP - PROJECT, AXX.XX). Editable per project in SheetClash_Settings.xlsx, tab "Ignore sheets".
DEFAULT_IGNORE = [
    (u"Z*", u"working sheets: Z.WP, ZZZ"),
    (u"X*", u"working or superseded sheets: XXX, xED6.11"),
    (u"*XX*", u"placeholders: SK-XXX, AXX.XX"),
    (u"*ZZ*", u"placeholders"),
    (u"000*", u"placeholders: 000"),
    (u"(no digits)", u"numbers without a digit: SMP, SMP - PROJECT"),
]


def is_working(number, patterns):
    n = (number or u"").strip().upper()
    for pat in patterns:
        p = (pat or u"").strip().upper()
        if not p:
            continue
        if p == u"(NO DIGITS)":
            if not re.search(r"\d", n):
                return True
        elif fnmatch.fnmatchcase(n, p):
            return True
    return False


# ---- roster ----------------------------------------------------------------------------------
def roster_row(model, roster):
    """The row written for exactly this model, else the longest pattern that fits: '*proj_me*' also fits
    PROJ_ME_LEVEL2, which may have a row of its own."""
    texts = [(model.get(k) or u"").lower() for k in (u"name", u"path")]
    best, size = None, 0
    for row in roster or []:
        pat = (row.get(u"match") or u"").lower()
        if pat and pat.strip(u"*") in texts:
            return row
        if len(pat) > size and any(fnmatch.fnmatch(t, pat) for t in texts):
            best, size = row, len(pat)
    return best


def propose(model, sheets, disciplines=None):
    """(discipline, confidence 0..1, reason) from the model's sheet prefixes and file name."""
    pre = {}
    for s in sheets:
        p = prefix(s[u"number"])
        if p:
            pre[p] = pre.get(p, 0) + 1
    name = (model.get(u"name") or u"").upper()
    if pre:
        top, n = sorted(pre.items(), key=lambda kv: -kv[1])[0]
        d = discipline_of_prefix(top, disciplines)
        share = float(n) / sum(pre.values())
        if d:
            return d, round(share, 2), u"%d%% of sheets start with %s" % (int(share * 100), top)
    for code, d in ((u"MECH", u"Mechanical"), (u"_ME_", u"Mechanical"), (u"ELEC", u"Electrical"),
                    (u"_EL_", u"Electrical"), (u"STRU", u"Structural"), (u"_ST_", u"Structural"),
                    (u"ARCH", u"Architectural"), (u"_AR_", u"Architectural")):
        if code in name:
            return d, 0.5, u"file name contains %s" % code.strip(u"_")
    return u"", 0.0, u"no sheets and no discipline code in the file name"


# ---- the check -------------------------------------------------------------------------------
def check(run, settings, labelled_runs=None):
    roster = settings.get(u"roster", [])
    disciplines = settings.get(u"disciplines") or DEFAULT_DISCIPLINES
    pattern = settings.get(u"pattern") or u""
    labels = [l.upper() for l in settings.get(u"issue_labels", [])]
    flags = []

    def flag(rule, model=None, uid=None, msg=u"", severity=None):
        flags.append({u"rule": rule, u"severity": severity or SEVERITY[rule], u"model": model, u"uid": uid, u"msg": msg})

    # models: discipline from the roster, or proposed
    info = {}
    by_model = {}
    for s in run[u"sheets"]:
        by_model.setdefault(s[u"model"], []).append(s)
    for m in run[u"models"]:
        row = roster_row(m, roster)
        sheets = by_model.get(m[u"key"], [])
        if row:
            info[m[u"key"]] = {u"discipline": row.get(u"discipline", u""), u"owner": row.get(u"owner", u""),
                               u"blocks": row.get(u"blocks") or [], u"assigned": True,
                               u"confirmed": row.get(u"confirmed", True), u"model": m}
        else:
            d, conf, why = propose(m, sheets, disciplines)
            info[m[u"key"]] = {u"discipline": d, u"owner": u"", u"blocks": [], u"assigned": False,
                               u"confidence": conf, u"reason": why, u"model": m}
            if m.get(u"loaded", True) and sheets:
                flag(u"MODEL-UNASSIGNED", m[u"key"], None, u"proposed %s (%s)" % (d or u"unknown", why))
    seen_rows = set(id(roster_row(m, roster)) for m in run[u"models"] if m.get(u"loaded", True))
    for row in roster:
        if row.get(u"expected") and id(row) not in seen_rows:
            flag(u"MODEL-MISSING", None, None, u"%s (%s)" % (row.get(u"match"), row.get(u"discipline")))

    # numbers
    groups = {}
    for s in run[u"sheets"]:
        s[u"norm"] = norm_number(s[u"number"])
        groups.setdefault(s[u"norm"], []).append(s)
    for n, ss in groups.items():
        models = {}
        for s in ss:
            models.setdefault(s[u"model"], []).append(s)
        for mk, inside in models.items():
            if len(inside) > 1:
                # Revit takes a number once per sheet collection (a cover sheet in each package), so that only warns
                each_own = len(set(s.get(u"collection") for s in inside)) == len(inside)
                for s in inside:
                    flag(u"NUM-DUP-IN", mk, s[u"uid"], u"%s also as %s" % (s[u"number"], u", ".join(
                        o[u"number"] + (u" in %s" % (o.get(u"collection") or u"no collection") if each_own else u"")
                        for o in inside if o is not s)), u"Warn" if each_own else None)
        if len(models) > 1:
            for s in ss:
                mine = info[s[u"model"]][u"discipline"]
                others = [o for o in ss if o[u"model"] != s[u"model"]]
                same = [o for o in others if info[o[u"model"]][u"discipline"] == mine and mine]
                diff = [o for o in others if o not in same]
                if same:
                    flag(u"NUM-DUP-DISC", s[u"model"], s[u"uid"], u"%s also in %s" % (
                        s[u"number"], u", ".join(sorted(set(info[o[u"model"]][u"model"][u"name"] for o in same)))))
                if diff:
                    flag(u"NUM-DUP-X", s[u"model"], s[u"uid"], u"%s also in %s" % (
                        s[u"number"], u", ".join(sorted(set(info[o[u"model"]][u"model"][u"name"] for o in diff)))))
    # leading zeros: judged against how each MODEL writes its numbers (consultants differ: A00.8.02 vs A0.8.02)
    per_model = {}
    for s in run[u"sheets"] + [s for r in (labelled_runs or []) for s in r[u"sheets"]]:
        per_model.setdefault(s[u"model"], []).append(s[u"number"])
    usage_of = dict((k, padding_usage(v)) for k, v in per_model.items())
    for s in run[u"sheets"]:
        mi = info[s[u"model"]]
        pd = discipline_of_prefix(prefix(s[u"number"]), disciplines)
        s[u"prefix_discipline"] = pd
        if mi[u"discipline"] and pd and pd != mi[u"discipline"]:
            flag(u"DISC-PREFIX", s[u"model"], s[u"uid"], u"%s reads as %s; model is %s" % (
                s[u"number"], pd, mi[u"discipline"]))
        probs = fmt_problems(s[u"number"], pattern, usage_of.get(s[u"model"]))
        if probs:
            flag(u"NUM-FMT", s[u"model"], s[u"uid"], u"%s: %s" % (s[u"number"], u", ".join(probs)))
        if mi[u"blocks"] and not any(_in_block(s[u"norm"], b) for b in mi[u"blocks"]):
            flag(u"NUM-BLOCK", s[u"model"], s[u"uid"], u"%s outside %s" % (s[u"number"], u", ".join(mi[u"blocks"])))
        tb = s.get(u"titleblocks", 1)
        if tb == 0 and not s.get(u"placeholder"):
            flag(u"TB-NONE", s[u"model"], s[u"uid"], s[u"number"])
        elif tb > 1:
            flag(u"TB-MULTI", s[u"model"], s[u"uid"], u"%s has %d" % (s[u"number"], tb))
        if s.get(u"in_list") is False and s.get(u"revisions"):
            flag(u"LIST-HIDDEN-REV", s[u"model"], s[u"uid"], u"%s carries %s" % (s[u"number"], s[u"revisions"][-1]))
        if not s.get(u"placeholder") and not s.get(u"views") and not s.get(u"schedules"):
            flag(u"SHEET-EMPTY", s[u"model"], s[u"uid"], s[u"number"])

    # names across models
    names = {}
    for s in run[u"sheets"]:
        names.setdefault(re.sub(r"\s+", u" ", s[u"name"].strip().upper()), []).append(s)
    for ss in names.values():
        if len(set(s[u"model"] for s in ss)) > 1:
            for s in ss:
                flag(u"NAME-DUP", s[u"model"], s[u"uid"], u"“%s” in %d models" % (s[u"name"], len(set(o[u"model"] for o in ss))))

    # collections: only where the model uses them, otherwise N/A
    na = set()
    for m in run[u"models"]:
        ss = by_model.get(m[u"key"], [])
        if not m.get(u"has_collections"):
            continue
        used = set()
        for s in ss:
            c = s.get(u"collection")
            if c:
                used.add(c)
                if s.get(u"placeholder"):
                    flag(u"PLACEHOLDER-IN-SET", m[u"key"], s[u"uid"], u"%s in %s" % (s[u"number"], c))
                if s.get(u"in_list") is False:
                    flag(u"LIST-HIDDEN", m[u"key"], s[u"uid"], u"%s in %s" % (s[u"number"], c))
            elif not s.get(u"placeholder"):
                flag(u"COL-NONE", m[u"key"], s[u"uid"], s[u"number"])
        for c in m.get(u"collections", []):
            if c not in used:
                flag(u"COL-EMPTY", m[u"key"], None, c)
    if not any(m.get(u"has_collections") for m in run[u"models"]):
        na |= set(COLLECTION_RULES)

    # issue revisions: claimed issue vs the labelled run and the print set of that name.
    # A model that wasn't loaded in that run says nothing about its sheets
    in_run = dict((l.upper(), set((s[u"model"], s[u"uid"]) for s in r[u"sheets"]))
                  for r in (labelled_runs or []) for l in [r.get(u"label") or u""] if l)
    read_in = dict((l.upper(), set(m[u"key"] for m in r[u"models"] if m.get(u"loaded", True)))
                   for r in (labelled_runs or []) for l in [r.get(u"label") or u""] if l)
    for s in run[u"sheets"]:
        m = info[s[u"model"]][u"model"]
        psets = dict((k.upper(), set(v)) for k, v in (m.get(u"print_sets") or {}).items())
        for desc in s.get(u"revisions", []):
            for lab in labels:
                if not re.search(r"\b%s\b" % re.escape(lab), desc.upper()):
                    continue
                if lab in in_run and s[u"model"] in read_in[lab] and (s[u"model"], s[u"uid"]) not in in_run[lab]:
                    flag(u"REV-ORPHAN-ISSUE", s[u"model"], s[u"uid"],
                         u"%s says “%s” but wasn't in the %s run" % (s[u"number"], desc, lab.title()))
                if lab in psets and s[u"uid"] not in psets[lab]:
                    flag(u"PSET-MISSING", s[u"model"], s[u"uid"],
                         u"%s says “%s” but isn't in print set %s" % (s[u"number"], desc, lab.title()))
    if not labels:
        na |= set([u"REV-ORPHAN-ISSUE", u"PSET-MISSING"])
    return {u"flags": flags, u"models": info, u"na": sorted(na)}


def _in_block(norm, block):
    """block 'M42.9.01-M42.9.20' (inclusive, compared segment by segment) or a prefix 'M42.8.'"""
    if u"-" not in block:
        return norm.startswith(norm_number(block))
    lo, hi = [norm_number(x) for x in block.split(u"-", 1)]
    key = lambda s: [(0, int(p)) if p.isdigit() else (1, p) for p in re.split(r"(\d+)", s) if p]
    return key(lo) <= key(norm) <= key(hi)
