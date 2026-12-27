# -*- coding: utf-8 -*-
"""Sheets > Keynotes. First step: a test on a copy.

The keynote window will change your Excel through the Excel on this computer. This test tries that inside Revit before
any real file is touched: it copies the Excel you pick into Poché's own folder and changes only the copy.

No Revit API is used and no transaction is opened. Excel: see lib/poche_keynotes_excel.py.
"""
__title__ = "Keynotes"
__doc__ = (u"Tests how Poché will change your keynote Excel, on a copy it makes itself. The Excel you pick is only read.\n\n"
           u"Use when: before the keynote window is switched on.\nChanges in the model: none.")

import io
import os

from pyrevit import forms, script
import poche_dialogs as D
import poche_keynotes_try as T
import poche_ui as ui

EYE = u"Keynotes"
home = os.path.join(ui.exchange_dir(__file__), "keynotes")

if D.choose(u"Test Keynotes on a copy", [
        (u"go", u"Pick a keynote Excel", u"Poch\u00e9 copies it, adds two test notes and changes one, only in the copy.")],
        message=u"This checks that Poch\u00e9 can change your Excel without breaking it. Your own file is only read. "
                u"It can take up to a minute.", eyebrow=EYE) != u"go":
    script.exit()
path = forms.pick_file(files_filter=u"Keynote Excel (*.xlsm;*.xlsx)|*.xlsm;*.xlsx")
if not path:
    script.exit()

report = T.run(path, home)
saved = os.path.join(report.folder, u"Report.txt")
with io.open(saved, "w", encoding="utf-8", newline=u"") as f:
    f.write(report.as_text())

out = script.get_output()
ui.setup(out, u"Poch\u00e9 \u00b7 Keynotes", "sheets")
passed = len([1 for s, _, _ in report.lines if s])
rows = u"".join(u'<div class="dt-row"><div class="dt-main"><div class="dt-title">%s</div><div class="dt-meta">%s</div></div>'
                u'<div class="dt-right">%s%s</div></div>' % (ui.esc(what), ui.esc(more), ui.dot("ok" if s else "blocked"),
                                                            u"Pass" if s else u"Fail") for s, what, more in report.lines)
out.print_html(u'<div class="dt-page">%s%s<div class="dt-label">Checks</div><div class="dt-rows">%s</div></div>' % (
    ui.header(u"Keynotes", u"All checks passed" if report.good() else u"Something failed",
              u"Everything was done on a copy. %d seconds." % report.seconds),
    ui.stats([(passed, u"Passed", "ok"), (len(report.lines) - passed, u"Failed", None)]), rows))
if D.confirm(u"All checks passed" if report.good() else u"Something failed",
             u"The copy and the report are in one folder. Your own Excel was only read.",
             yes=u"Open the folder", no=u"Close", detail=saved, eyebrow=EYE):
    os.startfile(report.folder)
