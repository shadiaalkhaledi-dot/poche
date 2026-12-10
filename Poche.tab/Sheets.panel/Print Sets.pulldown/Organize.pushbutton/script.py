# -*- coding: utf-8 -*-
"""Print Sets > Organize.

Rename, prefix, suffix, find & replace, tidy or delete print sets: by hand,
or by loading a plan (Excel or CSV: Claude's, or one filled in by anyone). Every change is
previewed first, checked for clashes and forbidden characters, then applied
as ONE undo step. If any single operation fails, nothing is changed.

API used, checked against Revit API 25.5 (dll2llm, 8 Dec 2026) and the
Revit 2025 help + SDK ViewPrinter sample:
  ViewSheetSet.Name { get; set; } ..................... db-u-v.md  (direct rename, fast)
  Document.Delete(ICollection<ElementId>) .............. one call for every delete
  ViewSheetSetting.Rename + PrintRange.Select .......... db-u-v.md, db-n-p.md (fallback per set)
  TransactionGroup.Assimilate, Transaction ............. db-t.md
"""
__title__ = "Organize"
__doc__ = (u"Renames, prefixes, finds and replaces, or deletes print sets: by hand, or from an Excel plan anyone can fill in.\n\nUse when: cleaning up or renaming many print sets at once.\nChanges in the model: print set names (after a preview). One undo step.")

from poche_names import name_of
import os

from pyrevit import revit, DB, script, forms
import poche_ui as ui
import poche_printsets as P
import poche_dialogs as D
import poche_schedule as SCH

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
    D.notice(u"No print sets yet", u"This model has no saved print sets to organize.", ok=u"Close")
    script.exit()

names = dict((k, name_of(s)) for k, s in sets.items())
changes = sorted([P.Change(k, n) for k, n in names.items()], key=lambda c: c.current.lower())
by_id = dict((c.id, c) for c in changes)
warnings = []
system = SCH.current_system(doc)[0]
CHIPS = D.system_chips(system)


def proposed(c):
    return c.new if c.action == u"rename" else c.current


def pick_sets(prompt):
    rows = [(c.id, None, c.current, (u"\u2192 " + c.new) if c.action == u"rename" and c.new != c.current
             else (u"delete" if c.action == u"delete" else None)) for c in changes]
    picked = D.pick(rows, prompt, multiselect=True, button=u"Use these sets", noun=u"print sets")
    if not picked:
        return []
    picked = set(picked)
    return [c for c in changes if c.id in picked]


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
def _rename_via_print_setup(s, name):
    """Fallback for one set: the Print Setup route (slow, but always allowed)."""
    pm = doc.PrintManager
    pm.PrintRange = DB.PrintRange.Select
    vss = pm.ViewSheetSetting
    vss.CurrentViewSheetSet = s
    if not vss.Rename(name):
        raise Exception(u"Revit refused the name")


def apply_all():
    """Deletes in one call, renames set directly on each print set (Element.Name),
    one transaction, progress bar with Cancel. Any failure or Cancel: nothing changes."""
    ops = P.operations(changes)
    if not ops:
        return u"Nothing to apply."
    total = sum(len(t) if k == u"delete" else 1 for k, t, _ in ops)
    pm = doc.PrintManager
    orig_range = pm.PrintRange
    used_fallback = [0]
    tg = DB.TransactionGroup(doc, u"Poché: organize print sets")
    tg.Start()
    t = DB.Transaction(doc, u"Poché: print set changes")
    t.Start()
    step = u""
    done = 0
    try:
        with forms.ProgressBar(title=u"Poché · organizing print sets ({value} of {max_value})",
                               cancellable=True) as pb:
            for kind, target, name in ops:
                if pb.cancelled:
                    raise Exception(u"cancelled")
                if kind == u"delete":
                    step = u"deleting %d sets" % len(target)
                    from System.Collections.Generic import List
                    ids = List[DB.ElementId]()
                    for sid in target:
                        ids.Add(sets[sid].Id)
                    doc.Delete(ids)
                    done += len(target)
                else:
                    s_ = sets[target]
                    step = u"renaming '%s'" % names[target]
                    try:
                        s_.Name = name
                    except Exception:
                        _rename_via_print_setup(s_, name)
                        used_fallback[0] += 1
                    done += 1
                pb.update_progress(done, total)
        try:
            pm.PrintRange = orig_range
        except Exception:
            pass
        step = u"commit"
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit did not commit the changes")
        tg.Assimilate()
    except Exception as e:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        if u"cancelled" in u"%s" % e:
            return u"Cancelled. Nothing was changed."
        return u"Nothing was changed. Failed while %s: %s" % (step, e)
    s = P.summary(changes)
    extra = u" (%d via Print Setup)" % used_fallback[0] if used_fallback[0] else u""
    return u"Done: %d renamed%s, %d deleted. One undo step: Ctrl+Z undoes it all." % (
        s[u"rename"], extra, s[u"delete"])


# ---- main flow: Revit dialogs (always in front) ----------------------------------


def load_plan(path):
    global warnings, by_id
    try:
        new_changes, warnings = P.read_plan(path, names)
    except Exception as e:
        D.notice(u"Could not read that plan", u"Try saving it again from Excel, or as CSV.", detail=u"%s" % e,
                 ok=u"Close")
        return False
    if not new_changes:
        D.notice(u"Could not use that plan", u"None of its rows match this model's print sets.",
                 detail=u"\n".join(warnings), ok=u"Close")
        return False
    changes[:] = new_changes
    by_id = dict((c.id, c) for c in changes)
    return True


def do_edit(choice):
    if choice in (u"Add a prefix", u"Add a suffix"):
        targets = pick_sets(u"Which sets get the %s?" % (u"prefix" if choice == u"Add a prefix" else u"suffix"))
        text = targets and D.ask_text(choice, u"Text to add", button=u"Add", chips=CHIPS,
                                      message=u"%d set%s selected." % (len(targets), u"" if len(targets) == 1 else u"s"))
        if text:
            apply_op(targets, u"prefix" if choice == u"Add a prefix" else u"suffix", text)
    elif choice == u"Find and replace":
        targets = pick_sets(u"Which sets? (pick all for everywhere)")
        find = targets and D.ask_text(choice, u"Find", button=u"Next")
        if find:
            repl = D.ask_text(choice, u"Replace \u201c%s\u201d with (leave empty to remove it)" % find,
                              button=u"Replace", allow_empty=True, chips=CHIPS)
            if repl is not None:
                apply_op(targets, u"replace", find, repl.strip())
    elif choice in (u"UPPERCASE", u"Tidy spaces"):
        targets = pick_sets(u"Which sets?")
        if targets:
            apply_op(targets, u"upper" if choice == u"UPPERCASE" else u"strip")
    elif choice == u"Rename one set":
        picked = D.pick([(c.id, None, c.current, None) for c in changes], u"Which set?",
                        button=u"Rename this set", noun=u"print sets")
        if picked:
            c = by_id[picked]
            new = D.ask_text(u"Rename print set", u"New name", default=proposed(c), button=u"Rename",
                             message=u"Was: " + c.current, chips=CHIPS, width=540)
            if new:
                c.new, c.action = new, u"rename"
    elif choice == u"Delete sets":
        for c in pick_sets(u"Which sets to delete?"):
            c.action, c.new = u"delete", c.current
    elif choice == u"Undo my edits on some sets":
        for c in pick_sets(u"Which sets go back to no change?"):
            c.action, c.new = u"keep", c.current


def save_plan():
    ex = exchange_dir()
    path = os.path.join(ex, u"printsets_%s_plan.xlsx" % model_slug())
    P.validate(changes)
    try:
        P.write_plan(path, changes)
    except Exception:
        path = path[:-5] + u".csv"
        P.write_plan(path, changes)
    D.notice(u"Plan saved", u"Fill it in and save it. Then run Organize again and load it: every change "
             u"you make in it is pushed back into this model.", detail=path, ok=u"Open it" if OPEN_PLAN_AFTER_SAVE else u"Done")
    if OPEN_PLAN_AFTER_SAVE:
        open_file(path)


ex = exchange_dir()
own_plan = None
for ext in (u".xlsx", u".csv"):
    cand = os.path.join(ex, u"printsets_%s_plan%s" % (model_slug(), ext))
    if os.path.isfile(cand):
        own_plan = cand
        break

render(u"Organize", u"Nothing changes in the model until you apply.")
EDIT_CARDS = [
    (u"Add a prefix", u"Add a prefix", u"Put text in front of the names you pick."),
    (u"Add a suffix", u"Add a suffix", u"Put text at the end."),
    (u"Find and replace", u"Find and replace", u"Change or remove text in many names at once."),
    (u"Rename one set", u"Rename one set", u"Type a new name, or build it from the project's codes and kinds."),
    (u"Delete sets", u"Delete sets", u"Mark sets to delete; nothing goes until you apply."),
    (u"UPPERCASE", u"UPPERCASE", None),
    (u"Tidy spaces", u"Tidy spaces", u"Remove doubled and trailing spaces."),
    (u"Undo my edits on some sets", u"Undo my edits on some sets", u"Put picked sets back to no change."),
]


def pick_edit():
    return D.choose(u"Edit print set names", EDIT_CARDS, message=u"Pick an edit. You will see every change "
                    u"before anything happens in the model.", width=560)


START = []
if own_plan:
    START.append((u"own", u"Load this model's plan", os.path.basename(own_plan)))
START += [(u"pick", u"Pick a plan file", u"An Excel or CSV plan, filled in by anyone."),
          (u"edit", u"Edit names here", u"Prefix, suffix, find and replace, rename, delete."),
          (u"save", u"Save an Excel plan to fill in", u"Every set on one row. Edit in Excel, then load it back.")]
first = D.choose(u"Organize print sets", START, width=560,
                 message=u"%d print sets in this model. Pick a plan, or edit here." % len(changes),
                 foot=u"Nothing changes until you apply")
if not first:
    script.exit()
if first == u"own":
    if not load_plan(own_plan):
        script.exit()
elif first == u"pick":
    path = forms.pick_file(files_filter=u"Poché plan (*.xlsx;*.csv)|*.xlsx;*.csv",
                           init_dir=ex, title=u"Pick a print set plan")
    if not path or not load_plan(path):
        script.exit()
elif first == u"save":
    save_plan()
    script.exit()
else:
    choice = pick_edit()
    if not choice:
        script.exit()
    do_edit(choice)

result = None
while True:
    s = render(u"Check before anything changes",
               u"Nothing changes in the model until you apply. Blocked rows are skipped.")
    if not (s[u"rename"] or s[u"delete"]):
        again = D.choose(u"Nothing to change yet", [(u"edit", u"Make a change", None), (u"close", u"Close", None)],
                         message=u"No renames or deletes are set up.", width=460)
        if again == u"edit":
            choice = pick_edit()
            if choice:
                do_edit(choice)
                continue
        break
    blocked = u"  \u00b7  %d blocked, skipped" % s[u"blocked"] if s[u"blocked"] else u""
    ans = D.choose(u"Push these changes into the model?",
                   [(u"apply", u"Apply %d rename%s and %d delete%s" % (s[u"rename"], u"" if s[u"rename"] == 1 else u"s",
                                                                    s[u"delete"], u"" if s[u"delete"] == 1 else u"s"),
                     u"One undo step. A progress bar shows at the top of Revit; Cancel there undoes everything."),
                    (u"more", u"Make another change", None),
                    (u"save", u"Save as an Excel plan instead", u"Nothing changes in the model.")],
                   message=u"The full preview is in the Poch\u00e9 window behind this one." + blocked, width=560)
    if ans == u"apply":
        result = apply_all()
        break
    if ans == u"more":
        choice = pick_edit()
        if choice:
            do_edit(choice)
        continue
    if ans == u"save":
        save_plan()
    break

if result:
    render(u"Organize", result)
    failed = result.startswith(u"Nothing was changed") or result.startswith(u"Cancelled")
    D.notice(u"Nothing was changed" if failed else u"Print sets updated", result, ok=u"Done")
