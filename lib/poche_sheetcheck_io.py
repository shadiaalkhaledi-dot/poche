# -*- coding: utf-8 -*-
"""Sheet Clash files. Pure Python (no Revit), so it can be tested on its own.

Folder (one per project, keyed by the host model):
  <Poché folder>/sheetcheck/<project>/
    runs/<run id>.json          one file per run, never changed again: the source of truth
    SheetClash_Settings.xlsx    roster, number pattern, issue labels, run labels (edit in Excel)
    SheetClash_History.xlsx     rebuilt from runs/ after every run (for people)
    SheetClash_Data.js          rebuilt from runs/ after every run (for the HTML page)
    SheetClash.html             the page: open it in a browser (reads SheetClash_Data.js beside it)

Where the Poché folder is lives in ONE place, poche_folder(), so moving Poché's files
to a shared project folder later is a one-line change.
"""
import io
import json
import os
import re

import poche_sheetcheck as SC
import poche_xlsx as X

SETTINGS = u"SheetClash_Settings.xlsx"
HISTORY = u"SheetClash_History.xlsx"
DATAJS = u"SheetClash_Data.js"
PAGE = u"SheetClash.html"
HERE = os.path.dirname(os.path.abspath(__file__))
KEEP_RUN_SHEETS = 12          # newest runs that get a worksheet of their own in the history workbook
KEEP_PLAIN_RUNS = 30          # newest runs without a label that are shown. Every labelled run is, and every run file stays

ROSTER_HEAD = [u"Match (file name or path, * wildcards)", u"Discipline", u"Owner (code, not a person)",
               u"Number blocks (e.g. M42.8.01-M42.8.99; comma separated)", u"Expected (yes/no)",
               u"Confirmed (yes/no)", u"Why it was proposed"]
SET_HEAD = [u"Setting", u"Value", u"What it does"]
LABEL_HEAD = [u"Issue label", u"What it matches"]
RUNLAB_HEAD = [u"Run id", u"Label (overrides the label given at run time)"]


# ---- where --------------------------------------------------------------------------------
def poche_folder(exchange):
    """Poché's own files. For now: the user's exchange folder. Change here to move them."""
    return exchange


def slug(text):
    t = re.sub(r"[^A-Za-z0-9 ._-]+", u" ", text or u"").strip()
    return re.sub(r"\s+", u" ", t)[:60] or u"Project"


def project_dir(exchange, project_name):
    d = os.path.join(poche_folder(exchange), u"sheetclash", slug(project_name))
    for sub in (d, os.path.join(d, u"runs")):
        if not os.path.isdir(sub):
            os.makedirs(sub)
    return d


# ---- runs -------------------------------------------------------------------------------
def save_run(folder, run):
    """Write the run once. Never overwrites: a second run in the same minute gets -2, -3."""
    base = os.path.join(folder, u"runs", run[u"run_id"])
    path, k = base + u".json", 2
    while os.path.exists(path):
        path = u"%s-%d.json" % (base, k)
        k += 1
    if k > 2:
        run[u"run_id"] = os.path.splitext(os.path.basename(path))[0]
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps(run, ensure_ascii=False, indent=1))
    return path


def load_runs(folder):
    d = os.path.join(folder, u"runs")
    runs = []
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if n.lower().endswith(u".json"):
            try:
                with io.open(os.path.join(d, n), encoding="utf-8") as f:
                    runs.append(json.loads(f.read()))
            except Exception:
                pass                    # a half-synced file: skip it this time
    runs.sort(key=lambda r: (r.get(u"utc", u""), _natural(r.get(u"run_id", u""))))
    return runs


# ---- settings ---------------------------------------------------------------------------
def _yes(v):
    return (v or u"").strip().lower() in (u"yes", u"y", u"true", u"1", u"x")


def load_settings(folder):
    path = os.path.join(folder, SETTINGS)
    st = {u"roster": [], u"pattern": u"", u"issue_labels": [], u"run_labels": {}, u"exists": False,
          u"ignore": [p for p, _w in SC.DEFAULT_IGNORE], u"has_ignore_tab": False}
    if not os.path.exists(path):
        return st
    st[u"exists"] = True
    for name, rows in X.read_tables(path):
        body = [r + [u""] * 8 for r in rows[1:] if any(c.strip() for c in r)]
        if name == u"Roster":
            for r in body:
                st[u"roster"].append({u"match": r[0].strip(), u"discipline": r[1].strip(), u"owner": r[2].strip(),
                                     u"blocks": [b.strip() for b in r[3].split(u",") if b.strip()],
                                     u"expected": _yes(r[4]), u"confirmed": _yes(r[5])})
        elif name == u"Settings":
            for r in body:
                if r[0].strip().lower() == u"number pattern":
                    st[u"pattern"] = r[1].strip()
        elif name == u"Issue labels":
            st[u"issue_labels"] = [r[0].strip() for r in body if r[0].strip()]
        elif name == u"Ignore sheets":
            st[u"ignore"] = [r[0].strip() for r in body if r[0].strip()]
            st[u"has_ignore_tab"] = True
        elif name == u"Run labels":
            st[u"run_labels"] = dict((r[0].strip(), r[1].strip()) for r in body if r[0].strip())
    return st


def write_settings(folder, st, proposals=()):
    """Write the settings workbook. proposals: [(match, discipline, why)] for models not in the roster;
    they're added unconfirmed so the person can check them in Excel."""
    roster = [[r[u"match"], r[u"discipline"], r.get(u"owner", u""), u", ".join(r.get(u"blocks", [])),
               u"yes" if r.get(u"expected") else u"no", u"yes" if r.get(u"confirmed") else u"no",
               r.get(u"why", u"")] for r in st[u"roster"]]
    have = set(r[0].lower() for r in roster)
    for match, disc, why in proposals:
        if match.lower() not in have:
            roster.append([match, disc, u"", u"", u"yes", u"no", why])
    labels = st[u"issue_labels"] or [u"Bid"] + [u"Add %d" % i for i in range(1, 6)] + [u"IFC"]
    tables = [
        {u"name": u"Roster", u"headers": ROSTER_HEAD, u"rows": roster, u"widths": [34, 16, 18, 34, 12, 12, 40],
         u"dropdowns": {4: [u"yes", u"no"], 5: [u"yes", u"no"]}},
        {u"name": u"Settings", u"headers": SET_HEAD, u"widths": [20, 40, 60],
         u"rows": [[u"Number pattern", st[u"pattern"],
                    u"Optional regular expression every sheet number should match, e.g. ^M\\d+\\.\\d{1,2}\\.\\d{2}$"]]},
        {u"name": u"Issue labels", u"headers": LABEL_HEAD, u"widths": [20, 60],
         u"rows": [[l, u"Runs tagged with it, revisions whose description contains it, print sets with that name"]
                   for l in labels]},
        {u"name": u"Ignore sheets", u"headers": [u"Sheet number pattern (* = anything)", u"What it skips"],
         u"widths": [32, 60],
         u"rows": [[p_, dict(SC.DEFAULT_IGNORE).get(p_, u"")] for p_ in st.get(u"ignore") or
                   [p_ for p_, _w in SC.DEFAULT_IGNORE]]},
        {u"name": u"Run labels", u"headers": RUNLAB_HEAD, u"widths": [24, 40],
         u"rows": [[k, v] for k, v in sorted(st[u"run_labels"].items())]},
    ]
    return _write_safely(os.path.join(folder, SETTINGS), tables)


def _write_safely(path, tables):
    """Write next to the target, then swap. If the target is open in Excel (locked), keep the new
    copy beside it and say so: nothing is lost, the runs folder stays the source of truth."""
    tmp = path + u".tmp"
    for t in tables:
        if isinstance(t.get(u"widths"), list):
            t[u"widths"] = dict(enumerate(t[u"widths"]))
    X.write_tables(tmp, tables)
    try:
        if os.path.exists(path):
            os.remove(path)
        os.rename(tmp, path)
        return path, False
    except Exception:
        alt = path[:-5] + u" new copy.xlsx"
        try:
            if os.path.exists(alt):
                os.remove(alt)
            os.rename(tmp, alt)
        except Exception:
            alt = tmp
        return alt, True


# ---- history workbook and the page's data -------------------------------------------------
def label_of(run, st):
    return st[u"run_labels"].get(run[u"run_id"]) or run.get(u"label") or u""


def shown(runs, st):
    """The runs the workbook and the page show: every labelled one and the newest others. A project of 900 sheets adds
    half a megabyte to the page with each run, so all of them would make each check slower than the one before."""
    plain = [r for r in runs if not label_of(r, st)]
    left_out = set(id(r) for r in plain[:-KEEP_PLAIN_RUNS])
    return [r for r in runs if id(r) not in left_out]


def evaluate(runs, st):
    """Check every run against the runs labelled before it. Returns [(run, result)]."""
    out = []
    pats = st.get(u"ignore")
    if pats is None:
        pats = [p_ for p_, _w in SC.DEFAULT_IGNORE]
    for r in runs:
        # working sheets (Z.WP, XXX, SMP ...) are kept in the run file but not checked or shown
        keep, skip = [], []
        for s_ in r[u"sheets"]:
            (skip if SC.is_working(s_[u"number"], pats) else keep).append(s_)
        r[u"sheets"], r[u"ignored"] = keep, [[s_[u"model"], s_[u"number"]] for s_ in skip]
    for i, r in enumerate(runs):
        r[u"label"] = label_of(r, st)
        before = [p for p in runs[:i] if p.get(u"label")]
        out.append((r, SC.check(r, st, before)))
    return out


def history_tables(evaluated, st):
    runs_rows, model_rows, disc_rows = [], [], []
    for r, res in evaluated:
        sev = dict((s, len([f for f in res[u"flags"] if f[u"severity"] == s])) for s in (u"Block", u"Warn", u"Info"))
        loaded = [m for m in r[u"models"] if m.get(u"loaded", True)]
        runs_rows.append([r[u"run_id"], r[u"local"][:16].replace(u"T", u" "), r[u"label"], r.get(u"revit", u""),
                          u"%d" % len(loaded), u"%d" % (len(r[u"models"]) - len(loaded)), u"%d" % len(r[u"sheets"]),
                          u"%d" % sev[u"Block"], u"%d" % sev[u"Warn"], u"%d" % sev[u"Info"]])
        per_disc = {}
        for m in r[u"models"]:
            mi = res[u"models"][m[u"key"]]
            n = len([s for s in r[u"sheets"] if s[u"model"] == m[u"key"]])
            model_rows.append([r[u"run_id"], mi[u"discipline"] or u"Unassigned", m[u"name"],
                               mi.get(u"owner", u""), u"host" if m.get(u"is_host") else u"link",
                               u"yes" if m.get(u"loaded", True) else u"no", m.get(u"modified", u""), u"%d" % n,
                               m.get(u"path", u"")])
            d = per_disc.setdefault(mi[u"discipline"] or u"Unassigned", [0, 0, 0, 0, 0])
            d[0] += 1
            d[1] += 0 if m.get(u"loaded", True) else 1
            d[2] += n
        for f in res[u"flags"]:
            if f[u"model"] in res[u"models"]:
                d = per_disc.setdefault(res[u"models"][f[u"model"]][u"discipline"] or u"Unassigned", [0, 0, 0, 0, 0])
                d[3 if f[u"severity"] == u"Block" else 4] += 1
        for k, d in sorted(per_disc.items()):
            disc_rows.append([r[u"run_id"], k, u"%d" % d[0], u"%d" % d[1], u"%d" % d[2], u"%d" % d[3], u"%d" % d[4]])
    tables = [
        {u"name": u"Runs", u"headers": [u"Run", u"Local time", u"Label", u"Revit", u"Models loaded",
                                      u"Models not loaded", u"Sheets", u"Block", u"Warn", u"Info"], u"rows": runs_rows,
         u"widths": [20, 17, 12, 8, 8, 8, 8, 7, 7, 7]},
        {u"name": u"Models", u"headers": [u"Run", u"Discipline", u"Model", u"Owner", u"Host or link", u"Loaded",
                                        u"File modified", u"Sheets", u"Path"], u"rows": model_rows,
         u"widths": [20, 16, 34, 12, 8, 8, 17, 8, 60]},
        {u"name": u"Disciplines", u"headers": [u"Run", u"Discipline", u"Models", u"Not loaded", u"Sheets",
                                             u"Block", u"Warn"], u"rows": disc_rows, u"widths": [20, 18, 8, 10, 8, 7, 7]},
        {u"name": u"Roster", u"headers": ROSTER_HEAD[:6], u"widths": [34, 16, 18, 34, 12, 12],
         u"rows": [[x[u"match"], x[u"discipline"], x.get(u"owner", u""), u", ".join(x.get(u"blocks", [])),
                    u"yes" if x.get(u"expected") else u"no", u"yes" if x.get(u"confirmed") else u"no"]
                   for x in st[u"roster"]]},
        {u"name": u"Rules", u"headers": [u"Rule", u"Severity", u"Scope", u"What it flags"],
         u"rows": [list(r) for r in SC.RULES], u"widths": [20, 9, 7, 80]},
    ]
    used = set(t[u"name"] for t in tables)
    for r, res in list(reversed(evaluated))[:KEEP_RUN_SHEETS]:
        fl = {}
        for f in res[u"flags"]:
            fl.setdefault((f[u"model"], f[u"uid"]), []).append(f[u"rule"])
        names = dict((m[u"key"], m[u"name"]) for m in r[u"models"])
        rows = []
        for s in sorted(r[u"sheets"], key=lambda s: (res[u"models"][s[u"model"]][u"discipline"], names[s[u"model"]],
                                                    _natural(s[u"number"]))):
            mi = res[u"models"][s[u"model"]]
            cur = s.get(u"current") or {}
            rows.append([mi[u"discipline"] or u"Unassigned", names[s[u"model"]], s[u"number"], SC.norm_number(s[u"number"]),
                         s[u"name"], s.get(u"collection") or u"", cur.get(u"number", u""), cur.get(u"date", u""),
                         cur.get(u"description", u""), u"; ".join(sorted(set(fl.get((s[u"model"], s[u"uid"]), [])))),
                         u"yes" if s.get(u"placeholder") else u"", u"%d" % s.get(u"titleblocks", 0),
                         u"%d" % s.get(u"views", 0), u"%d" % s.get(u"schedules", 0), s[u"uid"]])
        name = X.safe_sheet_name(u"R %s %s" % (r[u"run_id"][:15], r[u"label"]), used)
        used.add(name)
        tables.append({u"name": name, u"rows": rows,
                       u"headers": [u"Discipline", u"Model", u"Number", u"Number (normalized)", u"Name", u"Collection",
                                    u"Rev", u"Rev date", u"Rev description", u"Flags", u"Placeholder",
                                    u"Title blocks", u"Views", u"Schedules", u"UniqueId"],
                       u"widths": [14, 28, 12, 12, 46, 20, 6, 11, 24, 30, 9, 7, 7, 7, 40]})
    return tables


def write_history(folder, evaluated, st):
    return _write_safely(os.path.join(folder, HISTORY), history_tables(evaluated, st))


def write_data_js(folder, evaluated, st):
    """window.SHEETCLASH = {...}: the HTML page loads this with a <script> tag (works from disk)."""
    data = {u"rules": [list(r) for r in SC.RULES], u"words": SC.WORDS, u"settings": {k: st[k] for k in (u"pattern", u"issue_labels")},
            u"runs": [dict(r, result={u"flags": res[u"flags"], u"na": res[u"na"],
                                      u"models": dict((k, {u"discipline": v[u"discipline"], u"owner": v.get(u"owner", u""),
                                                           u"assigned": v[u"assigned"]})
                                                      for k, v in res[u"models"].items())})
                      for r, res in evaluated]}
    path = os.path.join(folder, DATAJS)
    with io.open(path + u".tmp", "w", encoding="utf-8") as f:
        f.write(u"window.SHEETCLASH = " + json.dumps(data, ensure_ascii=False) + u";\n")
    if os.path.exists(path):
        os.remove(path)
    os.rename(path + u".tmp", path)
    write_page(folder)
    return path


def write_page(folder):
    """SheetClash.html beside the data: lib/sheetclash/page.html with engines.js inlined (one file, works from disk)."""
    d = os.path.join(HERE, u"sheetclash")
    with io.open(os.path.join(d, u"page.html"), encoding="utf-8") as f:
        page = f.read()
    with io.open(os.path.join(d, u"engines.js"), encoding="utf-8") as f:
        page = page.replace(u"/*ENGINES*/", f.read())
    path = os.path.join(folder, PAGE)
    with io.open(path + u".tmp", "w", encoding="utf-8") as f:
        f.write(page)
    if os.path.exists(path):
        os.remove(path)
    os.rename(path + u".tmp", path)
    return path


def _natural(s):
    return [(0, int(p), u"") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", s or u"") if p]
