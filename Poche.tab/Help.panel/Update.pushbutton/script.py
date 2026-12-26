# -*- coding: utf-8 -*-
"""Update Poché to the latest version on GitHub.

Runs  git pull --ff-only  in this extension's folder, or without Git on this
computer pyRevit's own command:  pyrevit extensions update Poche
Then asks you to Reload. It runs outside
Revit, in a window with a Stop button and a time limit, so a slow network or
a sign-in question can't freeze Revit.
A copy installed by hand from a folder is not a git copy: it updates when
that folder's files change.
"""
__title__ = "Update"
__doc__ = (u"Gets the latest Poché.\n\nUse when: a colleague says there's a new version.\nChanges in the model: nothing. Click pyRevit > Reload afterwards.")

import os
import poche_dialogs as D
import poche_outside as outside
from pyrevit import script

EXT_NAME = "Poche"
LIMIT = 120                                          # seconds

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


def find(name, places):
    for d in os.environ.get("PATH", "").split(os.pathsep) + [os.path.expandvars(p) for p in places]:
        if d and os.path.isfile(os.path.join(d, name)):
            return os.path.join(d, name)
    return None


# Git first: it stops when it can't go straight ahead, and it never overwrites a change made here
tool, how = find("git.exe", (r"%ProgramFiles%\Git\cmd", r"%LOCALAPPDATA%\Programs\Git\cmd")), u'-C "%s" pull --ff-only' % ext_dir
if not tool:
    tool, how = find("pyrevit.exe", (r"%APPDATA%\pyRevit-Master\bin", r"%ProgramData%\pyRevit-Master\bin",
                                     r"%ProgramFiles%\pyRevit CLI")), u"extensions update %s" % EXT_NAME
if not tool:
    D.notice(u"Neither Git nor pyRevit's command line was found", u"Run Add-Poche-to-Revit.bat again to update.",
             eyebrow=u"Help", section="help")
    script.exit()


def say(title, message, detail=None):
    D.notice(title, message, detail=detail, eyebrow=u"Help", section="help")


def by_window(title, message, detail=None):
    """offers the same update in a window of its own, where the person sees what happens and what it asks."""
    if not D.confirm(title, message + u"\n\nTry again in a window of its own? It runs beside Revit, so Revit keeps working. "
                     u"When it's done, close that window and click pyRevit > Reload.", yes=u"Try again", no=u"Not now",
                     detail=detail, eyebrow=u"Help", section="help"):
        return
    try:
        outside.window(tool, how)
    except Exception as ex:
        say(u"The window didn't open", u"Nothing changed.", u"%s" % ex)


before = outside.commit(ext_dir)
try:
    job = outside.Job(tool, how)
except Exception as ex:
    say(u"The update could not start", u"Nothing changed.", u"%s" % ex)
    script.exit()

ended = D.wait(u"Getting the latest Poch\u00e9", job.finished, u"This usually takes a few seconds. Revit waits for this window, "
               u"and you can stop it.", limit=LIMIT, eyebrow=u"Help", section="help")
if not job.finished():                               # stopped by hand, too long, or the window failed
    job.stop()
    why = {None: u"You stopped it.", u"too long": u"There was no answer in %d minutes, so it was stopped." % (LIMIT // 60)}.get(
        ended, u"Its window failed, so it was stopped.")
    lock = os.path.join(ext_dir, ".git", "index.lock")
    by_window(u"The update was stopped", why, None if not os.path.isfile(lock) else
              u"It left a file behind. Delete it first, or the next update can't start:\n%s" % lock)
    script.exit()

text, after = job.text(), outside.commit(ext_dir)
if job.code() == 0 and before and after and before != after:
    say(u"Poch\u00e9 is updated", u"Click pyRevit > Reload to load the new version.", u"%s to %s" % (before[:7], after[:7]))
elif job.code() == 0:
    say(u"Nothing new came in", u"This copy most likely has the latest already.", text[-800:] or None)
elif u"authentication" in text.lower() or u"could not read username" in text.lower():
    by_window(u"This copy can't sign in to GitHub", u"Nothing changed.", text[-800:])
else:
    by_window(u"The update did not finish", u"The answer is below.", text[-800:] or u"No details.")
