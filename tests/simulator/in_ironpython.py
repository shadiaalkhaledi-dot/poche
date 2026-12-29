# -*- coding: utf-8 -*-
"""Run a recipe through the engine in real IronPython 2.7.12, the Python Poché has inside Revit.

    python in_ironpython.py <recipe.json> [<standards.json>]

Needs the .NET 8 SDK. The first run fetches IronPython from nuget.org. The simulator normally only
imitates IronPython's habits; this uses the real thing, so a script that can't run there shows up here."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

import build_family
import poche_family_recipe as R
import simulate

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "ironpython")
BUTTON = os.path.join(HERE, "..", "..", "Poche.tab", "Families.panel", "Family Builder.pulldown",
                      "Build Family.pushbutton", "script.py")
BUILT = os.path.join(tempfile.gettempdir(), "poche-ironpython")


def console():
    """the IronPython console, built once outside the repository. None without the .NET SDK."""
    if shutil.which("dotnet") is None:
        return None
    with io.open(os.path.join(SOURCE, "Program.cs"), "rb") as f:
        built = os.path.join(BUILT, hashlib.sha256(f.read()).hexdigest()[:12])
    path = os.path.join(built, "out", "ipy.dll")
    if not os.path.isfile(path):
        shutil.rmtree(built, ignore_errors=True)
        shutil.copytree(SOURCE, built)
        done = subprocess.run(["dotnet", "build", "-v", "q", "-o", "out"], cwd=built, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True,
                              env=dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1"))
        if done.returncode:
            raise RuntimeError(done.stdout[-2000:])
    return path


def reports(recipe, standards, in_one_go=False, **revit):
    """the reports of every family of a recipe, from real IronPython. revit = settings of the simulated Revit, see standin.Sim.
    in_one_go = build and save all its small parts once more, as the button's one click does."""
    folder, work = simulate.data_folder(), tempfile.mkdtemp()
    templates = simulate.data()[1]
    job, out = os.path.join(work, "job.json"), os.path.join(work, "out.json")
    try:
        with io.open(job, "w", encoding="utf-8") as f:
            f.write(json.dumps({"set": in_one_go, "wall": in_one_go and templates["Generic Models"], "revit": revit, "recipe": recipe, "standards": standards, "folder": work, "button": BUTTON,
                                "calls": os.path.join(folder, "revit-2025-calls.json"),
                                "templates": dict((f["name"], build_family.template_of(templates, standards, f))
                                                  for f in recipe["families"])}))
        done = subprocess.run(["dotnet", console(), os.path.join(SOURCE, "run_engine.py"), job, out],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                              env=dict(os.environ, IPYPATH=";".join([build_family.LIB, HERE])))
        if done.returncode:
            raise RuntimeError(done.stdout[-3000:])
        with io.open(out, encoding="utf-8") as f:
            return json.load(f)
    finally:
        shutil.rmtree(work)


if __name__ == "__main__":
    if len(sys.argv) < 2 or console() is None:
        sys.exit(__doc__)
    for report in reports(R.load(sys.argv[1]), R.load(sys.argv[2] if len(sys.argv) > 2 else build_family.STANDARDS)):
        b = report["break"]
        print("%s: %s, %d test sizes%s" % (report["job"], report["result"], len(report["cases"]),
                                           ", broke at %s: %s" % (b["step"], b["error"]) if b else ""))
