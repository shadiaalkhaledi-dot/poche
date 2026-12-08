# -*- coding: utf-8 -*-
"""Poché startup (pyRevit runs this when it loads the extension).

Keeps Poché for AutoCAD installed and current: copies cad/Poche.bundle into
%APPDATA%\\Autodesk\\ApplicationPlugins\\Poche.bundle when it is missing or older.
So installing Poché for Revit installs the AutoCAD half too, and Publish updates both.
Quiet and safe: does nothing without AutoCAD on this computer, never stops Revit loading.
"""
import os
import shutil


def _sync_autocad_bundle():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "cad", "Poche.bundle")
    appdata = os.environ.get("APPDATA") or ""
    autodesk = os.path.join(appdata, "Autodesk")
    if not (os.path.isdir(src) and os.path.isdir(autodesk)):
        return
    # only where AutoCAD is installed for this user (Revit alone also has an Autodesk folder)
    if not any(n.lower().startswith("autocad") and os.path.isdir(os.path.join(autodesk, n))
               for n in os.listdir(autodesk)):
        return
    dest = os.path.join(autodesk, "ApplicationPlugins", "Poche.bundle")
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        tgt = os.path.join(dest, rel) if rel != "." else dest
        if not os.path.isdir(tgt):
            os.makedirs(tgt)
        for f in files:
            a, b = os.path.join(root, f), os.path.join(tgt, f)
            try:
                if (not os.path.exists(b) or os.path.getsize(a) != os.path.getsize(b)
                        or os.path.getmtime(a) > os.path.getmtime(b) + 2):
                    shutil.copy2(a, b)
            except Exception:
                pass   # file in use (AutoCAD open): next Revit start catches up


try:
    _sync_autocad_bundle()
except Exception:
    pass
