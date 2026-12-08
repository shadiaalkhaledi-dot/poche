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
__doc__ = ("Rename, prefix, find & replace or delete print sets, by hand or from an Excel plan. "
           "Preview first; applied as one undo step.")

import os

from pyrevit import revit, DB, script, forms
import poche_ui as ui
import poche_printsets as P
import poche_naming as N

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
EDITS = [
    u"Add a prefix",
    u"Add a suffix",
    u"Find and replace",
    u"UPPERCASE",
    u"Tidy spaces",
    u"Rename one set",
    u"Delete sets",
    u"Undo my edits on some sets",
]


def load_plan(path):
    global warnings, by_id
    try:
        new_changes, warnings = P.read_plan(path, names)
    except Exception as e:
        forms.alert(u"Could not read that plan.", sub_msg=u"%s\nTry saving it as CSV from Excel." % e)
        return False
    if not new_changes:
        forms.alert(u"Could not use that plan.", sub_msg=u"\n".join(warnings))
        return False
    changes[:] = new_changes
    by_id = dict((c.id, c) for c in changes)
    return True


def do_edit(choice):
    if choice in (u"Add a prefix", u"Add a suffix"):
        targets = pick_sets(u"Which sets get the %s?" % (u"prefix" if choice == u"Add a prefix" else u"suffix"))
        text = targets and forms.ask_for_string(prompt=u"Text to add", title=choice)
        if text:
            apply_op(targets, u"prefix" if choice == u"Add a prefix" else u"suffix", text)
    elif choice == u"Find and replace":
        targets = pick_sets(u"Which sets? (pick all for everywhere)")
        find = targets and forms.ask_for_string(prompt=u"Find", title=choice)
        if find:
            repl = forms.ask_for_string(default=u"", prompt=u"Replace with (empty removes it)", title=choice)
            apply_op(targets, u"replace", find, repl or u"")
    elif choice in (u"UPPERCASE", u"Tidy spaces"):
        targets = pick_sets(u"Which sets?")
        if targets:
            apply_op(targets, u"upper" if choice == u"UPPERCASE" else u"strip")
    elif choice == u"Rename one set":
        picked = forms.SelectFromList.show(sorted(names.values(), key=lambda n: n.lower()),
                                           multiselect=False, title=u"Which set?",
                                           button_name=u"Rename this set")
        if picked:
            c = [x for x in changes if x.current == picked][0]
            new = forms.ask_for_string(default=proposed(c), prompt=u"New name", title=choice)
            if new:
                c.new, c.action = new, u"rename"
    elif choice == u"Delete sets":
        for c in pick_sets(u"Which sets to DELETE?"):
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
    forms.alert(u"Plan saved. Fill it in, save, then Organize > Load.", sub_msg=path, warn_icon=False)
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
START = []
if own_plan:
    START.append(u"Load this model's plan (%s)" % os.path.basename(own_plan))
START += [u"Pick a plan file", u"Edit names here", u"Save as an Excel plan to fill in"]
first = forms.alert(u"Organize print sets", sub_msg=u"%d print sets in this model." % len(changes),
                    options=START, warn_icon=False)
if not first:
    script.exit()
if first.startswith(u"Load this model"):
    if not load_plan(own_plan):
        script.exit()
elif first == u"Pick a plan file":
    path = forms.pick_file(files_filter=u"Poché plan (*.xlsx;*.csv)|*.xlsx;*.csv",
                           init_dir=ex, title=u"Pick a print set plan")
    if not path or not load_plan(path):
        script.exit()
elif first == u"Save as an Excel plan to fill in":
    save_plan()
    script.exit()
else:
    choice = forms.CommandSwitchWindow.show(EDITS, message=u"Poché · edit print set names")
    if not choice:
        script.exit()
    do_edit(choice)

result = None
while True:
    s = render(u"Check before anything changes",
               u"Nothing changes in the model until you apply. Blocked rows are skipped.")
    if not (s[u"rename"] or s[u"delete"]):
        forms.alert(u"Nothing to change yet.", warn_icon=False)
        break
    ans = forms.alert(u"Apply %d rename(s) and %d delete(s)?" % (s[u"rename"], s[u"delete"]),
                      sub_msg=u"The preview is in the Poché window. Blocked rows are skipped. "
                              u"A progress bar shows at the top of Revit; Cancel undoes everything.",
                      options=[u"Apply these changes", u"Make another change", u"Save as an Excel plan instead", u"Cancel"],
                      warn_icon=False)
    if ans == u"Apply these changes":
        result = apply_all()
        break
    if ans == u"Make another change":
        choice = forms.CommandSwitchWindow.show(EDITS, message=u"Poché · edit print set names")
        if choice:
            do_edit(choice)
        continue
    if ans == u"Save as an Excel plan instead":
        save_plan()
    break

def learn_after_apply():
    """Offer to remember the naming system learned from the names just applied."""
    import collections
    try:
        import poche_store as store
        current = store.load_system(doc)
    except Exception:
        return
    param = (current or {}).get(u"stage_parameter", u"Stage")
    pairs = []
    for c in changes:
        if c.status != u"ok" or not c.renames:
            continue
        s_ = sets.get(c.id)
        st = collections.Counter()
        try:
            for v in s_.Views:
                p_ = v.LookupParameter(param) if isinstance(v, DB.ViewSheet) else None
                val = p_.AsString() if p_ is not None else None
                if val:
                    st[val] += 1
        except Exception:
            pass
        pairs.append((c.new, dict(st)))
    learned, n = N.learn_system(pairs, current, param)
    if n < 3:
        return
    codes = u", ".join(c[u"code"] for c in learned.get(u"codes", []))
    ask = (u"Update this project's naming system from these names?" if current
           else u"Remember this naming as the project's system?")
    ans = forms.alert(ask, sub_msg=u"Learned from %d names.\nCodes: %s\nKinds: %s\n"
                      u"Create from Revision will then suggest names the same way. "
                      u"You can review it any time in Print Sets > Naming System." %
                      (n, codes, u", ".join(k[u"kind"] for k in learned.get(u"kinds", []))),
                      options=[u"Save it into the model", u"Not now"], warn_icon=False)
    if ans == u"Save it into the model":
        store.save_system(doc, learned)


if result:
    render(u"Organize", result)
    forms.alert(result, warn_icon=result.startswith(u"Nothing was changed"))
    if result.startswith(u"Done"):
        learn_after_apply()
