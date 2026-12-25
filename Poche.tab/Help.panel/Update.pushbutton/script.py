# -*- coding: utf-8 -*-
"""Update Poché to the latest version on GitHub.

Runs pyRevit's own command:  pyrevit extensions update Poche
(a git pull of this extension), then asks you to Reload.
A copy installed by hand from a folder is not a git copy: it updates when
that folder's files change.
"""
__title__ = "Update"
__doc__ = (u"Gets the latest Poché.\n\nUse when: a colleague says there's a new version.\nChanges in the model: nothing. Click pyRevit > Reload afterwards.")

import os
import poche_dialogs as D
from pyrevit import forms, script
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
    D.notice(u"Updates come from the shared folder", u"This Poch\u00e9 was installed from a folder. It updates when "
             u"that folder changes: click pyRevit > Reload to pick up the latest.", eyebrow=u"Help", section="help")
    script.exit()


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
    D.notice(u"pyRevit's command line was not found", u"Run Add-Poche-to-Revit.bat again to update.",
             eyebrow=u"Help", section="help")
    script.exit()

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
    D.notice(u"Poch\u00e9 is up to date", u"Click pyRevit > Reload to load the new version.",
             eyebrow=u"Help", section="help")
elif u"authentication" in text.lower():
    D.notice(u"This copy can't sign in to GitHub", u"Nothing changed. Poch\u00e9 is private on GitHub, and pyRevit has no "
             u"sign-in for it. Get the update with GitHub Desktop instead: open it, pick Poche.extension, click Fetch origin, "
             u"then Pull origin. Then click pyRevit > Reload.", detail=ext_dir, eyebrow=u"Help", section="help")
else:
    D.notice(u"The update did not finish", u"Nothing changed.", detail=text.strip()[-800:] or u"No details from pyRevit.",
             eyebrow=u"Help", section="help")
