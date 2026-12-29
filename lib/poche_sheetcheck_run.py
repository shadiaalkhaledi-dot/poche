# -*- coding: utf-8 -*-
"""Sheet Clash, shared by both buttons.  READ ONLY: never opens a transaction.

main(quick=True)   Quick Check: one click, no questions. Shows numbers used twice across models
                   and sheets outside collections first, everything else as counts. Still saves the run.
main(quick=False)  Check and Label Run: asks for a label (Bid, Add 1 ...), confirms disciplines for new
                   models, shows every flag, then offers to open the history, settings or folder.
"""
import os

from pyrevit import revit, script
import poche_ui as ui
import poche_dialogs as D
import poche_sheetcheck as SC
import poche_sheetcheck_io as IO
import poche_sheetcheck_revit as RV

SEC = "sheets"
DUP_RULES = (u"NUM-DUP-DISC", u"NUM-DUP-X", u"NUM-DUP-IN")
COL_RULES = (u"COL-NONE",)


def main(quick=True, script_file=None):
    doc = revit.doc
    out = script.get_output()
    accent = ui.setup(out, u"Poché · Sheet Clash", SEC, width=1000)
    _run(doc, out, accent, quick, script_file or __file__)


def note(title, msg, detail=None):
    D.notice(title, msg, detail=detail, eyebrow=u"Sheet Clash", section=SEC)


def _run(doc, out, accent, quick, script_file):
    # ---- where: one folder per project (named after the host's central model, not the local copy) ----
    if doc.IsFamilyDocument:
        note(u"Open a project first", u"Sheet Clash reads the sheets of a project and its links. This is a family.")
        return
    host_path = RV.model_path(doc)
    project = RV.host_name(doc, host_path)
    exchange = ui.exchange_dir(script_file)
    if host_path.startswith(u"cloud:"):
        old_dir = os.path.join(IO.poche_folder(exchange), u"sheetclash", IO.slug(host_path[len(u"cloud:"):]))
        new_dir = os.path.join(IO.poche_folder(exchange), u"sheetclash", IO.slug(project))
        if os.path.isdir(old_dir) and not os.path.exists(new_dir):
            try:
                os.rename(old_dir, new_dir)      # first runs went to a folder named by the cloud ID
            except Exception:
                pass
    folder = IO.project_dir(exchange, project)
    try:
        st = IO.load_settings(folder)
    except Exception as e:                       # open in Excel, or damaged
        note(u"The settings can't be read", u"Close %s if it's open in Excel, then run this again. Nothing was "
             u"checked or saved." % IO.SETTINGS, detail=u"%s\n%s" % (os.path.join(folder, IO.SETTINGS), e))
        return
    renamed = False
    for r in st[u"roster"]:                      # written when the open model still went by its local copy's name
        if doc.Title != project and r[u"match"].lower() == u"*%s*" % doc.Title.lower():
            r[u"match"], renamed = project.lower(), True

    # ---- 1. label: the date by default; the person running it can tag an issue ----------------------
    labels = st[u"issue_labels"] or [u"Bid"] + [u"Add %d" % i for i in range(1, 6)] + [u"IFC"]
    label = u"" if quick else D.ask_text(u"Label this run?", u"Label (leave empty to keep just the date)", default=u"",
                       button=u"Run the check", allow_empty=True, chips=[(u"Issues", labels)],
                       message=u"Tag it when this run matches an issue (Bid, Add 1 ...). Later runs compare against "
                               u"the last tagged run. You can change a label later in SheetClash_Settings.xlsx.",
                       eyebrow=u"Sheet Clash", section=SEC)
    if label is None:
        return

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
    if new and quick:
        # no questions: proposals go into the settings unconfirmed, the check uses them
        unconfirmed = [(m[u"name"].lower(), d, why) for m, d, conf, why in new]
    elif new:
        rows = [(m[u"key"], (d or u"?"), m[u"name"], u"%d%% · %s" % (int(conf * 100), why)) for m, d, conf, why in new]
        picked = D.pick(rows, u"Disciplines for %d new model%s" % (len(new), u"" if len(new) == 1 else u"s"),
                        multiselect=True, preselect=set(r[0] for r in rows if r[1] != u"?"),
                        button=u"Add the ticked ones", noun=u"models", lead_width=120,
                        message=u"Proposed from each model's sheet numbers and file name. Ticked ones join the roster "
                                u"as confirmed; the rest are checked under the proposal and flagged as unassigned. "
                                u"Edit disciplines, owners and number blocks in SheetClash_Settings.xlsx.",
                        eyebrow=u"Sheet Clash", section=SEC)
        picked = set(picked or [])
        for m, d, conf, why in new:
            if m[u"key"] in picked:
                st[u"roster"].append({u"match": m[u"name"].lower(), u"discipline": d, u"owner": u"",
                                      u"blocks": [], u"expected": True, u"confirmed": True, u"why": why})
        unconfirmed = [(m[u"name"].lower(), d, why) for m, d, conf, why in new if m[u"key"] not in picked]
    else:
        unconfirmed = []
    settings_locked = False
    if new or renamed or not st[u"exists"] or not st.get(u"has_ignore_tab"):
        _path, settings_locked = IO.write_settings(folder, st, proposals=unconfirmed)
        if settings_locked:                      # open in Excel: this run still uses what was just picked
            st[u"roster"] += [{u"match": n, u"discipline": d, u"owner": u"", u"blocks": [], u"expected": True,
                               u"confirmed": False} for n, d, _why in unconfirmed]
            st[u"issue_labels"] = st[u"issue_labels"] or labels
        else:
            st = IO.load_settings(folder)

    # ---- 4. save, re-check every run, rebuild the workbook and the page data -------------------------
    IO.save_run(folder, run)
    runs = IO.load_runs(folder)
    ev = IO.evaluate(IO.shown(runs, st), st)
    latest, res = ev[-1]
    hist_path, locked = IO.write_history(folder, ev, st)
    IO.write_data_js(folder, ev, st)

    if quick:
        _quick_view(out, accent, folder, latest, res, runs, locked)
        if settings_locked:
            _say_settings_locked()
        _offer_schedule(doc, folder)
        return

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
                who += u" · " + u"; ".join(_words(f) for f in mlevel)
            rows.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main"><div class="dt-title">'
                        u'<b>%s</b></div><div class="dt-meta">%s · %s</div></div><div class="dt-right">%s</div></div>'
                        % (ui.glyph("inventory", accent), ui.esc(m[u"name"]), ui.esc(who), ui.esc(state),
                           ui.dot("blocked" if count(mflags, u"Block") else "attention" if mflags else "ok")))
            flagged = [s for s in ss if (m[u"key"], s[u"uid"]) in flags_by_sheet]
            for s in sorted(flagged, key=lambda s: (min(sev_rank[f[u"severity"]] for f in flags_by_sheet[(m[u"key"], s[u"uid"])]),
                                                    IO._natural(s[u"number"]))):
                fl = sorted(flags_by_sheet[(m[u"key"], s[u"uid"])], key=lambda f: sev_rank[f[u"severity"]])
                num = out.linkify(doc.GetElement(s[u"uid"]).Id, s[u"number"]) if m[u"key"] == host_key else ui.esc(s[u"number"])
                meta = u" · ".join(f[u"severity"] + u": " + _words(f, s[u"number"]) for f in fl)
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
            u'<div class="dt-right">%s</div></div>' % (ui.esc(SC.WORDS[f[u"rule"]]), ui.esc(f[u"msg"]), ui.dot(dot[f[u"severity"]]))
            for f in general))
    na = (u"Not checked: %s (no sheet collections in these models)." % u", ".join(SC.WORDS[r] for r in res[u"na"])) if res[u"na"] else u""
    loaded = [m for m in latest[u"models"] if m.get(u"loaded")]
    sub = u"Run %s%s · %d models read in %ss · nothing in the model was changed." % (
        latest[u"local"][:16].replace(u"T", u" "), (u" · " + latest[u"label"]) if latest[u"label"] else u"",
        len(loaded), latest.get(u"seconds", u"?"))
    out.print_html(u'<div class="dt-page">%s%s%s%s<p class="dt-meta">%s</p><p class="dt-meta">Saved to %s</p>%s</div>' % (
        ui.header(u"Sheets", u"Sheet Clash", sub),
        ui.stats([(count(res[u"flags"], u"Block"), u"Block", "blocked" if count(res[u"flags"], u"Block") else None),
                  (count(res[u"flags"], u"Warn"), u"Warn", "attention" if count(res[u"flags"], u"Warn") else None),
                  (len(latest[u"sheets"]), u"Sheets", None), (len(runs), u"Runs kept", None)]),
        u"".join(blocks), u"", ui.esc(na), ui.esc(folder),
        ui.footer([u"ViewSheet", u"RevitLinkInstance.GetLinkDocument", u"SheetCollection", u"ViewSheetSet"])))

    if settings_locked:
        _say_settings_locked()
    # ---- 6. next ---------------------------------------------------------------------------------------
    msg = u"%d Block · %d Warn across %d sheets in %d models." % (
        count(res[u"flags"], u"Block"), count(res[u"flags"], u"Warn"), len(latest[u"sheets"]), len(loaded))
    if locked:
        msg += u" The history workbook was open, so the new one is saved beside it as '... new copy.xlsx'."
    nxt = D.choose(u"Sheet Clash saved", [
        (u"page", u"Open the Sheet Clash page", u"Today, since the last issue, timeline, trend, compare runs"),
        (u"xlsx", u"Open the history in Excel", os.path.basename(hist_path)),
        (u"settings", u"Open the settings", u"Roster, number pattern, issue labels, run labels"),
        (u"folder", u"Open the folder", folder),
        (u"close", u"Done", u"The results stay in the Poché window"),
    ], message=msg, eyebrow=u"Sheet Clash", section=SEC, width=560)
    target = {u"page": os.path.join(folder, IO.PAGE), u"xlsx": hist_path, u"settings": os.path.join(folder, IO.SETTINGS), u"folder": folder}.get(nxt)
    if target:
        _open(target)


def _words(f, number=None):
    """a flag in plain words, with its detail when that says more than the sheet's own number"""
    return SC.WORDS[f[u"rule"]] + (u"" if f[u"msg"] == number else u" (%s)" % f[u"msg"])


def _open(path):
    try:
        os.startfile(path)
    except Exception as e:
        note(u"It didn't open", u"Open it yourself from this place.", detail=u"%s\n%s" % (path, e))


def _say_settings_locked():
    note(u"The settings weren't updated", u"%s is open in Excel, so new models and disciplines couldn't be added to it. This "
         u"run used them. Close it, and the next run asks or adds them again." % IO.SETTINGS)


def _quick_view(out, accent, folder, latest, res, runs, locked):
    """The two questions first: is any number used twice across models, and which sheets sit outside a
    collection. Everything else as counts by rule (details in the history workbook)."""
    names = dict((m[u"key"], m[u"name"]) for m in latest[u"models"])
    disc = dict((k, v[u"discipline"] or u"Unassigned") for k, v in res[u"models"].items())
    sheets = dict(((s[u"model"], s[u"uid"]), s) for s in latest[u"sheets"])
    flags = res[u"flags"]
    count = lambda sev: len([f for f in flags if f[u"severity"] == sev])

    # 1. numbers used twice: one row per number, every model that has it
    dup = {}
    for f in flags:
        if f[u"rule"] in DUP_RULES:
            s = sheets[(f[u"model"], f[u"uid"])]
            dup.setdefault(s[u"norm"], {})[(f[u"model"], f[u"uid"])] = f
    rows = []
    for n in sorted(dup, key=IO._natural):
        hits = dup[n]
        block = any(f[u"severity"] == u"Block" for f in hits.values())
        what = u"same discipline" if any(f[u"rule"] == u"NUM-DUP-DISC" for f in hits.values()) else \
            u"same model" if any(f[u"rule"] == u"NUM-DUP-IN" for f in hits.values()) else u"different disciplines"
        inside = any(f[u"rule"] == u"NUM-DUP-IN" for f in hits.values())        # then the collection tells them apart
        who = u" · ".join(u"%s  %s  (%s, %s)" % (sheets[k][u"number"], sheets[k][u"name"], names[k[0]],
                                                 inside and sheets[k].get(u"collection") or disc[k[0]])
                          for k in sorted(hits, key=lambda k: names[k[0]].lower()))
        rows.append(u'<div class="dt-row"><div class="dt-main"><div class="dt-title"><b>%s</b> · %s</div>'
                    u'<div class="dt-meta">%s</div></div><div class="dt-right">%s</div></div>'
                    % (ui.esc(u" / ".join(sorted(set(sheets[k][u"number"] for k in hits)))), ui.esc(what), ui.esc(who),
                       ui.dot("blocked" if block else "attention")))
    sec1 = (u'<div class="dt-label">Numbers used twice · %d</div><div class="dt-rows">%s</div>' % (len(dup), u"".join(rows))
            if dup else u'<div class="dt-label">Numbers used twice</div><div class="dt-rows"><div class="dt-row">'
                        u'<div class="dt-main"><div class="dt-title">None: every sheet number is used once across '
                        u'all models.</div></div><div class="dt-right">%s</div></div></div>' % ui.dot("ok"))

    # 2. sheets outside a collection, per model
    if u"COL-NONE" in res[u"na"]:
        sec2 = (u'<div class="dt-label">Sheet collections</div><div class="dt-rows"><div class="dt-row"><div class="dt-main">'
                u'<div class="dt-title">Not checked: these models don\'t use sheet collections.</div></div></div></div>')
    else:
        per = {}
        for f in flags:
            if f[u"rule"] in COL_RULES:
                per.setdefault(f[u"model"], []).append(sheets[(f[u"model"], f[u"uid"])])
        rows = []
        for mk in sorted(per, key=lambda k: names[k].lower()):
            ss = sorted(per[mk], key=lambda s: IO._natural(s[u"number"]))
            listed = u", ".join(s[u"number"] for s in ss[:40]) + (u" … +%d more" % (len(ss) - 40) if len(ss) > 40 else u"")
            rows.append(u'<div class="dt-row"><div class="dt-main"><div class="dt-title"><b>%s</b> · %d sheet%s</div>'
                        u'<div class="dt-meta">%s</div></div><div class="dt-right">%s</div></div>'
                        % (ui.esc(names[mk]), len(ss), u"" if len(ss) == 1 else u"s", ui.esc(listed), ui.dot("attention")))
        n = sum(len(v) for v in per.values())
        sec2 = (u'<div class="dt-label">Not in a sheet collection · %d</div><div class="dt-rows">%s</div>' % (n, u"".join(rows))
                if per else u'<div class="dt-label">Not in a sheet collection</div><div class="dt-rows"><div class="dt-row">'
                            u'<div class="dt-main"><div class="dt-title">None: every sheet is in a collection.</div></div>'
                            u'<div class="dt-right">%s</div></div></div>' % ui.dot("ok"))

    # 3. the rest, as counts
    rest = {}
    for f in flags:
        if f[u"rule"] not in DUP_RULES + COL_RULES:
            rest[f[u"rule"]] = rest.get(f[u"rule"], 0) + 1
    desc = dict((r[0], (r[1], r[3])) for r in SC.RULES)
    rows = u"".join(u'<div class="dt-row"><div class="dt-main"><div class="dt-title">%s · %d</div><div class="dt-meta">'
                    u'%s</div></div><div class="dt-right">%s</div></div>'
                    % (ui.esc(desc[r][1]), n, ui.esc(r), ui.dot("blocked" if desc[r][0] == u"Block" else
                                                          "attention" if desc[r][0] == u"Warn" else "none"))
                    for r, n in sorted(rest.items(), key=lambda kv: ({u"Block": 0, u"Warn": 1}.get(desc[kv[0]][0], 2), kv[0])))
    sec3 = (u'<div class="dt-label">Other checks</div><div class="dt-rows">%s</div>' % rows) if rest else u""

    loaded = [m for m in latest[u"models"] if m.get(u"loaded")]
    unloaded = [m[u"name"] for m in latest[u"models"] if not m.get(u"loaded")]
    sub = u"%d sheets in %d models (this one and %d link%s) · %ss · nothing in the model was changed." % (
        len(latest[u"sheets"]), len(loaded), len(loaded) - 1, u"" if len(loaded) == 2 else u"s", latest.get(u"seconds", u"?"))
    tail = []
    ign = latest.get(u"ignored") or []
    if ign:
        ex = sorted(set(n for _m, n in ign))
        tail.append(u"Skipped %d working sheet%s (%s%s): edit the patterns in SheetClash_Settings.xlsx, tab Ignore sheets." % (
            len(ign), u"" if len(ign) == 1 else u"s", u", ".join(ex[:8]), u" …" if len(ex) > 8 else u""))
    if unloaded:
        tail.append(u"Not loaded, so not checked: " + u", ".join(unloaded) + u".")
    tail.append(u"Every flag in detail: SheetClash_History.xlsx in %s%s" % (
        folder, u" (it was open, so the new one is the 'new copy')" if locked else u""))
    out.print_html(u'<div class="dt-page">%s%s%s%s%s%s</div>' % (
        ui.header(u"Sheets", u"Quick Check", sub),
        ui.stats([(count(u"Block"), u"Block", "blocked" if count(u"Block") else None),
                  (count(u"Warn"), u"Warn", "attention" if count(u"Warn") else None),
                  (len(latest[u"sheets"]), u"Sheets", None), (len(loaded), u"Models", None)]),
        sec1, sec2, sec3,
        u"".join(u'<p class="dt-meta">%s</p>' % ui.esc(t) for t in tail)))


def _offer_schedule(doc, folder=None):
    """After Quick Check: open POCHÉ - ALL SHEETS, or offer to make it. Quick Check itself stays read only;
    the schedule is only made when the person clicks for it."""
    import poche_allsheets as A
    have = A.find(doc)
    opts = [(u"open", u"Open %s" % A.NAME, u"Every sheet, linked models included, sorted by number")] if have else \
        [(u"make", u"Make the all-sheets schedule", u"Adds one schedule, %s: every sheet, linked models "
                                                  u"included, sorted by number" % A.NAME)]
    opts.append((u"page", u"Open the Sheet Clash page", u"Today, since the last issue, timeline, trend, compare runs"))
    opts.append((u"done", u"Done", u"The results stay in the Poché window"))
    what = D.choose(u"Quick Check done", opts, eyebrow=u"Sheet Clash", section=SEC, width=540,
                    message=u"Nothing in the model was changed.")
    if what == u"page" and folder:
        _open(os.path.join(folder, IO.PAGE))
    elif what == u"open":
        revit.uidoc.ActiveView = have[0]
    elif what == u"make":
        try:
            vs, linked, missing = A.create(doc)
        except Exception as e:
            D.notice(u"Nothing was changed", u"Revit didn't accept the schedule.", detail=u"%s" % e,
                     eyebrow=u"Sheet Clash", section=SEC)
            return
        revit.uidoc.ActiveView = vs
        D.notice(A.NAME, A.summary(linked, missing), eyebrow=u"Sheet Clash", section=SEC)
