"""
Poché for AutoCAD - Claude connector (MCP server "poche-autocad")  v0.1.0

The optional AI layer on top of Poché for AutoCAD. Claude talks to YOUR running
AutoCAD through ActiveX and calls the very same functions the ribbon button uses
(poche:scan, poche:export, poche:text-survey in Poche.lsp). Everything works
without it; this only lets Claude do the clicking and reading.

READ ONLY: it never changes or saves a drawing. The only file it writes is a
Poché rooms file (*_poche_rooms.csv), plus temporary result files.

Tools
  status()                  AutoCAD running? which drawing? Poché loaded? units
  drawings()                open drawings
  text_layers(drawing)      every layer with text: count + examples (find the room-number layer)
  pick_point(prompt)        the person clicks a point in AutoCAD; returns X, Y
  export_rooms(...)         writes the rooms file for Revit (Poché > Rooms from CAD > Place Rooms)
  read_rooms_file(path)     reads a rooms file back

Needs: pip install mcp pywin32   (install_poche_connector.ps1 does it)
"""
import csv
import io
import os
import tempfile
import time

import pythoncom
import win32com.client

try:                                   # mcp 1.x
    from mcp.server.fastmcp import FastMCP
except ImportError:                    # mcp 2.x
    try:
        from mcp.server.mcpserver import MCPServer as FastMCP
    except ImportError:
        from mcp.server import MCPServer as FastMCP

mcp = FastMCP("poche-autocad")
UNITS = {0: "unitless", 1: "inches", 2: "feet", 4: "millimetres", 5: "centimetres", 6: "metres"}


# ---- AutoCAD plumbing (same approach as an earlier script) ------------------------------
def _acad():
    pythoncom.CoInitialize()
    try:
        return win32com.client.GetActiveObject("AutoCAD.Application")
    except Exception:
        raise RuntimeError("AutoCAD is not running. Start AutoCAD and open the drawing first.")


def _retry(fn, *a, tries=40):
    for _ in range(tries):
        try:
            return fn(*a)
        except Exception as e:
            s = str(e).lower()
            if "rejected" in s or "busy" in s or "-2147418111" in s or "-2147417846" in s:
                time.sleep(0.5)
                continue
            raise
    raise RuntimeError("AutoCAD is busy (a dialog or prompt is open). Close it in AutoCAD, then try again.")


def _doc(name=""):
    acad = _acad()
    if not name:
        return acad.ActiveDocument
    for d in acad.Documents:
        if d.Name.lower() == os.path.basename(name).lower() or d.FullName.lower() == name.lower():
            return d
    raise RuntimeError("Drawing not open: %s" % name)


def _wait_idle(doc, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if int(_retry(doc.GetVariable, "CMDACTIVE")) == 0:
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def _s(v):
    """A Python string as an AutoLISP string literal."""
    return '"%s"' % str(v).replace("\\", "/").replace('"', '\\"')


def _lisp(doc, expr, timeout=120):
    """Evaluate AutoLISP in the drawing; the result comes back through a temp file."""
    tmp = os.path.join(tempfile.gettempdir(), "poche_mcp_%d.txt" % int(time.time() * 1000)).replace("\\", "/")
    code = ('(progn (setq poche-mcp-v (vl-catch-all-apply (quote (lambda () %s)))) '
            '(setq poche-mcp-f (open "%s" "w")) '
            '(write-line (if (vl-catch-all-error-p poche-mcp-v) (strcat "ERROR: " (vl-catch-all-error-message poche-mcp-v)) '
            '(vl-prin1-to-string poche-mcp-v)) poche-mcp-f) (close poche-mcp-f) (princ))\n') % (expr, tmp)
    _retry(doc.SendCommand, code)
    _wait_idle(doc, timeout)
    for _ in range(int(timeout * 4)):
        if os.path.exists(tmp):
            try:
                with io.open(tmp, encoding="utf-8", errors="ignore") as f:
                    txt = f.read().strip()
                if txt:
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass
                    if txt.startswith("ERROR: "):
                        raise RuntimeError(txt[7:])
                    return txt
            except RuntimeError:
                raise
            except Exception:
                pass
        time.sleep(0.25)
    raise RuntimeError("No answer from AutoCAD (is a prompt waiting? press Esc in AutoCAD).")


def _need_poche(doc):
    if _lisp(doc, '(if poche:export "yes" "no")', 20).strip('"') != "yes":
        raise RuntimeError("Poché for AutoCAD is not loaded in this drawing. Install Poche.bundle "
                           "(Add-Poche-to-AutoCAD) and restart AutoCAD, or APPLOAD Poche.lsp.")


def _pattern(example):
    """'B12C01' -> '@##@##' (wcmatch), same rule as poche:pattern."""
    out = ""
    for c in example:
        if c.isdigit():
            out += "#"
        elif c.isalpha():
            out += "@"
        elif c in ".*?~[]-,`#@":
            out += "`" + c
        else:
            out += c
    return out


# ---- tools ---------------------------------------------------------------------------
@mcp.tool()
def status() -> dict:
    """Is AutoCAD running, which drawing is active, its units, and is Poché for AutoCAD loaded."""
    try:
        doc = _doc()
        u = int(_retry(doc.GetVariable, "INSUNITS"))
        try:
            _need_poche(doc)
            loaded = True
        except Exception:
            loaded = False
        return {"autocad": True, "drawing": doc.FullName or doc.Name, "units": UNITS.get(u, str(u)),
                "poche_loaded": loaded}
    except Exception as e:
        return {"autocad": False, "error": str(e)}


@mcp.tool()
def drawings() -> list:
    """The drawings open in AutoCAD."""
    return [{"name": d.Name, "path": d.FullName} for d in _acad().Documents]


@mcp.tool()
def text_layers(drawing: str = "") -> list:
    """Every layer that holds text (model space and inside blocks): how many texts and up to 6 examples.
    Use it to find which layer carries the room numbers and room names. Read only."""
    doc = _doc(drawing)
    _need_poche(doc)
    out = os.path.join(tempfile.gettempdir(), "poche_text_layers.csv")
    _lisp(doc, "(poche:text-survey %s)" % _s(out), 600)
    with io.open(out, encoding="utf-8", errors="ignore") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["count"] = int(r["count"])
    return sorted(rows, key=lambda r: -r["count"])


@mcp.tool()
def pick_point(prompt: str = "Click a grid intersection (Intersection snap)", drawing: str = "") -> dict:
    """Ask the person to click one point in AutoCAD (e.g. a grid intersection). Tell them first in the chat;
    the prompt shows on AutoCAD's command line. Returns {x, y}. Read only."""
    doc = _doc(drawing)
    try:
        _acad().Visible = True
    except Exception:
        pass
    txt = _lisp(doc, "(getpoint %s)" % _s("\n" + prompt + ": "), 600)
    if txt in ("nil", ""):
        return {"picked": False}
    nums = txt.strip("()").split()
    return {"picked": True, "x": float(nums[0]), "y": float(nums[1])}


@mcp.tool()
def export_rooms(number_example: str, number_layer: str, grid1: str, x1: float, y1: float,
                 grid2: str, x2: float, y2: float, level: str = "", name_layer: str = "",
                 match: str = "Both", out_path: str = "", drawing: str = "", name_distance: float = 0) -> dict:
    """Write the Poché rooms file for Revit (Poché > Rooms from CAD > Place Rooms).
    number_example: one real room number (e.g. 'B12C01'); its pattern finds the others.
    number_layer: the layer of the room numbers (see text_layers). match: Both | Layer | Pattern.
    grid1/grid2: grid names as in Revit, e.g. 'A/86', with their intersection points x1,y1 / x2,y2
    (from pick_point). name_layer: optional room-name layer; each number gets the nearest name.
    out_path: must end with _poche_rooms.csv; default next to the drawing. Read only for the drawing."""
    doc = _doc(drawing)
    _need_poche(doc)
    if not out_path:
        base = os.path.splitext(doc.FullName or os.path.join(tempfile.gettempdir(), doc.Name))[0]
        out_path = base + "_poche_rooms.csv"
    if not out_path.lower().endswith("_poche_rooms.csv"):
        raise ValueError("out_path must end with _poche_rooms.csv")
    if match not in ("Both", "Layer", "Pattern"):
        raise ValueError("match must be Both, Layer or Pattern")
    maxd = name_distance or 1200.0
    expr = "(poche:export %s %s %s %s %s %s %s %s %s %s %s %s %s)" % (
        _s(number_layer), _s(_pattern(number_example)), _s(match), _s(name_layer),
        _s(grid1), repr(float(x1)), repr(float(y1)), _s(grid2), repr(float(x2)), repr(float(y2)),
        _s(level), repr(float(maxd)), _s(out_path))
    n = int(_lisp(doc, expr, 600))
    return {"rooms": n, "path": out_path, "pattern": _pattern(number_example),
            "next": "In Revit: Poché > Rooms from CAD > Place Rooms, pick this file."}


@mcp.tool()
def read_rooms_file(path: str) -> dict:
    """Read a Poché rooms file back: its header (source, units, level, grid points) and rows."""
    meta, rows = {"refs": []}, []
    with io.open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.read().splitlines()
    body = []
    for line in lines:
        if line.startswith("#"):
            cells = next(csv.reader([line]))
            k = cells[0][1:]
            if k == "ref":
                meta["refs"].append({"grids": cells[1], "x": float(cells[2]), "y": float(cells[3])})
            elif len(cells) > 1:
                meta[k] = cells[1]
        elif line.strip():
            body.append(line)
    rows = list(csv.DictReader(body))
    return {"meta": meta, "count": len(rows), "rows": rows[:500]}


if __name__ == "__main__":
    mcp.run()
