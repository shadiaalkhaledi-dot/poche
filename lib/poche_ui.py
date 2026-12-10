# -*- coding: utf-8 -*-
"""Poché UI kit: the shared look for every Poché output window.

Follows claude/Poche_Style_Guide.md (Revit Families project).
Plain CSS only: the pyRevit output window may be an older browser engine,
so no CSS variables, no CSS grid and no flex `gap` (margins instead).
Works on IronPython 2.7 and CPython 3.
"""

import os

# ---- tokens ---------------------------------------------------------------
PAPER = "#f5f4f0"
CARD = "#fffdf9"
INK = "#1b2430"
TEXT2 = "#5d6168"
TEXT3 = "#8a8e95"
LABEL = "#6b6f76"
HAIR = "#e6e0d7"

MATERIALS = {
    "help": "#e0960f",      # Brass
    "sheets": "#c4552d",    # Terracotta
    "families": "#2a8c7e",  # Verdigris
    "views": "#3563b5",     # Blueprint
    "lab": "#9a9ea5",       # Draft
}
STATUS = {"ok": "#9fb8a3", "attention": "#e0960f", "blocked": INK, "none": "#c9c4bb"}

FONT_LINK = ("https://fonts.googleapis.com/css2?family=Jost:wght@400;500"
             "&family=Lexend:wght@300;400;500;600&display=swap")

CSS = u"""
body { margin:0 !important; background:#f7f6f3;
  color:#1b2430; font-family:Lexend,'Segoe UI',Arial,sans-serif; font-weight:300; }
.dt-page { max-width:760px; margin:0 auto; padding:40px 32px 32px 32px; }
.dt-grid { display:flex; align-items:center; margin-bottom:26px; }
.dt-bub { width:24px; height:24px; line-height:24px; border-radius:50%; border:1px solid #a9a49b;
  background:#f5f4f0; text-align:center; font-family:Jost,'Segoe UI',sans-serif; font-size:11px;
  font-weight:500; color:#6b6f76; flex-shrink:0; }
.dt-gl { flex-grow:1; border-top:1px dashed #b9b4ab; }
.dt-eyebrow { display:inline-block; font-family:Jost,'Segoe UI',sans-serif; font-size:12px;
  font-weight:500; letter-spacing:.24em; color:#6b6f76; padding-bottom:6px;
  border-bottom:2px solid ACCENT; margin-bottom:10px; text-transform:uppercase; }
.dt-h1 { font-size:34px; font-weight:500; margin:0 0 8px 0; color:#1b2430; }
.dt-sub { font-size:15px; color:#5d6168; margin:0 0 28px 0; }
.dt-card { background:#fffdf9; border:1px solid #e6e0d7; border-radius:14px;
  box-shadow:0 10px 30px rgba(27,36,48,.06); margin-bottom:28px; }
.dt-stats { display:flex; }
.dt-stat { flex:1; padding:18px 20px; border-right:1px solid #efe9e1; }
.dt-stat:last-child { border-right:none; }
.dt-num { font-size:30px; font-weight:300; color:#1b2430; }
.dt-lab { font-family:Jost,'Segoe UI',sans-serif; font-size:11px; letter-spacing:.2em;
  color:#6b6f76; text-transform:uppercase; margin-top:4px; }
.dt-label { font-family:Jost,'Segoe UI',sans-serif; font-size:12px; font-weight:500;
  letter-spacing:.24em; color:#6b6f76; text-transform:uppercase; margin:0 0 10px 0; }
.dt-row { display:flex; align-items:center; padding:14px 0; border-top:1px solid #e6e0d7; }
.dt-rows { border-bottom:1px solid #e6e0d7; margin-bottom:28px; }
.dt-ico { width:30px; flex-shrink:0; margin-right:16px; }
.dt-main { flex-grow:1; min-width:0; }
.dt-title { font-family:Jost,'Segoe UI',sans-serif; font-size:14px; font-weight:500;
  letter-spacing:.16em; color:#1b2430; text-transform:uppercase; }
.dt-meta { font-size:13px; color:#5d6168; margin-top:3px; }
.dt-right { font-size:13px; color:#5d6168; margin-left:16px; white-space:nowrap; }
.dt-dot { display:inline-block; width:7px; height:7px; border-radius:50%; margin-right:7px;
  vertical-align:middle; }
.dt-sheets { margin:0 0 14px 46px; padding:4px 16px; background:#fffdf9;
  border:1px solid #e6e0d7; border-radius:10px; font-size:13px; }
.dt-sheet { padding:6px 0; border-top:1px solid #f0ebe3; }
.dt-sheet:first-child { border-top:none; }
.dt-sn { display:inline-block; width:80px; font-weight:500; }
.dt-pre { padding:16px 18px; font-family:Consolas,monospace; font-size:12px; line-height:1.6;
  color:#3d434b; white-space:pre-wrap; }
.dt-chev { width:16px; flex-shrink:0; color:#8a8e95; font-size:12px; }
.dt-row:hover .dt-title { color:#000; }
.dt-foot { text-align:center; font-size:12px; color:#8a8e95; margin-top:8px; }
.dt-page a { color:#1b2430; }
"""

# ---- glyphs (24 grid, see style guide section 7) ---------------------------
GLYPHS = {
    "inventory": ('M4 10l8-4 8 4-8 4z|M4 13l8 4 8-4M4 16l8 4 8-4', 'M13.5 11.2l3.5-1.7', False),
    "rename": ('M3 13l8-4 8 4-8 4z|M7 13.2l4-2', 'M20 4v9M18.5 4h3M18.5 13h3', False),
    "sources": ('M12 8L4 5v12l8 3 8-3V5z|M12 8v12', 'M15.5 7.2v5l1.2-.9 1.2.4v-5.1', False),
    "about": ('M3 18h18|M12 4v2', 'M8.5 9h7L12 15z', True),
    "sheet": ('M4 12l8-4 8 4-8 4z', '', False),
    "revisions": ('M5 10a2.2 2.2 0 0 1 3.5-2.5 2.2 2.2 0 0 1 4-1 2.2 2.2 0 0 1 4 1 2.2 2.2 0 0 1 2.5 3.5 2.2 2.2 0 0 1-1 4 '
                  '2.2 2.2 0 0 1-3.5 2.5 2.2 2.2 0 0 1-4 0 2.2 2.2 0 0 1-3.5-2.5 2.2 2.2 0 0 1-2-5z',
                  'M12 9.5l2.5 4.5h-5z', True),
}


def _esc(t):
    t = u"" if t is None else t
    try:
        t = unicode(t)  # noqa: F821  (IronPython)
    except NameError:
        t = str(t)
    return t.replace(u"&", u"&amp;").replace(u"<", u"&lt;").replace(u">", u"&gt;")


esc = _esc


def glyph(name, accent, size=24, empty=False):
    ink, act, tint = GLYPHS[name]
    if empty:
        return (u'<svg width="%d" height="%d" viewBox="0 0 24 24" fill="none" stroke="#9a9ea5" '
                u'stroke-width="1.2" stroke-dasharray="2 2" stroke-linejoin="round">'
                u'<path d="M4 12l8-4 8 4-8 4z"/></svg>' % (size, size))
    paths = u"".join(u'<path d="%s" stroke="%s"/>' % (p, INK) for p in ink.split("|"))
    if act:
        fill = u' fill="%s" fill-opacity="0.18"' % accent if tint else u""
        paths += u'<path d="%s" stroke="%s" stroke-width="1.5"%s/>' % (act, accent, fill)
    return (u'<svg width="%d" height="%d" viewBox="0 0 24 24" fill="none" stroke-width="1.2" '
            u'stroke-linecap="round" stroke-linejoin="round">%s</svg>' % (size, size, paths))


def dot(status):
    return u'<span class="dt-dot" style="background:%s"></span>' % STATUS.get(status, STATUS["none"])


def setup(output, title, section="sheets", width=900):
    """Apply the Poché theme to a pyRevit output window."""
    accent = MATERIALS.get(section, INK)
    output.set_title(title)
    try:
        output.set_width(width)
    except Exception:
        pass
    try:  # web fonts are a bonus; Segoe UI is the fallback
        output.inject_to_head("link", "", {"rel": "stylesheet", "href": FONT_LINK})
    except Exception:
        pass
    output.add_style(CSS.replace("ACCENT", accent))
    return accent


def grid_bubbles(letters="ABCD"):
    parts = [u'<span class="dt-bub">%s</span>' % l for l in letters]
    return u'<div class="dt-grid">' + u'<span class="dt-gl"></span>'.join(parts) + u'</div>'


def header(eyebrow, title, subtitle):
    # Poché mark: a wall cut in plan, its poché filled, with an opening
    level = (u'<svg width="18" height="10" viewBox="0 0 18 10" stroke="%s" '
             u'stroke-width="1" style="margin-right:10px;vertical-align:middle">'
             u'<rect x="0.5" y="3" width="6.5" height="4" fill="%s"/>'
             u'<rect x="11" y="3" width="6.5" height="4" fill="%s"/></svg>'
             % (INK, MATERIALS["help"], MATERIALS["help"]))
    return (grid_bubbles() +
            u'<div class="dt-eyebrow">%sPOCHÉ · %s</div>' % (level, _esc(eyebrow)) +
            u'<h1 class="dt-h1">%s</h1><p class="dt-sub">%s</p>' % (_esc(title), _esc(subtitle)))


def stats(items):
    """items: list of (number, label, status or None)."""
    cells = []
    for num, lab, st in items:
        d = dot(st) if st else u""
        cells.append(u'<div class="dt-stat"><div class="dt-num">%s%s</div>'
                     u'<div class="dt-lab">%s</div></div>' % (_esc(num), (u" " + d) if d else u"", _esc(lab)))
    return u'<div class="dt-card dt-stats">%s</div>' % u"".join(cells)


def footer(api_calls):
    return (u'<div class="dt-foot">Uses %s · checked against Revit API 25.5 '
            u'(dll2llm, 8 Dec 2026)</div>' % _esc(u", ".join(api_calls)))


def exchange_dir(script_file):
    """Where snapshots and plans live.

    1. POCHE_EXCHANGE environment variable, if set
    2. an 'exchange' folder next to Poche.extension (a local, hand-installed copy)
    3. otherwise  <user>\\Poche\\exchange  (installed from GitHub into pyRevit's folder)
    """
    env = os.environ.get("POCHE_EXCHANGE")
    if env:
        path = env
    else:
        d = os.path.dirname(os.path.abspath(script_file))
        while d and not d.lower().endswith(".extension"):
            parent = os.path.dirname(d)
            if parent == d:
                d = None
                break
            d = parent
        sibling = os.path.join(os.path.dirname(d), "exchange") if d else None
        if sibling and os.path.isdir(sibling):
            path = sibling
        else:
            path = os.path.join(os.path.expanduser("~"), "Poche", "exchange")
    if not os.path.isdir(path):
        os.makedirs(path)
    return path
