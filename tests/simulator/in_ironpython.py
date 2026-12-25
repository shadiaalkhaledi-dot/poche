# -*- coding: utf-8 -*-
"""Run a recipe through the engine in real IronPython 2.7.12, the Python Poché has inside Revit.

    python in_ironpython.py <recipe.json> [<standards.json>]

Needs the .NET 8 SDK. The first run fetches IronPython from nuget.org. The simulator normally only
imitates IronPython's habits; this uses the real thing, so a script that can't run there shows up here."""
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
BUILT = os.path.join(tempfile.gettempdir(), "poche-ironpython")


def console():
    """the IronPython console, built once outside the repository. None without the .NET SDK."""
    if shutil.which("dotnet") is None:
        return None
    path = os.path.join(BUILT, "out", "ipy.dll")
    if not os.path.isfile(path):
        shutil.rmtree(BUILT, ignore_errors=True)
        shutil.copytree(SOURCE, BUILT)
        done = subprocess.run(["dotnet", "build", "-v", "q", "-o", "out"], cwd=BUILT, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True,
                              env=dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1"))
        if done.returncode:
            raise RuntimeError(done.stdout[-2000:])
    return path


def reports(recipe, standards):
    """the reports of every family of a recipe, from real IronPython."""
    folder, work = simulate.data_folder(), tempfile.mkdtemp()
    job, out = os.path.join(work, "job.json"), os.path.join(work, "out.json")
    try:
        with io.open(job, "w", encoding="utf-8") as f:
            f.write(json.dumps({"recipe": recipe, "standards": standards,
                                "calls": os.path.join(folder, "revit-2025-calls.json"),
                                "templates": os.path.join(folder, "templates.json")}))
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
