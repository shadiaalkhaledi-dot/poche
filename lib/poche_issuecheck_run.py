# -*- coding: utf-8 -*-
"""Sheets > Issue Check.  READ ONLY: never opens a transaction, never writes a file.

Reads the model once, proposes the revision and its print set, and shows what to fix (poche_issuecheck).
Sheets, print sets and links are read by Sheet Clash's own reader, so both tools see the same sheets."""
from pyrevit import revit, DB, script
import poche_ui as ui
import poche_dialogs as D
import poche_issuecheck as I
import poche_issuecheck_revit as RD
import poche_sheetcheck_revit as RV

KW = {"eyebrow": u"Issue Check", "section": "sheets"}


def main():
    doc = revit.doc
    out = script.get_output()
    ui.setup(out, u"Poché · Issue Check", "sheets")
    run = RV.read_run(doc)
    extra = RD.read_extra(doc)
    rev = I.propose_revision(run, extra)
    if rev is None:
        D.notice(u"No revision to check", u"No sheet in this model carries a revision yet.", ok=u"Close", **KW)
        return
    name = I.propose_set(run, rev[u"seq"])

    while True:
        sets = I.set_rows(run, rev[u"seq"])
        what = I.rev_name(rev)
        go = (u"go", u"Check it" if name is not None else u"Check it without a print set",
              u"%s, with print set %s" % (what, name) if name is not None else
              u"%s: clouds, titles and sheet numbers only" % what)
        pick_set = (u"set", u"Another print set" if name is not None else u"Pick the print set",
                    u"Keep %s and pick the set" % what if name is not None else
                    u"No print set matches %s well enough to guess" % what)
        pick_rev = (u"rev", u"Another revision", u"Pick from the list; Poché finds its print set")
        options = [go, pick_rev, pick_set] if name is not None else [pick_set, go, pick_rev]
        if not sets:
            options = [go, pick_rev]
        choice = D.choose(u"Check this issue?", options, message=u"Reads only. Nothing in the model is changed.", **KW)
        if choice is None:
            return
        if choice == u"go":
            break
        if choice == u"rev":
            sheets = I.host_sheets(run)
            rows = []
            for r in sorted(extra[u"revisions"], key=lambda r: -r[u"seq"]):
                n = len(I.carrying(sheets, r[u"seq"]))
                rows.append((u"%d" % r[u"seq"], r[u"number"] or u"%d" % r[u"seq"], r[u"description"] or u"(no description)",
                             u"%d sheet%s%s" % (n, I.s_(n), u" · issued" if r[u"issued"] else u"")))
            got = D.pick(rows, u"Which revision?", button=u"Use this revision", noun=u"revisions", lead_width=60,
                         message=u"Newest first.", **KW)
            if got:
                rev = [r for r in extra[u"revisions"] if u"%d" % r[u"seq"] == got][0]
                name = I.propose_set(run, rev[u"seq"])
        else:
            got = D.pick([(u"%d" % i, None, n, u"%d sheet%s · %d with this revision" % (total, I.s_(total), hit))
                          for i, (n, total, hit) in enumerate(sets)],
                         u"Which print set?", button=u"Use this set", noun=u"print sets", message=u"Best match first.", **KW)
            if got:
                name = sets[int(got)][0]

    res = I.check(run, extra, rev[u"seq"], name)
    out.print_html(I.page(res, lambda eid, text: out.linkify(DB.ElementId(int(eid)), text)))
