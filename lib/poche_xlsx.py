# -*- coding: utf-8 -*-
"""Minimal .xlsx read/write for Poché plans: standard library only (zipfile +
ElementTree), so it runs in pyRevit's IronPython 2.7 and CPython 3 with
nothing to install.

write_table(path, headers, rows, ...)  one-sheet workbook with a bold header,
    column widths, frozen header row, dropdown lists and locked columns.
read_table(path) -> (headers, rows)   first sheet, text values (cached values
    for formula cells, as saved by Excel).
"""
import io
import re
import zipfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PNS = "http://schemas.openxmlformats.org/package/2006/relationships"


def _u(t):
    if t is None:
        return u""
    try:
        return unicode(t)  # noqa: F821
    except NameError:
        return str(t)


def col_letter(i):
    """0 -> A, 25 -> Z, 26 -> AA"""
    s = u""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = u"ABCDEFGHIJKLMNOPQRSTUVWXYZ"[r] + s
    return s


def _col_index(ref):
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


# ---- write ----------------------------------------------------------------------
def _sheet_xml(headers, rows, widths=None, dropdowns=None, locked_cols=None):
    widths = widths or {}
    dropdowns = dropdowns or {}
    locked_cols = set(locked_cols or ())
    nrows = len(rows) + 1
    ncols = len(headers)

    def cell(r, c, v, style):
        ref = u"%s%d" % (col_letter(c), r)
        v = re.sub(u"[\x00-\x08\x0b\x0c\x0e-\x1f]", u" ", _u(v))      # Excel refuses a file with these in it
        return (u'<c r="%s" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
                % (ref, style, escape(v)))

    # styles: 0 default(locked) 1 header 2 editable 3 locked grey
    sheet_rows = [u'<row r="1">' + u"".join(cell(1, c, h, 1) for c, h in enumerate(headers)) + u"</row>"]
    for r, row in enumerate(rows, 2):
        cells = []
        for c in range(ncols):
            v = row[c] if c < len(row) else u""
            cells.append(cell(r, c, v, 3 if c in locked_cols else 2))
        sheet_rows.append(u'<row r="%d">%s</row>' % (r, u"".join(cells)))

    cols = u"".join(u'<col min="%d" max="%d" width="%s" customWidth="1"/>' % (c + 1, c + 1, widths.get(c, 18))
                    for c in range(ncols))
    dv = u""
    if dropdowns:
        items = []
        for c, choices in sorted(dropdowns.items()):
            rng = u"%s2:%s%d" % (col_letter(c), col_letter(c), max(nrows, 2) + 500)
            items.append(u'<dataValidation type="list" allowBlank="1" showErrorMessage="1" '
                         u'errorTitle="Poché" error="Pick a value from the list." sqref="%s">'
                         u'<formula1>"%s"</formula1></dataValidation>'
                         % (rng, escape(u",".join(choices))))
        dv = u'<dataValidations count="%d">%s</dataValidations>' % (len(items), u"".join(items))
    prot = u'<sheetProtection sheet="1" objects="1" scenarios="1" formatColumns="0" autoFilter="0" sort="0"/>' \
        if locked_cols else u""
    last = u"%s%d" % (col_letter(ncols - 1), nrows)
    xml = (u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           u'<worksheet xmlns="%s" xmlns:r="%s">'
           u'<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
           u'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
           u'<cols>%s</cols><sheetData>%s</sheetData>%s'
           u'<autoFilter ref="A1:%s"/>%s</worksheet>'
           % (NS, RNS, cols, u"".join(sheet_rows), prot, last, dv))
    return xml, ncols, nrows


STYLES = (u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          u'<styleSheet xmlns="%s">'
          u'<fonts count="2"><font><sz val="11"/><name val="Aptos"/></font>'
          u'<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Aptos"/></font></fonts>'
          u'<fills count="4"><fill><patternFill patternType="none"/></fill>'
          u'<fill><patternFill patternType="gray125"/></fill>'
          u'<fill><patternFill patternType="solid"><fgColor rgb="FF1B2430"/></patternFill></fill>'
          u'<fill><patternFill patternType="solid"><fgColor rgb="FFEFEEEA"/></patternFill></fill></fills>'
          u'<borders count="1"><border/></borders>'
          u'<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
          u'<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
          u'<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
          u'<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyProtection="1"><protection locked="0"/></xf>'
          u'<xf numFmtId="0" fontId="0" fillId="3" borderId="0" xfId="0" applyFill="1"/></cellXfs>'
          u'<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
          u'</styleSheet>' % NS)


def safe_sheet_name(name, used):
    n = u"".join(ch for ch in _u(name) if ch not in u"[]:*?/\\").strip().strip(u"'")[:31] or u"Sheet"
    base, i = n, 2
    while n.lower() in used:
        n = (base[:28] + u" %d" % i)
        i += 1
    used.add(n.lower())
    return n


def write_tables(path, tables):
    """tables: [{"name", "headers", "rows", "widths"?, "dropdowns"?, "locked_cols"?}] -> one workbook, one tab each."""
    used = set()
    parts, sheets_xml, names_xml, rels, overrides = [], [], [], [], []
    for i, t in enumerate(tables, 1):
        xml, ncols, nrows = _sheet_xml(t["headers"], t["rows"], t.get("widths"), t.get("dropdowns"),
                                       t.get("locked_cols"))
        name = safe_sheet_name(t.get("name") or u"Sheet%d" % i, used)
        parts.append((u"xl/worksheets/sheet%d.xml" % i, xml))
        sheets_xml.append(u'<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(name), i, i))
        names_xml.append(u'<definedName name="_xlnm._FilterDatabase" localSheetId="%d" hidden="1">'
                         u"'%s'!$A$1:$%s$%d</definedName>"
                         % (i - 1, escape(name.replace(u"'", u"''")), col_letter(ncols - 1), nrows))
        rels.append(u'<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                    u'relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, i))
        overrides.append(u'<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/'
                         u'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i)
    n = len(tables)
    workbook = (u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                u'<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets>'
                u'<definedNames>%s</definedNames></workbook>' % (NS, RNS, u"".join(sheets_xml), u"".join(names_xml)))
    wb_rels = (u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               u'<Relationships xmlns="%s">%s'
               u'<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
               u'</Relationships>' % (PNS, u"".join(rels), n + 1))
    root_rels = (u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 u'<Relationships xmlns="%s">'
                 u'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                 u'</Relationships>' % PNS)
    ctypes = (u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              u'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
              u'<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              u'<Default Extension="xml" ContentType="application/xml"/>'
              u'<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
              u'%s<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
              u'</Types>' % u"".join(overrides))
    z = zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED)
    try:
        for name, data in [("[Content_Types].xml", ctypes), ("_rels/.rels", root_rels),
                           ("xl/workbook.xml", workbook), ("xl/_rels/workbook.xml.rels", wb_rels),
                           ("xl/styles.xml", STYLES)] + parts:
            z.writestr(name, data.encode("utf-8"))
    finally:
        z.close()


def write_table(path, headers, rows, widths=None, dropdowns=None, locked_cols=None,
                sheet_name=u"Plan", note=None):
    """dropdowns: {col_index: [choices]}; locked_cols: set of col indexes shown grey
    and protected (sheet protection without password; other cells editable)."""
    write_tables(path, [{"name": sheet_name, "headers": headers, "rows": rows, "widths": widths,
                         "dropdowns": dropdowns, "locked_cols": locked_cols}])


# ---- read -------------------------------------------------------------------------
def _text(el):
    """all <t> text under el (handles rich text runs)"""
    if el is None:
        return u""
    return u"".join(_u(t.text) for t in el.iter("{%s}t" % NS))


def read_tables(path):
    """Every worksheet: {sheet name: rows (lists of text)}, in workbook order as a list of pairs."""
    z = zipfile.ZipFile(path, "r")
    try:
        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            shared = [_text(si) for si in root.findall("{%s}si" % NS)]
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = dict((r.get("Id"), r.get("Target"))
                    for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")))
        out = []
        for sh in wb.findall("{%s}sheets/{%s}sheet" % (NS, NS)):
            target = rels.get(sh.get("{%s}id" % RNS), "").lstrip("/")
            if not target.startswith("xl/"):
                target = "xl/" + target
            out.append((_u(sh.get("name")), _rows(ET.fromstring(z.read(target)), shared)))
        return out
    finally:
        z.close()


def _rows(sheet, shared):
    table = []
    for row in sheet.iter("{%s}row" % NS):
        vals = {}
        for c in row.findall("{%s}c" % NS):
            ref, t = c.get("r"), c.get("t")
            v = c.find("{%s}v" % NS)
            if t == "inlineStr":
                isel = c.find("{%s}is" % NS)
                val = _text(isel) if isel is not None else (_u(v.text) if v is not None else u"")
            elif t == "s" and v is not None:
                val = shared[int(v.text)]
            elif v is not None:
                val = _u(v.text)
            else:
                val = u""
            vals[_col_index(ref)] = val
        table.append([vals.get(i, u"") for i in range(max(vals) + 1)] if vals else [])
    while table and not any(table[-1]):
        table.pop()
    return table


def read_table(path):
    z = zipfile.ZipFile(path, "r")
    try:
        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            shared = [_text(si) for si in root.findall("{%s}si" % NS)]
        # first sheet via workbook rels
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        first = wb.find("{%s}sheets/{%s}sheet" % (NS, NS))
        rid = first.get("{%s}id" % RNS)
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = None
        for r in rels:
            if r.get("Id") == rid:
                target = r.get("Target")
        target = target.lstrip("/")
        if not target.startswith("xl/"):
            target = "xl/" + target
        sheet = ET.fromstring(z.read(target))
    finally:
        z.close()

    table = []
    for row in sheet.iter("{%s}row" % NS):
        vals = {}
        for c in row.findall("{%s}c" % NS):
            ref, t = c.get("r"), c.get("t")
            v = c.find("{%s}v" % NS)
            if t == "inlineStr":
                isel = c.find("{%s}is" % NS)
                val = _text(isel) if isel is not None else (_u(v.text) if v is not None else u"")
            elif t == "s" and v is not None:
                val = shared[int(v.text)]
            elif v is not None:
                val = _u(v.text)
            else:
                val = u""
            vals[_col_index(ref)] = val
        if vals:
            width = max(vals) + 1
            table.append([vals.get(i, u"") for i in range(width)])
        else:
            table.append([])
    if not table:
        return [], []
    headers = [h.strip() for h in table[0]]
    return headers, table[1:]
