# -*- coding: utf-8 -*-
"""Correct Types, end to end on a fake project, with every name made up. It borrows the fake Revit of test_types.py.
Run: python tests/test_types_correct.py . IronPython 2.7 too, same command. POCHE_LIST and POCHE_SURVEY try a real list
against a real survey file."""
from __future__ import print_function
import io, json, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_types as F
import poche_dialogs as D
F.BUTTON = os.path.join(F.ROOT, "Poche.tab", "Families.panel", "Wall and Ceiling.pulldown", "Correct Types.pushbutton", "script.py")
STATUS = ["Committed"]


class Transaction(object):
    def __init__(s, doc, name): s.doc, s.on, s.over = doc, False, False
    def Start(s):
        s.on = True; s.doc.log.append("start")
        s.kept = [(p, p.value) for e in s.doc.all.values() for p in e.Parameters] , [(e, e._name, getattr(e, "cs", None)) for e in s.doc.all.values()]
    def RollBack(s):
        s.over = True; s.doc.log.append("undo")
        for p, v in s.kept[0]: p.value = v
        for e, v, cs in s.kept[1]: e._name, e.cs = v, cs
    def Commit(s): s.over = True; s.doc.log.append("commit"); return STATUS[0]
    def HasStarted(s): return s.on
    def HasEnded(s): return s.over
F.DB.Transaction, F.DB.TransactionStatus = Transaction, F.Names()
def put(p, v):
    assert F.pyrevit.revit.doc.log[-1] == "start", "outside a transaction"
    if p.Definition.Name == u"Refuses": return False
    p.value = v + u"!" if p.Definition.Name == u"Odd" else v
    return True
F.Param.Set, F.Param.IsReadOnly = put, False
def rename(t, v): t._name = v
F.WallType.Name = property(F.Thing.Name.fget, rename)
def widths(cs): return [round(x.Width / F.FT, 1) for x in cs.rows]
def copied(cs):
    """as Revit: what a type gives is a copy, and nothing changes until it is set"""
    new = F.Structure()
    new.rows = [F.Plain(**x.__dict__) for x in cs.rows]
    new.SetLayerWidth = lambda i, w: setattr(new.rows[i], "Width", w)
    return new
def set_layers(t, cs):
    assert F.pyrevit.revit.doc.log[-1] == "start", "outside a transaction"
    t.cs = cs
F.Layered.GetCompoundStructure = lambda t: t.cs and copied(t.cs)
F.Layered.SetCompoundStructure = set_layers
import poche_types_correct as C


def project(fill):
    F.DOC = d = F.Doc()
    d.IsReadOnly, d.log, d.Regenerate = False, [], lambda: None
    fill()
    return d
def mine():
    text = [F.Param(u"Note", u"one\r\ntwo"), F.Param(u"Rate", u"60"), F.Param(u"Rate", u""), F.Param(u"Refuses", u"x"), F.Param(u"Odd", u"x"), F.Param(u"Size", 3, u"3 mm")]
    F.WallType(20, u"A \u00e9", text)
    F.WallType(21, u"B", [F.Param(u"Note", u"edited"), F.Param(u"Twice", u"x"), F.Param(u"Twice", u"x")])
    F.WallType(22, u"C", [F.Param(u"Rate", u"120"), F.Param(u"Refuses", u"x")], cs=F.Structure((u"Finish1", 1, 16), (u"Structure", 1, 63.5)))
value = lambda d, i, n: [p.value for p in d.all[i].Parameters if p.Definition.Name == n][0]
fix = lambda t, p, was, now, group=u"Walls": {"group": group, "type": t, "parameter": p, "was": was, "now": now}
ASKED, ANSWER = [], [True]
D.confirm = lambda title, message, **k: ASKED.append((title, k["detail"])) or ANSWER[0]
D.notice = lambda title, message, detail=None, **k: F.SAID.append((title, message, detail or u""))
work = tempfile.mkdtemp()
os.environ["POCHE_EXCHANGE"] = os.environ["HOME"] = os.environ["USERPROFILE"] = work
os.mkdir(os.path.join(work, "Downloads"))


def press(fixes, model=u"Sample \u00e9", version=1, **change):
    with io.open(os.path.join(work, "Downloads", "list.json"), "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps({"format": C.FORMAT, "version": version, "name": u"L", "model": model, "fixes": fixes}, ensure_ascii=False))
    del ASKED[:]
    d = project(mine)
    d.__dict__.update(change)
    assert F.press(d), "never script.exit()"
    return d


try:
    good = [fix(u"A \u00e9", u"Note", u"one\ntwo", u"one\none\ntwo"), fix(u"A \u00e9", u"Rate", u"60", u"120")]
    d = press(good)
    assert d.log == ["start", "commit"] and value(d, 20, u"Note") == u"one\r\none\r\ntwo" and value(d, 20, u"Rate") == u"120", F.SAID
    assert F.SAID[0][0] == u"2 fixes made" and u"Now:\n60\nWill be:\n120" in ASKED[0][1] and value(d, 21, u"Note") == u"edited"
    files = os.listdir(os.path.join(work, "types"))
    with io.open(os.path.join(work, "types", files[0]), encoding="utf-8") as f:
        assert json.loads(f.read())["fixed"][1] == {"type": u"A \u00e9", "parameter": u"Rate", "before": u"60", "now": u"120"}

    d = press(good + [fix(u"B", u"Note", u"old", u"new"), fix(u"C", u"Rate", u"60", u"120"), fix(u"Z", u"Note", u"", u"x"), fix(u"A \u00e9", u"Size", u"3", u"4"),
                      fix(u"A \u00e9", u"None", u"", u"x"), fix(u"B", u"Twice", u"x", u"y")])
    said = F.SAID[0][2]
    assert value(d, 21, u"Note") == u"edited" and F.SAID[0][0] == u"2 fixes made"
    for x in (u"Left alone: B, Note: it says \u201cedited\u201d", u"Right already: C, Rate", u"Z, Note: there is no such type", u"Size is not a text",
              u"it has no None", u"2 fields called Twice"):
        assert x in said, (x, said)

    d = press(good, model=u"The big one")
    assert d.log == [] and u"No list for this project" == F.SAID[0][0] and u"a list for The big one" in F.SAID[0][2], "never in another project"
    assert press(good, IsReadOnly=True).log == [] and press(good, IsFamilyDocument=True).log == [] and F.SAID
    ANSWER[0] = False
    assert press(good).log == [] and not F.SAID
    ANSWER[0] = True
    for bad in ([], good + good[:1], [fix(u"A \u00e9", u"Note", None, u"x")], [fix(u"A \u00e9", u"Note", u"", u"x", u"Doors")], [fix(u"C", C.NAME, u"C", u"a:b")]):
        assert press(bad).log == [] and F.SAID[0][0] == u"The list has mistakes", bad
    for name, words in ((u"Refuses", u"didn't take"), (u"Odd", u"after the change")):
        d = press(good + [fix(u"A \u00e9", name, u"x", u"y")])
        assert d.log == ["start", "undo"] and value(d, 20, u"Rate") == u"60" and words in F.SAID[0][2] and F.SAID[0][0] == u"Nothing was changed"
    STATUS[0] = "RolledBack"
    press(good)
    assert F.SAID[0][0] == u"Nothing was changed"
    STATUS[0] = "Committed"

    # ---- a type's own name ----
    names = [fix(u"C", C.NAME, u"C", u"C new"), fix(u"C", u"Rate", u"120", u"0"), fix(u"B", C.NAME, u"B", u"a \u00e9")]
    d = press(names)
    assert d.all[22]._name == u"C new" and value(d, 22, u"Rate") == u"0" and d.all[21]._name == u"B" and u"another type is called" in F.SAID[0][2]
    todo, right, left = C.plan(d, names)
    assert not todo and right == names[:2] and len(left) == 1, "a second click has nothing to do"

    # ---- how thick a layer is ----
    thick = [fix(u"C", u"Layer 1 thickness", u"16", u"19"), fix(u"C", C.NAME, u"C", u"C 19"), fix(u"C", u"Layer 2 thickness", u"63.5", u"64")]
    d = press(thick)
    assert widths(d.all[22].cs) == [19, 64] and d.all[22]._name == u"C 19" and F.SAID[0][0] == u"3 fixes made", F.SAID
    assert C.plan(d, thick)[1] == thick, "a second click has nothing to do"
    d = press(thick + [fix(u"C", u"Refuses", u"x", u"y")])
    assert d.log == ["start", "undo"] and widths(d.all[22].cs) == [16, 63.5] and d.all[22]._name == u"C"
    d = press([fix(u"C", u"Layer 1 thickness", u"12", u"19"), fix(u"C", u"Layer 3 thickness", u"1", u"2"), fix(u"B", u"Layer 1 thickness", u"1", u"2")])
    assert d.log == [] and u"it says \u201c16\u201d" in F.SAID[0][2] and u"no layer 3" in F.SAID[0][2] and u"no layer 1" in F.SAID[0][2]
    for now in (u"thick", u"0", u"-3", u""):
        assert press([fix(u"C", u"Layer 1 thickness", u"16", now)]).log == [] and F.SAID[0][0] == u"The list has mistakes"

    if os.environ.get("POCHE_LIST"):
        with io.open(os.environ["POCHE_SURVEY"], encoding="utf-8") as f:
            survey = json.loads(f.read())
        def real():
            for i, t in enumerate(survey["types"]):
                getattr(F, {u"Walls": "WallType", u"Ceilings": "CeilingType", u"Floors": "FloorType", u"Roofs": "RoofType"}[t["group"]])(
                    100 + i, t["name"], [F.Param(n, t["params"][n]) for n in t["texts"]],
                    cs=F.Structure(*[(x["function"], 1, x["mm"]) for x in t["layers"]]) if t["layers"] else None)
        todo, right, left = C.plan(project(real), C.read(os.environ["POCHE_LIST"])["fixes"])
        assert C.read(os.environ["POCHE_LIST"])["model"] == survey["model"]
        print("REAL LIST: %d to make, %d right already, %d left alone" % (len(todo), len(right), len(left)), [w for _, w in left])
finally:
    shutil.rmtree(work)
print("CORRECT TYPES PASSED")
