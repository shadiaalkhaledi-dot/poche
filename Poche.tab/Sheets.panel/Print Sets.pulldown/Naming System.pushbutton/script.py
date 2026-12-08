# -*- coding: utf-8 -*-
"""Print Sets > Naming System.

This project's print-set naming system: codes per workstream (matched from
a sheet parameter such as Stage, or from keywords in a revision description),
kinds (PCN, SI, default ISS) and the pattern  {CODE} {KIND} - {ITEM}.
It is DEFINED BY A PERSON (Poché never guesses it), in one of two places:
  - an Excel template someone fills in (or a system file), or
  - a key schedule in the project, 'POCHÉ - NAMING SYSTEM', edited in Revit.
When the schedule exists it is the source of truth and is read live; the
system is also stored in the model (Extensible Storage). Every project keeps its own.

What it is for: Create from Revision and Organize show the codes and kinds
as one-click chips next to the name fields; typing anything else is always allowed.
"""
__title__ = "Naming\nSystem"
__doc__ = (u"Defines this project's print set naming: codes and kinds (PCN, SI, IFC...), set up in Excel or in a Revit key schedule. They become one-click chips when naming sets.\n\nUse when: once per project, before Organize or Create from Revision.\nChanges in the model: stores the system; the schedule option adds a key schedule and 4 parameters.")

import os
import collections

from pyrevit import revit, DB, script, forms
import poche_ui as ui
import poche_naming as N
import poche_store as store
import poche_xlsx as X
import poche_dialogs as D
import poche_schedule as SCH

doc = revit.doc
out = script.get_output()
accent = ui.setup(out, u"Poché · Naming System", "sheets")
slug = u"".join(c if (c.isalnum() or c in u"-_") else u"_" for c in doc.Title)
ex = ui.exchange_dir(__file__)
prepared = os.path.join(ex, u"poche_system_%s.json" % slug)
xls = os.path.join(ex, u"poche_system_%s.xlsx" % slug)


def stage_counts(param):
    c = collections.Counter()
    for sh in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        if sh.IsPlaceholder:
            continue
        p = sh.LookupParameter(param)
        v = p.AsString() if p is not None else None
        if v:
            c[v] += 1
    return c


def render(system, title, sub):
    try:
        out.clear()
        ui.setup(out, u"Poché · Naming System", "sheets")
    except Exception:
        pass
    html = [u'<div class="dt-page">', ui.header(u"Print Sets", title, sub)]
    if system:
        html.append(u'<div class="dt-card"><div class="dt-pre">Pattern:  %s\nNumbers:  %s digits\n'
                    u'Codes come from: keywords in the revision description, else the sheets\' %s\n'
                    u'Kinds:    %s, otherwise %s</div></div>'
                    % (ui.esc(system.get(u"pattern")), system.get(u"pad"),
                       ui.esc(system.get(u"stage_parameter", u"Stage")),
                       ui.esc(u", ".join(k[u"kind"] for k in system.get(u"kinds", []))),
                       ui.esc(system.get(u"default_kind", u"ISS"))))
        rows = []
        for c in system.get(u"codes", []):
            meta = []
            if c.get(u"stages"):
                meta.append(u"%s: %s" % (system.get(u"stage_parameter", u"Stage"), u"; ".join(c[u"stages"])))
            if c.get(u"keywords"):
                meta.append(u"keywords: " + u"; ".join(c[u"keywords"]))
            fb = u" · fallback" if c.get(u"code") == system.get(u"fallback_code") else u""
            rows.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main">'
                        u'<div class="dt-title">%s</div><div class="dt-meta">%s</div></div>'
                        u'<div class="dt-right">%s%s</div></div>'
                        % (ui.glyph("inventory", accent), ui.esc(c.get(u"code")),
                           ui.esc(u" · ".join(meta)), ui.esc(c.get(u"name", u"")), fb))
        html.append(u'<div class="dt-label">Codes</div><div class="dt-rows">%s</div>' % u"".join(rows))
    html.append(ui.footer([u"Extensible Storage (DataStorage, Schema, Entity)", u"ViewSchedule.CreateKeySchedule"]))
    html.append(u'</div>')
    out.print_html(u"".join(html))


WIDTHS = {0: 13, 1: 10, 2: 34, 3: 58, 4: 24, 5: 10}
DROPS = {0: N.TYPE_CHOICES, 5: [u"yes", u"no"]}


def open_file(path):
    try:
        from System.Diagnostics import Process, ProcessStartInfo
        psi = ProcessStartInfo(path)
        psi.UseShellExecute = True
        Process.Start(psi)
    except Exception:
        pass


def open_schedule():
    vs = SCH.find_schedule(doc)
    if vs is not None:
        try:
            revit.uidoc.ActiveView = vs
        except Exception:
            pass


def write_schedule(rows, what):
    try:
        SCH.create_or_update(doc, rows)
        return True
    except Exception as e:
        D.notice(u"The schedule was not changed", what, detail=u"%s" % e, ok=u"Close")
        return False


def confirm_save(system, what):
    render(system, u"Check the system", what)
    has_sched = SCH.find_schedule(doc) is not None
    ans = D.choose(u"Save this naming system?", [
        (u"save", u"Save into the model",
         u"Also updates the project's naming schedule." if has_sched else u"Stored inside this project; syncs with it."),
        (u"excel", u"Edit in Excel first", None)],
        message=u"%d codes  \u00b7  %d kinds  \u00b7  %s. The full system is in the Poch\u00e9 window." % (
            len(system.get(u"codes", [])), len(system.get(u"kinds", [])), what), width=520)
    if ans == u"save":
        if has_sched and not write_schedule(N.system_rows(system), u"Saving the system into the schedule failed."):
            return
        store.save_system(doc, system)
        render(system, u"Naming system saved", u"Create from Revision and Organize now offer these codes and kinds.")
        D.notice(u"Naming system saved", u"Create from Revision and Organize now offer its codes and kinds as chips.")
    elif ans == u"excel":
        edit_in_excel(system)


def edit_in_excel(system):
    X.write_table(xls, N.SYSTEM_HEADERS, N.system_rows(system), widths=WIDTHS, dropdowns=DROPS)
    open_file(xls)
    D.notice(u"Edit it in Excel", u"Save the file, then run Naming System again and choose Load the edited Excel.",
             detail=xls)


def load_excel(base, path=None):
    path = path or (xls if os.path.isfile(xls) else forms.pick_file(file_ext="xlsx", init_dir=ex))
    if not path:
        return None
    headers, rows = X.read_table(path)
    return N.system_from_rows(rows, base)


def make_schedule(system):
    rows = N.system_rows(system) if system else N.template_rows()
    if not D.confirm(u"Create the naming schedule?",
                     u"Poch\u00e9 adds a key schedule, POCH\u00c9 - NAMING SYSTEM, that your team edits in Revit "
                     u"like any schedule. It adds four text project parameters (Poch\u00e9 Type, Name, Matches, "
                     u"Keywords). One undo step.", yes=u"Create the schedule"):
        return
    if write_schedule(rows, u"Creating the schedule failed."):
        if system:
            store.save_system(doc, system)
        open_schedule()
        D.notice(u"Naming schedule created", u"It is open now. One row per code or kind; Poch\u00e9 reads it every "
                 u"time a tool runs." + (u"" if system else u" Replace the CODE example row with your codes."))


current, source = SCH.current_system(doc)
has_sched = SCH.find_schedule(doc) is not None
if current:
    render(current, u"Naming system",
           u"Read live from the project's naming schedule." if source == u"schedule"
           else u"This project's system, stored in the model.")
    opts = []
    if has_sched:
        opts.append((u"open", u"Open the naming schedule", u"Edit codes and kinds right in Revit."))
    else:
        opts.append((u"sched", u"Create a naming schedule from it", u"So the team can edit it in Revit."))
    opts += [(u"excel", u"Edit in Excel", None),
             (u"loadx", u"Load the edited Excel", os.path.basename(xls) if os.path.isfile(xls) else None),
             (u"remove", u"Remove the system", None)]
else:
    render(None, u"No naming system yet", u"This project has no print-set naming system. A person defines it; "
           u"Poch\u00e9 never guesses one.")
    opts = []
    if os.path.isfile(prepared):
        opts.append((u"prepared", u"Use the prepared system", os.path.basename(prepared)))
    opts += [(u"sched", u"Define it in a schedule in this project", u"A key schedule the team edits in Revit."),
             (u"template", u"Start from the blank Excel template", u"Kinds are pre-listed; add one row per code."),
             (u"loadt", u"Load the filled-in template", os.path.basename(xls) if os.path.isfile(xls) else None),
             (u"file", u"Load a system file", u".json or .xlsx")]

ans = D.choose(u"Naming system", opts, width=540,
               message=u"Its codes and kinds show up as one-click chips when you name print sets. "
                       u"Typing anything else always works.")
if not ans:
    script.exit()
if ans == u"prepared":
    import io
    with io.open(prepared, "r", encoding="utf-8") as f:
        confirm_save(N.loads(f.read()), u"prepared for this project")
elif ans == u"sched":
    make_schedule(current)
elif ans == u"open":
    open_schedule()
elif ans == u"template":
    X.write_table(xls, N.SYSTEM_HEADERS, N.template_rows(), widths=WIDTHS, dropdowns=DROPS)
    open_file(xls)
    D.notice(u"Fill in the template", u"One code row per workstream; adjust the kinds; save. Then run Naming System "
             u"again and choose Load the filled-in template.", detail=xls)
elif ans == u"loadt":
    s = load_excel(N.empty_system())
    if s and s.get(u"codes"):
        confirm_save(s, u"from the filled-in template")
    elif s is not None:
        D.notice(u"No codes in the template yet", u"Add at least one row of type code.", detail=xls)
elif ans == u"excel":
    edit_in_excel(current)
elif ans == u"loadx":
    s = load_excel(current)
    if s:
        confirm_save(s, u"from the edited Excel")
elif ans == u"file":
    path = forms.pick_file(files_filter=u"Poché system (*.json;*.xlsx)|*.json;*.xlsx", init_dir=ex)
    if path:
        if path.lower().endswith(u".xlsx"):
            confirm_save(load_excel(N.empty_system(), path), u"from " + os.path.basename(path))
        else:
            import io
            with io.open(path, "r", encoding="utf-8") as f:
                confirm_save(N.loads(f.read()), u"from " + os.path.basename(path))
elif ans == u"remove":
    if D.confirm(u"Remove this project's naming system?",
                 u"The system stored in the model is removed." +
                 (u" The naming schedule stays; delete it in the Project Browser if you no longer want it."
                  if has_sched else u""), yes=u"Remove", danger=True):
        store.clear_system(doc)
        render(SCH.current_system(doc)[0], u"Removed", u"The stored system is gone.")
