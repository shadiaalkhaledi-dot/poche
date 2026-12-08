# -*- coding: utf-8 -*-
"""Print Sets > Naming System.

This project's print-set naming system: codes per workstream (matched from
a sheet parameter such as Stage, or from keywords in a revision description),
kinds (PCN, SI, default ISS) and the pattern  {CODE} {KIND} - {ITEM}.
It is DEFINED BY A PERSON (Poché never guesses it): fill in the Excel
template, or load a system file. It is then stored inside the model
(Extensible Storage), syncs with it, and every project keeps its own.
"""
__title__ = "Naming\nSystem"
__doc__ = "Define or edit this project's print-set naming system (in Excel); stored in the model."

import os
import collections

from pyrevit import revit, DB, script, forms
import poche_ui as ui
import poche_naming as N
import poche_store as store
import poche_xlsx as X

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
    html.append(ui.footer([u"Extensible Storage (DataStorage, Schema, Entity)"]))
    html.append(u'</div>')
    out.print_html(u"".join(html))


def confirm_save(system, what):
    render(system, u"Check the system", what)
    ans = forms.alert(u"Save this naming system into the model?",
                      sub_msg=u"It is stored inside this project and syncs with it.",
                      options=[u"Save into the model", u"Edit in Excel first", u"Cancel"], warn_icon=False)
    if ans == u"Save into the model":
        store.save_system(doc, system)
        render(system, u"Naming system saved", u"Create from Revision now names new sets with it.")
    elif ans == u"Edit in Excel first":
        edit_in_excel(system)


def edit_in_excel(system):
    X.write_table(xls, N.SYSTEM_HEADERS, N.system_rows(system),
                  widths={0: 13, 1: 10, 2: 34, 3: 58, 4: 24, 5: 10},
                  dropdowns={0: N.TYPE_CHOICES, 5: [u"yes", u"no"]})
    try:
        from System.Diagnostics import Process, ProcessStartInfo
        psi = ProcessStartInfo(xls)
        psi.UseShellExecute = True
        Process.Start(psi)
    except Exception:
        pass
    forms.alert(u"Edit the codes in Excel and save.",
                sub_msg=u"Then run Naming System again and choose 'Load the edited Excel'.\n" + xls,
                warn_icon=False)


def load_excel(base):
    path = xls if os.path.isfile(xls) else forms.pick_file(file_ext="xlsx", init_dir=ex)
    if not path:
        return None
    headers, rows = X.read_table(path)
    return N.system_from_rows(rows, base)


current = store.load_system(doc)
if current:
    render(current, u"Naming system", u"This project's system, stored in the model.")
    opts = [u"Edit in Excel", u"Load the edited Excel", u"Remove the system from this model"]
else:
    render(None, u"No naming system yet", u"This project has no print-set naming system. Pick how to start.")
    opts = []
    if os.path.isfile(prepared):
        opts.append(u"Use the prepared system (%s)" % os.path.basename(prepared))
    opts += [u"Start from the blank Excel template", u"Load the filled-in template",
             u"Load a system file (.json or .xlsx)"]

ans = forms.alert(u"Poché · Naming System", sub_msg=u"Project: %s" % doc.Title, options=opts, warn_icon=False)
if not ans:
    script.exit()
if ans.startswith(u"Use the prepared"):
    import io
    with io.open(prepared, "r", encoding="utf-8") as f:
        confirm_save(N.loads(f.read()), u"Prepared for this project.")
elif ans == u"Start from the blank Excel template":
    X.write_table(xls, N.SYSTEM_HEADERS, N.template_rows(),
                  widths={0: 13, 1: 10, 2: 34, 3: 58, 4: 24, 5: 10},
                  dropdowns={0: N.TYPE_CHOICES, 5: [u"yes", u"no"]})
    try:
        from System.Diagnostics import Process, ProcessStartInfo
        psi = ProcessStartInfo(xls)
        psi.UseShellExecute = True
        Process.Start(psi)
    except Exception:
        pass
    forms.alert(u"Fill in one 'code' row per workstream, adjust the kinds, save.",
                sub_msg=u"Then run Naming System again and choose 'Load the filled-in template'.\n" + xls,
                warn_icon=False)
elif ans == u"Load the filled-in template":
    s = load_excel(N.empty_system())
    if s and s.get(u"codes"):
        confirm_save(s, u"From the filled-in template.")
    else:
        forms.alert(u"No codes found in the template yet.", sub_msg=xls)
elif ans == u"Edit in Excel":
    edit_in_excel(current)
elif ans == u"Load the edited Excel":
    s = load_excel(current)
    if s:
        confirm_save(s, u"From the edited Excel.")
elif ans.startswith(u"Load a system file"):
    path = forms.pick_file(files_filter=u"Poché system (*.json;*.xlsx)|*.json;*.xlsx", init_dir=ex)
    if path:
        if path.lower().endswith(u".xlsx"):
            headers, rows = X.read_table(path)
            confirm_save(N.system_from_rows(rows, N.empty_system()), u"From " + os.path.basename(path))
        else:
            import io
            with io.open(path, "r", encoding="utf-8") as f:
                confirm_save(N.loads(f.read()), u"From " + os.path.basename(path))
elif ans.startswith(u"Remove"):
    if forms.alert(u"Remove this project's naming system?", yes=True, no=True):
        store.clear_system(doc)
        render(None, u"Removed", u"This project has no naming system now.")
