# -*- coding: utf-8 -*-
"""The Update button in real IronPython, with a made-up git.exe or pyrevit.exe. Started by tests/test_update.py.

    ipy run_update.py <Update script.py inside a made-up Poche.extension> <seconds to wait> <out.json>"""
import io
import json
import sys
import time
import types

import clr
clr.AddReference("System.Diagnostics.Process")       # pyRevit has it loaded already

path, limit, out = sys.argv[1:4]
said, waited = [], []


def wait(title, finished, message=None, limit=0, **kw):
    began = time.time()
    while time.time() - began < float(sys.argv[2]):
        began_look = time.time()
        ended = finished()
        waited.append(time.time() - began_look)
        if ended:
            return u"finished"
        time.sleep(0.05)
    return u"too long"


def leave():
    raise SystemExit()


dialogs, pyrevit, script = types.ModuleType("poche_dialogs"), types.ModuleType("pyrevit"), types.ModuleType("pyrevit.script")
dialogs.wait = wait
dialogs.notice = lambda title, message=None, detail=None, **kw: said.append([title, message, detail])
dialogs.confirm = lambda title, message=None, detail=None, **kw: said.append([title, message, detail]) or True
script.exit = leave
pyrevit.script = script
sys.modules.update({"poche_dialogs": dialogs, "pyrevit": pyrevit, "pyrevit.script": script})
import poche_outside
opened = []
poche_outside.window = lambda path, arguments: opened.append(poche_outside.command_line(path, arguments))
with io.open(path, encoding="utf-8") as f:
    code = compile(f.read().encode("utf-8"), path, "exec")
began = time.time()
try:
    exec(code, {"__file__": path, "__name__": "__main__"})
except SystemExit:
    pass
with io.open(out, "w", encoding="utf-8") as f:
    f.write(u"" + json.dumps({"said": said, "opened": opened, "slowest look": max(waited or [0]), "seconds": time.time() - began}, ensure_ascii=False))
