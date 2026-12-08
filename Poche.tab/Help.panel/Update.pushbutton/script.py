# -*- coding: utf-8 -*-
"""Update Poché to the latest version on GitHub.

Runs pyRevit's own command:  pyrevit extensions update Poche
(a git pull of this extension), then asks you to Reload.
A copy installed by hand from a folder is not a git copy: it updates when
that folder's files change.
"""
__title__ = "Update"
__doc__ = "Get the latest Poché from GitHub, then Reload."

import os
from pyrevit import forms
import poche_ui as ui

EXT_NAME = "Poche"

here = os.path.dirname(os.path.abspath(__file__))
ext_dir = here
while ext_dir and not ext_dir.lower().endswith(".extension"):
    up = os.path.dirname(ext_dir)
    if up == ext_dir:
        ext_dir = None
        break
    ext_dir = up

if not ext_dir or not os.path.isdir(os.path.join(ext_dir, ".git")):
    forms.alert(u"This Poché was installed from a folder, not from GitHub.",
                sub_msg=u"It updates when the files in that folder change. Use pyRevit > Reload to pick them up.",
                warn_icon=False, exitscript=True)


def find_cli():
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = os.path.join(d, "pyrevit.exe")
        if os.path.isfile(p):
            return p
    for p in (os.path.expandvars(r"%APPDATA%\pyRevit-Master\bin\pyrevit.exe"),
              os.path.expandvars(r"%ProgramData%\pyRevit-Master\bin\pyrevit.exe"),
              os.path.expandvars(r"%ProgramFiles%\pyRevit CLI\pyrevit.exe")):
        if os.path.isfile(p):
            return p
    return None


cli = find_cli()
if not cli:
    forms.alert(u"pyRevit's command-line tool was not found.",
                sub_msg=u"Run Install-Poche.bat again to update.", exitscript=True)

from System.Diagnostics import Process, ProcessStartInfo
psi = ProcessStartInfo(cli, u"extensions update %s" % EXT_NAME)
psi.UseShellExecute = False
psi.RedirectStandardOutput = True
psi.RedirectStandardError = True
psi.CreateNoWindow = True
proc = Process.Start(psi)
text = proc.StandardOutput.ReadToEnd() + proc.StandardError.ReadToEnd()
proc.WaitForExit()

if proc.ExitCode == 0:
    forms.alert(u"Poché is up to date.", sub_msg=u"Click pyRevit > Reload to load the new version.",
                warn_icon=False)
else:
    forms.alert(u"The update did not finish.", sub_msg=text.strip()[-800:] or u"No details from pyRevit.")
