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


# ---- is there a newer Poché? ----------------------------------------------------------------------
# Git asks GitHub by itself in the background, and leaves the answer in a file. Revit never waits for it.
# A Poché button that is clicked later reads the file and says so.
try:
    import poche_outside
    poche_outside.look_for_newer(os.path.dirname(os.path.abspath(__file__)), poche_outside.answer_file())
except Exception:
    pass   # no Git, or not in Revit: nobody is told, and Help > Update still works


# ---- panel-name line (the design board's coloured line above each panel name) ----------------
# pyRevit's bundle.yaml can only FILL the panel-name bar. Revit's ribbon (AdWindows) takes any WPF
# brush for that bar, so Poché paints a gradient that is the material colour for the top few pixels
# and clear below: it reads as a line, not a fill. Applied once Revit is idle, after pyRevit has built
# the tab (pyRevit's own bundle.yaml colours are applied before that, so this wins). If anything fails,
# the light fill from bundle.yaml stays as the fallback.
# AdWindows: ComponentManager.Ribbon.Tabs, RibbonTab.Panels, RibbonPanel.Source.Title,
# RibbonPanel.CustomPanelTitleBarBackground (the property pyRevit's own ribbon code sets).
PANEL_LINES = {u"Help": u"#E0960F", u"Sheets": u"#C4552D", u"Rooms": u"#3563B5",
               u"Families": u"#2A8C7E", u"Lab": u"#9A9EA5"}
LINE_SHARE = 0.11      # of the bar's height: about 2.5 px on a standard ribbon


def _brush(hexcolor):
    from System.Windows.Media import LinearGradientBrush, GradientStop, Color, ColorConverter
    from System.Windows import Point
    c = ColorConverter.ConvertFromString(hexcolor)
    clear = Color.FromArgb(0, c.R, c.G, c.B)
    b = LinearGradientBrush()
    b.StartPoint, b.EndPoint = Point(0, 0), Point(0, 1)
    for col, at in ((c, 0.0), (c, LINE_SHARE), (clear, LINE_SHARE), (clear, 1.0)):
        b.GradientStops.Add(GradientStop(col, at))
    b.Freeze()
    return b


def _apply_panel_lines():
    from Autodesk.Windows import ComponentManager
    for tab in ComponentManager.Ribbon.Tabs:
        if (tab.Title or u"").replace(u"é", u"e").lower() != u"poche":
            continue
        for panel in tab.Panels:
            try:
                col = PANEL_LINES.get(panel.Source.Title)
                if col:
                    panel.CustomPanelTitleBarBackground = _brush(col)
            except Exception:
                pass


def _schedule_panel_lines():
    import clr
    for a in ("AdWindows", "PresentationCore", "PresentationFramework", "WindowsBase"):
        clr.AddReference(a)
    from Autodesk.Windows import ComponentManager
    from System import Action
    from System.Windows.Threading import DispatcherPriority
    ComponentManager.Ribbon.Dispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, Action(_apply_panel_lines))


try:
    _schedule_panel_lines()
except Exception:
    pass   # no ribbon yet or not in Revit: the bundle.yaml fill stays
