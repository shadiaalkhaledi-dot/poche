# -*- coding: utf-8 -*-
import os, tempfile, io
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import poche_printsets as P
C = P.Change

def st(ch): return [(c.id, c.status, c.new) for c in ch]

# 1 transforms
assert P.transform(u"Zone 9C", u"prefix", u"90% - ") == u"90% - Zone 9C"
assert P.transform(u"Zone 9C", u"suffix", u" - OLD") == u"Zone 9C - OLD"
assert P.transform(u"Zone B review", u"replace", u"review", u"REVIEW") == u"Zone B REVIEW"
assert P.transform(u"a  b ", u"strip") == u"a b"
assert P.transform(u"poché", u"upper") == u"POCHÉ"

# 2 simple rename ok, keep unchanged
ch = P.validate([C("1","A","B","rename"), C("2","C")])
assert st(ch) == [("1","ok","B"),("2","unchanged","C")], st(ch)

# 3 clash with a kept set -> blocked
ch = P.validate([C("1","A","C","rename"), C("2","C")])
assert ch[0].status == "blocked" and "already used" in ch[0].problem

# 4 clash case-insensitive
ch = P.validate([C("1","A","c","rename"), C("2","C")])
assert ch[0].status == "blocked"

# 5 swap allowed
ch = P.validate([C("1","A","B","rename"), C("2","B","A","rename")])
assert [c.status for c in ch] == ["ok","ok"]
ops = P.operations(ch)
assert ops == [("rename","1","~poche~1"),("rename","2","A"),("rename","1","B")], ops   # swap: one temp only

# 6 chain A->B, B->C allowed
ch = P.validate([C("1","A","B","rename"), C("2","B","C","rename")])
assert [c.status for c in ch] == ["ok","ok"]

# 7 delete frees a name
ch = P.validate([C("1","A","B","rename"), C("2","B",None,"delete")])
assert [c.status for c in ch] == ["ok","ok"]
ops = P.operations(ch)
assert ops == [("delete",["2"],None),("rename","1","B")], ops   # deletes in one call, rename direct

# 8 two renames to same target -> both blocked
ch = P.validate([C("1","A","X","rename"), C("2","B","X","rename")])
assert [c.status for c in ch] == ["blocked","blocked"]

# 9 forbidden chars, empty, reserved, unknown action
ch = P.validate([C("1","A","B:C","rename"), C("2","B","   ","rename"), C("3","D","~poche~9","rename"), C("4","E","F","merge")])
assert [c.status for c in ch] == ["blocked","blocked","blocked","blocked"], st(ch)
assert "empty" in ch[1].problem

assert ":" in ch[0].problem
assert "unknown action" in ch[3].problem

# 10 rename to same name -> unchanged; summary
ch = P.validate([C("1","A","A","rename"), C("2","B",None,"delete"), C("3","C","D","rename"), C("4","E","E:","rename")])
assert P.summary(ch) == {"rename":1,"delete":1,"unchanged":1,"blocked":1}, P.summary(ch)

# 11 blocked rename keeps its current name for uniqueness checks
ch = P.validate([C("1","A","B:","rename"), C("2","C","A","rename")])
assert ch[1].status == "blocked", st(ch)

# 12 CSV round trip with commas, quotes, accents
d = tempfile.mkdtemp(); p = os.path.join(d, "plan.csv")
src = [C("101",u"Old, set","NEW \"quoted\" é","rename","PCN","has, comma"), C("102","Keep me")]
P.write_plan(p, src)
raw = io.open(p, "rb").read()
assert raw.startswith(b"\xef\xbb\xbf"), "BOM for Excel"
ch, w = P.read_plan(p, {"101": u"Old, set", "102": "Keep me", "103": "Not in plan"})
assert w == [], w
byid = dict((c.id, c) for c in ch)
assert byid["101"].new == u'NEW "quoted" é' and byid["101"].group == "PCN" and byid["101"].reason == "has, comma"
assert byid["102"].action == "keep" and byid["103"].action == "keep"

# 13 Excel-edited plan: user typed a new name but left action 'keep' -> treated as rename
io.open(p, "w", encoding="utf-8-sig").write(u"id,current_name,new_name,action\n101,\"Old, set\",Typed In Excel,keep\n999,Ghost,X,rename\n101,dup,Y,rename\n")
ch, w = P.read_plan(p, {"101": u"Old, set"})
assert ch[0].action == "rename" and ch[0].new == "Typed In Excel"
assert any("not in this model" in x for x in w) and any("twice" in x for x in w), w

# 14 set renamed in Revit since plan was made -> warning, model name wins
io.open(p, "w", encoding="utf-8-sig").write(u"id,current_name,new_name,action\n101,Old name,New,rename\n")
ch, w = P.read_plan(p, {"101": u"Renamed meanwhile"})
assert ch[0].current == "Renamed meanwhile" and any("renamed since" in x for x in w)

# 15 missing columns
io.open(p, "w", encoding="utf-8-sig").write(u"name,whatever\nA,B\n")
ch, w = P.read_plan(p, {"1": "A"})
assert ch == [] and "missing column" in w[0]
print("ALL 15 TESTS PASSED")

# 16 Excel saved as plain CSV (cp1252) with an accent
io.open(p, "w", encoding="cp1252").write(u"id,current_name,new_name,action\n101,A,Café set,rename\n")
ch, w = P.read_plan(p, {"101": u"A"})
assert ch[0].new == u"Café set", ch
print("TEST 16 PASSED (cp1252 fallback)")

# ---- Excel plans ----------------------------------------------------------
import poche_xlsx as X
xp = os.path.join(d, "plan.xlsx")
src = [C("201", u"Old, set é", u'NEW "q" & <tag>', "rename", "PCN", "why, because"), C("202", "Keep")]
P.write_plan(xp, src)
ch, w = P.read_plan(xp, {"201": u"Old, set é", "202": "Keep"})
b = dict((c.id, c) for c in ch)
assert w == [] and b["201"].new == u'NEW "q" & <tag>' and b["201"].group == "PCN" and b["202"].action == "keep", (w, ch)
print("TEST 17 PASSED (xlsx round trip)")
try:
    import openpyxl
    wb = openpyxl.load_workbook(xp)          # a real library opens our file
    ws = wb.active
    assert ws["A1"].value == "id" and ws["C2"].value == u'NEW "q" & <tag>'
    assert ws.protection.sheet and len(ws.data_validations.dataValidation) == 1
    assert ws["A2"].protection.locked and not ws["C2"].protection.locked
    ws["C3"] = u"Edited in Excel"; ws["D3"] = "rename"   # someone edits and saves
    wb.save(xp)                                          # openpyxl saves with sharedStrings
    ch, w = P.read_plan(xp, {"201": u"Old, set é", "202": "Keep"})
    b = dict((c.id, c) for c in ch)
    assert b["202"].action == "rename" and b["202"].new == "Edited in Excel", ch
    print("TEST 18 PASSED (opened, edited and saved by openpyxl, read back)")
except ImportError:
    print("TEST 18 SKIPPED (no openpyxl)")

# 19 big plan: no temp names when nothing collides; chain resolves in the right order
ch = P.validate([C(str(i), "Old %d" % i, "New %d" % i, "rename") for i in range(120)])
ops = P.operations(ch)
assert len(ops) == 120 and not any(o[2].startswith("~poche~") for o in ops)
ch = P.validate([C("1","A","B","rename"), C("2","B","C","rename")])
assert P.operations(ch) == [("rename","2","C"),("rename","1","B")], P.operations(ch)
print("TEST 19 PASSED (minimal operations)")
