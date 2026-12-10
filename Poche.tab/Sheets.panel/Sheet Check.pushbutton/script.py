# -*- coding: utf-8 -*-
"""Sheets > Sheet Check.  READ ONLY: never opens a transaction, never changes the model.

Reads every sheet in the host model and every loaded Revit link, checks them (same number
in two models of one discipline, sheets outside collections, issue revisions that don't
match the issued set, ...), saves the run to the project's Sheet Check folder and shows
the result grouped Discipline > Model > Sheet. Each run is kept, so later runs and the
HTML page can show what changed between issues.
"""
__title__ = "Sheet\nCheck"
__doc__ = (u"Checks the sheets in this model AND its linked models: the same number in two models of one "
           u"discipline, sheets outside collections, sheets that claim an issue they weren't in, and more. "
           u"Every run is saved, so you can see what changed since the last issue.\n\n"
           u"Use when: before an issue, after links are updated, or any time during the project.\n"
           u"Changes in the model: nothing. Read only. Writes a run file, the history Excel and the page "
           u"data to your Poché folder.")

import os

from pyrevit import revit, DB, script
import poche_ui as ui
import poche_dialogs as D
import poche_sheetcheck as SC
import poche_sheetcheck_io as IO
import poche_sheetcheck_revit as RV

SEC = "sheets"
doc = revit.doc
out = script.get_output()
accent = ui.setup(out, u"Poché · Sheet Check", SEC, width=1000)


def note(title, msg, detail=None):
    D.notice(title, msg, detail=detail, eyebrow=u"Sheet Check", section=SEC)


# ---- where: one folder per project (named after the host's central model, not the local copy) ----
host_path = RV.model_path(doc)
project = os.path.splitext(os.path.basename(host_path.replace(u"cloud:", u"")))[0] or doc.Title
folder = IO.project_dir(ui.exchange_dir(__file__), project)
st = IO.load_settings(folder)

# ---- 1. label: the date by default; the person running it can tag an issue ----------------------
labels = st[u"issue_labels"] or [u"Bid"] + [u"Add %d" % i for i in range(1, 6)] + [u"IFC"]
label = D.ask_text(u"Label this run?", u"Label (leave empty to keep just the date)", default=u"",
                   button=u"Run the check", allow_empty=True, chips=[(u"Issues", labels)],
                   message=u"Tag it when this run matches an issue (Bid, Add 1 ...). Later runs compare against "
                           u"the last tagged run. You can change a label later in SheetCheck_Settings.xlsx.",
                   eyebrow=u"Sheet Check", section=SEC)
if label is None:
    script.exit()

# ---- 2. read (no transaction anywhere) ------------------------------------------------------------
run = RV.read_run(doc, label=label.strip(), revit_version=doc.Application.VersionNumber)

# ---- 3. roster: propose a discipline for models the roster doesn't know ---------------------------
by_model = {}
for s in run[u"sheets"]:
    by_model.setdefault(s[u"model"], []).append(s)
new = []
for m in run[u"models"]:
    if m.get(u"loaded") and SC.roster_row(m, st[u"roster"]) is None:
        d, conf, why = SC.propose(m, by_model.get(m[u"key"], []))
        new.append((m, d, conf, why))
if new:
    rows = [(m[u"key"], (d or u"?"), m[u"name"], u"%d%% · %s" % (int(conf * 100), why)) for m, d, conf, why in new]
    picked = D.pick(rows, u"Disciplines for %d new model%s" % (len(new), u"" if len(new) == 1 else u"s"),
                    multiselect=True, preselect=set(r[0] for r in rows if r[1] != u"?"),
                    button=u"Add the ticked ones", noun=u"models", lead_width=120,
                    message=u"Proposed from each model's sheet numbers and file name. Ticked ones join the roster "
                            u"as confirmed; the rest are checked under the proposal and flagged as unassigned. "
                            u"Edit disciplines, owners and number blocks in SheetCheck_Settings.xlsx.",
                    eyebrow=u"Sheet Check", section=SEC)
    picked = set(picked or [])
    for m, d, conf, why in new:
        st[u"roster"].append({u"match": u"*%s*" % m[u"name"].lower(), u"discipline": d, u"owner": u"",
                              u"blocks": [], u"expected": True, u"confirmed": m[u"key"] in picked, u"why": why}
                             if m[u"key"] in picked else
                             {u"match": u"", u"discipline": d, u"why": why, u"skip": True})
    st[u"roster"] = [r for r in st[u"roster"] if not r.get(u"skip")]
    unconfirmed = [(u"*%s*" % m[u"name"].lower(), d, why) for m, d, conf, why in new if m[u"key"] not in picked]
else:
    unconfirmed = []
if new or not st[u"exists"]:
    IO.write_settings(folder, st, proposals=unconfirmed)
    st = IO.load_settings(folder)

# ---- 4. save, re-check every run, rebuild the workbook and the page data -------------------------
IO.save_run(folder, run)
runs = IO.load_runs(folder)
ev = IO.evaluate(runs, st)
latest, res = ev[-1]
hist_path, locked = IO.write_history(folder, ev, st)
IO.write_data_js(folder, ev, st)

# ---- 5. show it: Discipline > Model > Sheet -------------------------------------------------------
flags_by_sheet = {}
for f in res[u"flags"]:
    flags_by_sheet.setdefault((f[u"model"], f[u"uid"]), []).append(f)
sev_rank = {u"Block": 0, u"Warn": 1, u"Info": 2}
dot = {u"Block": "blocked", u"Warn": "attention", u"Info": "none"}
count = lambda fl, s: len([f for f in fl if f[u"severity"] == s])

discs = {}
for m in latest[u"models"]:
    mi = res[u"models"][m[u"key"]]
    discs.setdefault(mi[u"discipline"] or u"Unassigned", []).append(m)
host_key = latest[u"models"][0][u"key"]

blocks = []
for disc in sorted(discs, key=lambda d: (d == u"Unassigned", d)):
    ms = discs[disc]
    dflags = [f for f in res[u"flags"] if f[u"model"] in set(m[u"key"] for m in ms)]
    nsheets = len([s for s in latest[u"sheets"] if s[u"model"] in set(m[u"key"] for m in ms)])
    head = u"%s · %d model%s · %d sheets · %d Block · %d Warn" % (
        disc, len(ms), u"" if len(ms) == 1 else u"s", nsheets, count(dflags, u"Block"), count(dflags, u"Warn"))
    rows = []
    for m in sorted(ms, key=lambda m: (not m.get(u"is_host"), m[u"name"].lower())):
        mi = res[u"models"][m[u"key"]]
        ss = sorted([s for s in latest[u"sheets"] if s[u"model"] == m[u"key"]], key=lambda s: IO._natural(s[u"number"]))
        mflags = [f for f in res[u"flags"] if f[u"model"] == m[u"key"]]
        state = (u"not loaded" if not m.get(u"loaded") else
                 u"%d sheets · %d Block · %d Warn" % (len(ss), count(mflags, u"Block"), count(mflags, u"Warn")))
        who = u"host" if m.get(u"is_host") else u"link"
        if not mi[u"assigned"]:
            who += u" · not in the roster (proposed %s)" % (mi[u"discipline"] or u"?")
        elif not mi.get(u"confirmed", True):
            who += u" · %s, proposed, not yet confirmed in the settings" % mi[u"discipline"]
        mlevel = [f for f in mflags if f[u"uid"] is None and f[u"rule"] != u"MODEL-UNASSIGNED"]
        if mlevel:
            who += u" · " + u"; ".join(u"%s: %s" % (f[u"rule"], f[u"msg"]) for f in mlevel)
        rows.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main"><div class="dt-title">'
                    u'<b>%s</b></div><div class="dt-meta">%s · %s</div></div><div class="dt-right">%s</div></div>'
                    % (ui.glyph("inventory", accent), ui.esc(m[u"name"]), ui.esc(who), ui.esc(state),
                       ui.dot("blocked" if count(mflags, u"Block") else "attention" if mflags else "ok")))
        flagged = [s for s in ss if (m[u"key"], s[u"uid"]) in flags_by_sheet]
        for s in sorted(flagged, key=lambda s: (min(sev_rank[f[u"severity"]] for f in flags_by_sheet[(m[u"key"], s[u"uid"])]),
                                                IO._natural(s[u"number"]))):
            fl = sorted(flags_by_sheet[(m[u"key"], s[u"uid"])], key=lambda f: sev_rank[f[u"severity"]])
            num = out.linkify(DB.ElementId(int(s[u"eid"])), s[u"number"]) if m[u"key"] == host_key else ui.esc(s[u"number"])
            meta = u" · ".join(u"%s %s: %s" % (f[u"severity"], f[u"rule"], f[u"msg"]) for f in fl)
            rows.append(u'<div class="dt-row" style="padding-left:44px"><div class="dt-main"><div class="dt-title">%s  %s'
                        u'</div><div class="dt-meta">%s</div></div><div class="dt-right">%s</div></div>'
                        % (num, ui.esc(s[u"name"]), ui.esc(meta), ui.dot(dot[fl[0][u"severity"]])))
        if m.get(u"loaded") and len(ss) > len(flagged):
            rows.append(u'<div class="dt-row" style="padding-left:44px"><div class="dt-meta">%d other sheet%s: no flags'
                        u'</div></div>' % (len(ss) - len(flagged), u"" if len(ss) - len(flagged) == 1 else u"s"))
    blocks.append(u'<div class="dt-label">%s</div><div class="dt-rows">%s</div>' % (ui.esc(head), u"".join(rows)))

general = [f for f in res[u"flags"] if f[u"model"] is None]
if general:
    blocks.insert(0, u'<div class="dt-label">Models</div><div class="dt-rows">%s</div>' % u"".join(
        u'<div class="dt-row"><div class="dt-main"><div class="dt-title">%s</div><div class="dt-meta">%s</div></div>'
        u'<div class="dt-right">%s</div></div>' % (ui.esc(f[u"rule"]), ui.esc(f[u"msg"]), ui.dot(dot[f[u"severity"]]))
        for f in general))
na = (u"Not checked: %s (no sheet collections in these models)." % u", ".join(res[u"na"])) if res[u"na"] else u""
loaded = [m for m in latest[u"models"] if m.get(u"loaded")]
sub = u"Run %s%s · %d models read in %ss · nothing in the model was changed." % (
    latest[u"local"][:16].replace(u"T", u" "), (u" · " + latest[u"label"]) if latest[u"label"] else u"",
    len(loaded), latest.get(u"seconds", u"?"))
out.print_html(u'<div class="dt-page">%s%s%s%s<p class="dt-meta">%s</p><p class="dt-meta">Saved to %s</p>%s</div>' % (
    ui.header(u"Sheets", u"Sheet Check", sub),
    ui.stats([(count(res[u"flags"], u"Block"), u"Block", "blocked" if count(res[u"flags"], u"Block") else None),
              (count(res[u"flags"], u"Warn"), u"Warn", "attention" if count(res[u"flags"], u"Warn") else None),
              (len(latest[u"sheets"]), u"Sheets", None), (len(runs), u"Runs kept", None)]),
    u"".join(blocks), u"", ui.esc(na), ui.esc(folder),
    ui.footer([u"ViewSheet", u"RevitLinkInstance.GetLinkDocument", u"SheetCollection", u"ViewSheetSet"])))

# ---- 6. next ---------------------------------------------------------------------------------------
msg = u"%d Block · %d Warn across %d sheets in %d models." % (
    count(res[u"flags"], u"Block"), count(res[u"flags"], u"Warn"), len(latest[u"sheets"]), len(loaded))
if locked:
    msg += u" The history workbook was open, so the new one is saved beside it as '... new copy.xlsx'."
nxt = D.choose(u"Sheet Check saved", [
    (u"xlsx", u"Open the history in Excel", os.path.basename(hist_path)),
    (u"settings", u"Open the settings", u"Roster, number pattern, issue labels, run labels"),
    (u"folder", u"Open the folder", folder),
    (u"close", u"Done", u"The results stay in the Poché window"),
], message=msg, eyebrow=u"Sheet Check", section=SEC, width=560)
target = {u"xlsx": hist_path, u"settings": os.path.join(folder, IO.SETTINGS), u"folder": folder}.get(nxt)
if target:
    os.startfile(target)
