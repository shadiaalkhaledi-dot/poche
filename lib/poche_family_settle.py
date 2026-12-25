# -*- coding: utf-8 -*-
"""Small questions about formulas that only Revit can answer. Asked once with every build, answered in its report.

Each one adds a few test parameters to the open family, reads the answer and is rolled back, so the family
stays as it was. A question that fails is an answer too: it never stops a build.

Calls checked against Poché's Revit 2025 reference: FamilyManager: AddParameter SetFormula NewType CurrentType,
FamilyType: AsInteger, Transaction, SubTransaction
"""
from pyrevit import DB

STEP = u"which way roundup( ) and rounddown( ) go when the value lands exactly on a step"
SKIP = u"whether if( ) skips an unused answer that can't be worked out"
QUESTIONS = (                                        # (what it settles, first size, second size, formula, expected)
    (STEP, 600.0, 300.0, u"roundup(Poche Test A / Poche Test B)", 2),
    (STEP, 600.0, 300.0, u"rounddown(Poche Test A / Poche Test B)", 2),
    (STEP, 840.0, 60.0, u"roundup(Poche Test A / Poche Test B)", 14),
    (STEP, 840.0, 60.0, u"rounddown(Poche Test A / Poche Test B)", 14),
    (SKIP, 600.0, 0.0, u"if(Poche Test B > 0 mm, roundup(Poche Test A / Poche Test B), 5)", 5),
)


def ask(doc):
    """[{"settles", "asked", "expected", "answer"}]. The answer is a number, or Revit's own words."""
    out = []
    whole = DB.Transaction(doc, "Poche: test questions")
    try:
        whole.Start()
        for settles, a, b, formula, expected in QUESTIONS:
            asked = u"%s with A = %g mm, B = %g mm" % (formula.replace(u"Poche Test ", u""), a, b)
            out.append({"settles": settles, "asked": asked, "expected": expected, "answer": one(doc, a, b, formula)})
    except Exception as ex:
        out.append({"settles": u"the test questions", "asked": u"all of them", "expected": None, "answer": first_line(ex)})
    finally:
        if whole.GetStatus() == DB.TransactionStatus.Started:
            whole.RollBack()
    return out


def one(doc, a, b, formula):
    fm = doc.FamilyManager
    trial = DB.SubTransaction(doc)
    trial.Start()
    try:
        if fm.CurrentType is None:
            fm.NewType("Poche Test")
        for name, v in (("Poche Test A", a), ("Poche Test B", b)):
            size = fm.AddParameter(name, DB.GroupTypeId.Geometry, DB.SpecTypeId.Length, False)
            fm.SetFormula(size, u"%g mm" % v)        # as a formula it has this size in every type, not only this one
        answer = fm.AddParameter("Poche Test Answer", DB.GroupTypeId.Geometry, DB.SpecTypeId.Int.Integer, False)
        fm.SetFormula(answer, formula)
        return fm.CurrentType.AsInteger(answer)
    except Exception as ex:
        return first_line(ex)
    finally:
        trial.RollBack()


def first_line(ex):
    lines = (u"%s" % ex).splitlines()
    return lines[0] if lines else type(ex).__name__
