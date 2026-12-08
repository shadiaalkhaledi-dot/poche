# -*- coding: utf-8 -*-
"""Print Sets > Organize.

Rename, prefix, suffix, find & replace, tidy or delete print sets: by hand,
or by loading a plan (Excel or CSV: Claude's, or one filled in by anyone). Every change is
previewed first, checked for clashes and forbidden characters, then applied
as ONE undo step. If any single operation fails, nothing is changed.

API used, checked against Revit API 25.5 (dll2llm, 8 Dec 2026) and the
Revit 2025 help + SDK ViewPrinter sample:
  PrintManager.PrintRange = PrintRange.Select ...... db-n-p.md, help: PrintManager example
  ViewSheetSetting.CurrentViewSheetSet / Rename / Delete / InSession ... db-u-v.md
  TransactionGroup.Assimilate, Transaction .......... db-t.md
"""
__title__ = "Organize"
__doc__ = ("Rename, prefix, find & replace or delete print sets, by hand or from an Excel plan. "
           "Preview first; applied as one undo step.")

import os

from pyrevit import revit, DB, script, forms
import poche_ui as ui
import poche_printsets as P

# ---- settings -------------------------------------------------------------
OPEN_PLAN_AFTER_SAVE = True   # open a saved plan CSV in Excel
# ---------------------------------------------------------------------------

doc = revit.doc
out = script.get_output()
accent = ui.setup(out, u"Poché · Print Sets · Organize", "sheets")


def key(eid):
    return eid.ToString()


def exchange_dir():
    return ui.exchange_dir(__file__)


def model_slug():
    return u"".join(c if (c.isalnum() or c in u"-_") else u"_" for c in doc.Title)


def open_file(path):
    try:
        from System.Diagnostics import Process, ProcessStartInfo
        psi = ProcessStartInfo(path)
        psi.UseShellExecute = True
        Process.Start(psi)
    except Exception:
        pass


sets = dict((key(s.Id), s) for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheetSet))
if not sets:
    forms.alert(u"This model has no saved print sets.", title=u"Poché · Organize", exitscript=True)

names = dict((k, s.Name) for k, s in sets.items())
changes = sorted([P.Change(k, n) for k, n in names.items()], key=lambda c: c.current.lower())
by_id = dict((c.id, c) for c in changes)
warnings = []


def proposed(c):
    return c.new if c.action == u"rename" else c.current


def pick_sets(prompt):
    labels = sorted(names.values(), key=lambda n: n.lower())
    picked = forms.SelectFromList.show(labels, multiselect=True, title=prompt,
                                       button_name=u"Use these sets")
    if not picked:
        return []
    picked = set(picked)
    return [c for c in changes if c.current in picked]


def apply_op(targets, op, a=u"", b=u""):
    for c in targets:
        c.new = P.transform(proposed(c), op, a, b)
        c.action = u"rename"


# ---- preview page -------------------------------------------------------------
STATUS_DOT = {u"ok": u"ok", u"unchanged": u"none", u"blocked": u"blocked"}


def render(title, sub):
    try:
        out.clear()
        ui.setup(out, u"Poché · Print Sets · Organize", "sheets")
    except Exception:
        pass
    P.validate(changes)
    s = P.summary(changes)
    html = [u'<div class="dt-page">', ui.header(u"Print Sets", title, sub)]
    html.append(ui.stats([(s[u"rename"], u"To rename", None), (s[u"delete"], u"To delete", None),
                          (s[u"unchanged"], u"Unchanged", None),
                          (s[u"blocked"], u"Blocked", "attention" if s[u"blocked"] else None)]))
    if warnings:
        html.append(u'<div class="dt-label">Plan notes</div><div class="dt-card"><div class="dt-pre">%s</div></div>'
                    % ui.esc(u"\n".join(warnings)))
    rows = []
    for c in changes:
        if c.status == u"blocked":
            right = ui.dot("attention") + ui.esc(c.problem)
        elif c.action == u"delete":
            right = ui.dot("attention") + u"Delete"
        elif c.renames:
            right = ui.dot("ok") + u"Rename"
        else:
            right = ui.dot("none") + u"No change"
        title_txt = c.current if not (c.renames and c.status == u"ok") else c.new
        meta = []
        if c.renames:
            meta.append(u"was " + c.current)
        if c.group:
            meta.append(c.group)
        if c.reason:
            meta.append(c.reason)
        strike = u' style="text-decoration:line-through;color:#8a8e95"' if c.action == u"delete" and c.status == u"ok" else u""
        rows.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main">'
                    u'<div class="dt-title"%s>%s</div><div class="dt-meta">%s</div></div>'
                    u'<div class="dt-right">%s</div></div>'
                    % (ui.glyph("rename" if c.renames else "inventory", accent, empty=(c.action == u"delete")),
                       strike, ui.esc(title_txt), ui.esc(u" · ".join(meta)), right))
    html.append(u'<div class="dt-label">Sets</div><div class="dt-rows">%s</div>' % u"".join(rows))
    html.append(ui.footer([u"ViewSheetSetting.Rename", u"ViewSheetSetting.Delete", u"PrintRange.Select"]))
    html.append(u'</div>')
    out.print_html(u"".join(html))
    return s


# ---- apply ------------------------------------------------------------------
def apply_all():
    ops = P.operations(changes)
    if not ops:
        return u"Nothing to apply."
    pm = doc.PrintManager
    vss = pm.ViewSheetSetting
    deleted = set(sid for kind, sid, _ in ops if kind == u"delete")
    tg = DB.TransactionGroup(doc, u"Poché: organize print sets")
    tg.Start()
    t = DB.Transaction(doc, u"Poché: print set changes")
    t.Start()
    step = u""
    try:
        orig_range = pm.PrintRange
        pm.PrintRange = DB.PrintRange.Select
        try:
            cur_name = vss.CurrentViewSheetSet.Name
        except Exception:
            cur_name = None
        orig_cur = None
        for k, n in names.items():
            if n == cur_name:
                orig_cur = k
        for kind, sid, name in ops:
            step = u"%s '%s'" % (kind, names[sid])
            vss.CurrentViewSheetSet = sets[sid]
            ok = vss.Delete() if kind == u"delete" else vss.Rename(name)
            if not ok:
                raise Exception(u"Revit refused to %s" % step)
        # put Print Setup back the way it was
        if orig_cur and orig_cur not in deleted:
            vss.CurrentViewSheetSet = sets[orig_cur]
        else:
            vss.CurrentViewSheetSet = vss.InSession
        pm.PrintRange = orig_range
        step = u"commit"
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit did not commit the changes")
        tg.Assimilate()
    except Exception as e:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        tg.RollBack()
        return u"Nothing was changed. Failed at %s: %s" % (step, e)
    s = P.summary(changes)
    return u"Done: %d renamed, %d deleted, in one undo step (Ctrl+Z undoes it)." % (s[u"rename"], s[u"delete"])


# ---- main loop ------------------------------------------------------------------
MENU = [
    u"Load a plan (Excel from Claude or a colleague)",
    u"Add a prefix",
    u"Add a suffix",
    u"Find and replace",
    u"UPPERCASE",
    u"Tidy spaces",
    u"Rename one set",
    u"Delete sets",
    u"Undo my edits on some sets",
    u"Save as an Excel plan (fill in, then load)",
]

render(u"Organize", u"Choose what to do in the menu. Nothing changes in the model until you apply.")
result = None
while True:
    choice = forms.CommandSwitchWindow.show(MENU, message=u"Poché · Organize print sets")
    if not choice:
        break
    if choice == MENU[0]:
        path = forms.pick_file(files_filter=u"Poché plan (*.xlsx;*.csv)|*.xlsx;*.csv",
                               init_dir=exchange_dir() or u"",
                               title=u"Pick a print set plan")
        if path:
            try:
                new_changes, warnings = P.read_plan(path, names)
            except Exception as e:
                forms.alert(u"Could not read that plan.", sub_msg=u"%s\nTry saving it as CSV from Excel." % e)
                continue
            if new_changes:
                changes[:] = new_changes
                by_id = dict((c.id, c) for c in changes)
            else:
                forms.alert(u"Could not use that plan.", sub_msg=u"\n".join(warnings))
                continue
    elif choice in (MENU[1], MENU[2]):
        targets = pick_sets(u"Which sets get the %s?" % (u"prefix" if choice == MENU[1] else u"suffix"))
        text = targets and forms.ask_for_string(prompt=u"Text to add", title=choice)
        if not text:
            continue
        apply_op(targets, u"prefix" if choice == MENU[1] else u"suffix", text)
    elif choice == MENU[3]:
        targets = pick_sets(u"Which sets? (pick all for everywhere)")
        find = targets and forms.ask_for_string(prompt=u"Find", title=u"Find and replace")
        if not find:
            continue
        repl = forms.ask_for_string(default=u"", prompt=u"Replace with (leave empty to remove)",
                                    title=u"Find and replace")
        apply_op(targets, u"replace", find, repl or u"")
    elif choice in (MENU[4], MENU[5]):
        targets = pick_sets(u"Which sets?")
        if not targets:
            continue
        apply_op(targets, u"upper" if choice == MENU[4] else u"strip")
    elif choice == MENU[6]:
        picked = forms.SelectFromList.show(sorted(names.values(), key=lambda n: n.lower()),
                                           multiselect=False, title=u"Which set?",
                                           button_name=u"Rename this set")
        if not picked:
            continue
        c = [x for x in changes if x.current == picked][0]
        new = forms.ask_for_string(default=proposed(c), prompt=u"New name", title=u"Rename one set")
        if not new:
            continue
        c.new, c.action = new, u"rename"
    elif choice == MENU[7]:
        for c in pick_sets(u"Which sets to DELETE?"):
            c.action, c.new = u"delete", c.current
    elif choice == MENU[8]:
        for c in pick_sets(u"Which sets go back to no change?"):
            c.action, c.new = u"keep", c.current
    elif choice == MENU[9]:
        ex = exchange_dir()
        if ex:
            path = os.path.join(ex, u"printsets_%s_plan.xlsx" % model_slug())
            P.validate(changes)
            try:
                P.write_plan(path, changes)
            except Exception:
                # no Excel support in this Python engine: fall back to CSV (also opens in Excel)
                path = path[:-5] + u".csv"
                P.write_plan(path, changes)
            forms.alert(u"Plan saved", sub_msg=path, warn_icon=False)
            if OPEN_PLAN_AFTER_SAVE:
                open_file(path)
        continue

    s = render(u"Check before anything changes",
               u"Nothing changes in the model until you apply. Blocked rows are skipped.")
    if not (s[u"rename"] or s[u"delete"]):
        continue
    ans = forms.alert(u"Apply %d rename(s) and %d delete(s)?" % (s[u"rename"], s[u"delete"]),
                      sub_msg=u"Blocked rows are skipped. Everything is one undo step.",
                      options=[u"Apply these changes", u"Make another change", u"Cancel"])
    if ans == u"Apply these changes":
        result = apply_all()
        break
    if ans != u"Make another change":
        break

if result:
    render(u"Organize", result)
    forms.alert(result, warn_icon=result.startswith(u"Nothing was changed"))
