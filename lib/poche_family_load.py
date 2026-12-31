# -*- coding: utf-8 -*-
"""Loads the parts that Poch\u00e9 saved into the open family, over the ones that are in it, and checks that the family still works.

    wanted(doc, recipes, reports, places)     ([{"family", "path", "when", "inside"}], [names it needs and has no saved file of])
    load(doc, rows, folder, how, ...)         loads them, compares, and saves a report
    first_on_a_copy(doc, folder)              True until a trial on a copy has passed in Revit on this computer

Why a trial: "never load a family from a script" is an old rule here, because it once crashed Revit. Which call and which host is not on record. The
crashes that others describe are in Dynamo with Python 3, where a class like Answers can't be made twice. This is the button, in IronPython.
Two calls go wrong for certain: EditFamily and LoadFamily(document) while a change is open. Neither is used here. A line on disk before each
file says which one it was, if Revit dies all the same.

Only the file that a report is about is loaded, by its full path: never Revit's backups, never a file that just has the right name. A type that is in the
family already keeps its values, as with "Overwrite the existing version" by hand.

People report that a script's reload can lose links that a reload by hand keeps. So every link is read before and after, and every size that a
person can type is made 10 mm bigger before and after: each part has to move exactly as it did. If a link is gone or a part moves another way, all of
it is undone. A newer drawing of a part may look different; that is told, and is no fault. Everything is one undo step. It never saves the family.

NOT PROVEN IN REVIT YET. Calls checked against Poch\u00e9's Revit 2025 reference: Document: LoadFamily(path, IFamilyLoadOptions, out Family) Regenerate, IFamilyLoadOptions:
OnFamilyFound OnSharedFamilyFound, FamilySource.Family, TransactionGroup: Start Assimilate RollBack, FamilyInstance: Symbol SuperComponent OwnerViewId, Element:
Parameters get_BoundingBox get_Parameter, FamilyManager: GetAssociatedFamilyParameter Set CurrentType, FamilyParameter: Formula IsReporting Definition StorageType,
Definition.GetDataType, SpecTypeId.Length, FamilyType.AsDouble, Dimension: FamilyLabel IsLocked, BuiltInParameter.FAMILY_SHARED.
"""
import hashlib
import io
import os
import re
import sys
import time

import clr
from pyrevit import DB

import poche_family_recipe as R
import poche_family_record as known
import poche_family_report as report
import poche_family_run as run
from poche_family_engine import MM, BuildError, first_line, is_2d, label_of, undo, whole_text
from poche_names import name_of

NAME = u"Load parts"
TRIAL = u"trial"                                     # in the name of a copy
STEPS = [u"looking at the family as it is", u"loading the parts", u"looking at the family again"]
MORE, NEAR = 10.0, 0.1                               # mm: how much each size grows in the test, and how close is the same
OVER, NEW, SAME = u"loaded over the old one", u"loaded", u"is in already: Revit found nothing new in the file"


class Answers(DB.IFamilyLoadOptions):
    """what a person would pick in Revit's window: Overwrite the existing version. The values of the types stay."""

    def __init__(self):
        self.asked = []

    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        self.asked.append(u"the family")
        overwriteParameterValues.Value = False
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source, overwriteParameterValues):
        self.asked.append(u"a shared family")
        source.Value = DB.FamilySource.Family
        overwriteParameterValues.Value = False
        return True


def everything(doc, cls):
    return list(DB.FilteredElementCollector(doc).OfClass(cls))


def title(doc):
    return doc.Title[:-4] if doc.Title.lower().endswith(u".rfa") else doc.Title


def placed(doc):
    """the parts placed in the family itself. A shared part inside another one shows up too, and isn't one of them."""
    return [i for i in everything(doc, DB.FamilyInstance) if i.SuperComponent is None]


# ---- which files -------------------------------------------------------------------------------------------------------------------------
def saved_files(names, reports, places):
    """{family: {"path", "when"}}: the newest saved file that a passed report is about."""
    every, files, out = known.reports_in(reports, names), known.files_in(places), {}
    for one in every:
        name = one[0]["job"]
        if name in out or known.left(one[0]) is None or not one[2] and known.left(one[0]):
            continue
        path, sure = known.file_of(one, files, every)
        if sure and not known.BACKUP.match(os.path.basename(path)):
            out[name] = {"path": path, "when": one[0]["when"]}
    return out


def wanted(doc, recipes, reports, places):
    """the parts of the open family that Poch\u00e9 has a file of: the ones that are in it, and the ones its recipe says it needs."""
    me = re.sub(r"[\s_-]*%s$" % TRIAL, u"", title(doc).lower())      # a copy needs what its family needs
    inside = set(name_of(f) for f in everything(doc, DB.Family))
    parts = everything(doc, DB.FamilyInstance)
    own = set(name_of(i.Symbol.Family) for i in parts if i.SuperComponent is None)
    deeper = set(name_of(i.Symbol.Family) for i in parts) - own      # comes along with the part that holds it
    needs = []
    for recipe in recipes:                           # the newest file that knows this family
        hit = [f for f in recipe["families"] if f["name"].lower() == me]
        if hit:
            needs = R.needs(hit[0])
            break
    names = sorted(n for n in (inside - deeper) | set(needs) if n and n.lower() != me)
    files = saved_files(names, reports, places)
    rows = [dict(files[n], family=n, inside=n in inside) for n in names if n in files]
    return rows, [n for n in needs if n not in inside and n not in files]


# ---- the trial on a copy first -----------------------------------------------------------------------------------------------------------
def is_copy(doc):
    return TRIAL in title(doc).lower()


def first_on_a_copy(folder):
    """has no trial passed in Revit yet? It goes by the reports."""
    for n in os.listdir(folder) if os.path.isdir(folder) else []:
        if n.startswith(NAME + u" in ") and n.endswith(u".json"):
            try:
                r = R.load(os.path.join(folder, n))
                if r["where"] == u"revit" and r["result"] == report.PASSED and r["trial"] and [p for p in r["parts"] if p["said"] == OVER]:
                    return False
            except (EnvironmentError, ValueError, KeyError, TypeError):
                continue
    return True


# ---- what the family is like -------------------------------------------------------------------------------------------------------------
def is_length(p):
    try:
        return p.StorageType == DB.StorageType.Double and p.Definition.GetDataType() == DB.SpecTypeId.Length
    except Exception:
        return False


class Look(object):
    """the family at one moment: its links, its locks, where each part is, and how far each part moves when a size grows."""

    def __init__(self, doc, say):
        self.doc, self.fm, self.say = doc, doc.FamilyManager, say
        self.links, self.linked, self.names, self.moves, self.no_answer = {}, {}, {}, {}, {}
        for i in placed(doc):
            me = i.Id.ToString()
            self.names[me] = name_of(i.Symbol.Family)
            for owner in (i, i.Symbol):
                self.read_links(owner, self.names[me])
        self.locks = set(d.Id.ToString() for d in everything(doc, DB.Dimension) if self.is_locked(d))
        self.at = self.boxes()
        for p in self.sizes():
            self.grow(p)

    @staticmethod
    def is_locked(d):
        try:
            return bool(d.IsLocked)
        except Exception:                            # a dimension that can't be locked doesn't take the question
            return False

    def read_links(self, owner, part):
        for p in list(owner.Parameters):
            try:
                to = self.fm.GetAssociatedFamilyParameter(p)
            except Exception:                        # not one that can be linked
                continue
            if to is not None:
                self.links[(owner.Id.ToString(), p.Definition.Name)] = (part, to.Definition.Name)
                self.linked[to.Id.ToString()] = to

    def sizes(self):
        """the lengths a person can type that hold a plane or go to a part."""
        found = dict(self.linked)
        for d in everything(self.doc, DB.Dimension):
            p = label_of(d)
            if p is not None:
                found[p.Id.ToString()] = p
        good = [p for p in found.values() if is_length(p) and not p.Formula and not p.IsReporting]
        return sorted(good, key=lambda p: p.Definition.Name)

    def boxes(self):
        out = {}
        for i in placed(self.doc):
            view = self.doc.GetElement(i.OwnerViewId) if is_2d(i.Symbol.Family) else None
            box = i.get_BoundingBox(view)
            if box is not None:
                out[i.Id.ToString()] = [c * MM for end in (box.Min, box.Max) for c in (end.X, end.Y, end.Z)]
        return out

    def grow(self, p):
        """one size 10 mm bigger, and undone."""
        name = p.Definition.Name
        self.say(u"trying %s" % name)
        change = DB.Transaction(self.doc, "Poche: try a size")
        change.Start()
        try:
            now = self.fm.CurrentType.AsDouble(p)
            self.fm.Set(p, (now or 0) + MORE / MM)
            self.doc.Regenerate()
            then = self.boxes()
            self.moves[name] = dict((k, [b - a for a, b in zip(self.at[k], then[k])]) for k in self.at if k in then)
        except Exception as ex:                      # Revit may not take this size: then it says so both times
            self.no_answer[name] = first_line(ex)
        finally:
            if not undo(change):
                raise BuildError(u"Trying %s could not be undone." % name)


def differs(a, b):
    return len(a) != len(b) or [1 for x, y in zip(a, b) if abs(x - y) > NEAR]


def compare(before, after):
    """(the tests, as a report wants them, and what is told without being a fault)."""
    cases, notes = [], []
    gone = [k for k in before.links if after.links.get(k) != before.links[k]]
    cases.append({"name": u"links to the family's parameters", "numbers": {u"before": len(before.links), u"after": len(after.links)}, "faults": [
        u"%s: %s is no longer linked to %s." % (before.links[k][0], k[1], before.links[k][1]) for k in sorted(gone)]})
    away = [k for k in before.names if after.names.get(k) != before.names[k]]
    cases.append({"name": u"every part is still there", "numbers": {u"parts": len(before.names)}, "faults": [u"%s is not where it was." % before.names[k] for k in sorted(away)]})
    for size in sorted(set(before.moves) | set(before.no_answer)):
        case = {"name": u"%s +%g mm" % (size, MORE), "numbers": {}, "faults": []}
        if size in before.no_answer:
            case["skipped"] = u"Revit didn't take this size before anything was loaded: %s" % before.no_answer[size]
        elif size not in after.moves:
            case["faults"] = [u"Revit took this size before, and not any more: %s" % after.no_answer.get(size, u"the size is gone")]
        else:
            old, new = before.moves[size], after.moves[size]
            case["numbers"] = {u"parts that move": len([1 for m in new.values() if differs(m, [0] * 6)])}
            case["faults"] = [u"%s doesn't move as it did before." % before.names[k] for k in sorted(old) if k in before.names and (k not in new or differs(old[k], new[k]))]
        cases.append(case)
    other = sorted(set(before.names[k] for k in before.at if k in after.at and differs(before.at[k], after.at[k])))
    if other:
        notes.append(u"Drawn a bit differently now: %s." % u", ".join(other))
    blind = sorted(set(after.names[k] for k in after.names if k not in after.at or k in before.names and k not in before.at))
    if blind:                                        # nothing was measured there, so this is no pass
        cases.append({"name": u"every part can be measured", "numbers": {}, "faults": [], "no_answers": True})
        notes.append(u"Revit didn't say where these parts are, so look at them yourself: %s." % u", ".join(blind))
    lost = len(before.locks - after.locks)
    if lost:
        notes.append(u"Revit took out %d of the %d locks. The tests above say whether the parts still follow." % (lost, len(before.locks)))
    return cases, notes


# ---- loading ------------------------------------------------------------------------------------------------------------------------------
def load_one(doc, row, said, listen):
    """one file in a change of its own. The words for the report. Raises when Revit refuses."""
    if not os.path.isfile(row["path"]):
        raise BuildError(u"The file is not there any more.")
    answers, got = Answers(), clr.Reference[DB.Family]()
    change = DB.Transaction(doc, "Poche: load a part")
    change.Start()
    try:
        if listen:
            listen(change, said, lambda: {})
        took = doc.LoadFamily(row["path"], answers, got)
        if took:
            if change.Commit() != DB.TransactionStatus.Committed:
                raise BuildError(u"Revit didn't keep it. %s" % u" ".join(m["text"] for m in said if m["error"]))
            return OVER if row["inside"] else NEW
        if answers.asked or not row["inside"]:
            raise BuildError(u"Revit didn't load it, and gave no reason.")
        return SAME
    finally:
        if change.GetStatus() == DB.TransactionStatus.Started:
            undo(change)


def shared(doc, name):
    """the Shared tick of a family that is in the open one, in words."""
    for f in everything(doc, DB.Family):
        if name_of(f) == name:
            p = f.get_Parameter(DB.BuiltInParameter.FAMILY_SHARED)
            return u"not told" if p is None else u"yes" if p.AsInteger() == 1 else u"no"
    return u"not in the family"


def this_code():
    with io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "poche_family_load.py"), encoding="utf-8") as f:
        return u"" + hashlib.sha256(f.read().replace(u"\r\n", u"\n").encode("utf-8")).hexdigest()[:8]


def load(doc, rows, folder, how, listen=None, where=u"revit"):
    """{"report", "text", "file", "problems", "steps"}. rows from wanted()."""
    when = u"" + time.strftime("%Y-%m-%d %H:%M")
    versions = dict(run.about_run(doc, how, None), load=this_code())
    say = run.Progress(folder, u"%s in progress %s.txt" % (NAME, time.strftime("%Y-%m-%d %H%M%S")))
    parts, cases, notes, said = [], [], [], []
    broke, step, item, kept, undone = None, 0, u"", False, True
    group = DB.TransactionGroup(doc, "Poche: load the parts")
    group.Start()
    try:
        before = Look(doc, say)
        step = 1
        for row in rows:
            item = row["family"]
            say(u"loading %s from %s" % (item, known.for_report(row["path"])))
            heard = []
            try:
                words, ok = load_one(doc, row, heard, listen), True
            except Exception as ex:                  # one part that is refused must not cost the others
                words, ok = u"was refused: %s" % whole_text(ex), False
            said += heard
            say(u"%s %s" % (item, words))
            parts.append({"family": item, "file": known.for_report(row["path"]), "said": words, "ok": ok, "shared": shared(doc, item)})
        step, item = 2, u""
        after = Look(doc, say)
        cases, notes = compare(before, after)
        cases.insert(0, {"name": u"every part is loaded", "numbers": {u"parts": len(parts)}, "faults": [u"%s %s" % (p["family"], p["said"]) for p in parts if not p["ok"]]})
        if [c for c in cases[1:] if c["faults"]] or not [p for p in parts if p["ok"] and p["said"] != SAME]:
            undone = group.RollBack() == DB.TransactionStatus.RolledBack
        else:
            kept = group.Assimilate() == DB.TransactionStatus.Committed
            undone = not kept
    except Exception as ex:
        trace, lines = sys.exc_info()[2], []
        while trace:
            lines.append(trace.tb_lineno)
            trace = trace.tb_next
        if group.HasStarted() and not group.HasEnded():
            undone = group.RollBack() == DB.TransactionStatus.RolledBack
        broke = report.make_break(STEPS[step], first_line(ex), type(ex).__name__, None, u"poche_family_load.py", item, lines, undone=undone, words=whole_text(ex))
        broke.update(step_number=step + 1, steps=len(STEPS))
    r = report.make_report(where, u"%s in %s" % (NAME, title(doc)), when, versions, broke, cases=cases)
    r.update(parts=parts, notes=notes, revit_said=said, kept=kept, undone=undone, trial=is_copy(doc))
    out = {"report": r, "text": None, "file": None, "problems": [], "steps": steps(r)}
    try:
        out["text"] = report.save(r, folder, u"%s %s %s" % (r["job"], where, when.replace(":", "")))
        out["file"] = out["text"][:-4] + u".json"
        say.done()
    except Exception as ex:
        out["problems"].append(u"The report could not be saved in %s (%s)." % (folder, ex))
    return out


# ---- what it says afterwards --------------------------------------------------------------------------------------------------------------
def headline(r):
    went = [p for p in r["parts"] if p["ok"] and p["said"] != SAME]
    if r["kept"]:
        return u"%d of %d parts loaded, and the family still works as before." % (len(went), len(r["parts"]))
    if not r["undone"]:
        return u"It stopped halfway and could not be undone."
    if r["break"]:
        return u"It stopped halfway. Nothing in the family was changed."
    if r["parts"] and not [p for p in r["parts"] if p["said"] != SAME]:
        return u"Revit found nothing new in the saved files, so nothing was loaded."
    if not went:
        return u"Revit loaded none of the parts. Nothing in the family was changed."
    return u"The family didn't work as before with the new parts, so all of it was undone."


def steps(r):
    by_hand = u"Load the parts with Insert > Load Family for now."
    if not r["undone"] and not r["kept"]:
        return [u"Close this family without saving.", u"Send the report to Claude."]
    if not r["kept"]:
        same = r["parts"] and not r["break"] and not [p for p in r["parts"] if p["said"] != SAME]
        return [u"Nothing to do, if the parts are the ones you expect. If not, send the report to Claude."] if same else [u"Send the report to Claude.", by_hand]
    out = [u"In Family Types change one size, click Apply and see that the parts follow. Put it back."]
    if [p for p in r["parts"] if not p["ok"]]:
        out.append(u"Load the parts that were refused by hand.")
    if r["trial"]:
        return out + [u"Save this copy, close it and open it once more. See that it looks right.", u"Send the report to Claude, and say whether it opened well."]
    return out + [u"If it is right, save the family. If not, press Ctrl+Z once and all of it is gone."]


def page(done):
    import poche_family_page as pages
    r, esc = done["report"], pages.ui.esc
    look = list(done["problems"]) + ([u"It stopped at %s. %s" % (r["break"]["step"], r["break"]["error"])] if r["break"] else [])
    look += [f for c in r["cases"][1:] for f in c["faults"]] + r["notes"] + [u"Revit said: " + m["text"] for m in r["revit_said"]]
    tried = [c for c in r["cases"] if not c.get("skipped")]
    mark = lambda p: u"&#10003;" if p["ok"] else u"&#10007;"
    return u'<div class="dt-page">%s</div>' % u"".join([
        pages.ui.header(u"Families", r["job"], headline(r)),
        pages.ui.stats([(u"%d of %d" % (len([p for p in r["parts"] if p["ok"]]), len(r["parts"])), u"Parts", None),
                        (u"%d of %d" % (len([c for c in tried if not c["faults"]]), len(tried)), u"Tests passed", None)]),
        pages.card(u"Look at this", u"".join(pages.row(u"&bull;", esc(l)) for l in look)) if look else u"",
        pages.numbered(u"What to do now", done["steps"]),
        pages.card(u"The parts", u"".join(pages.row(mark(p), esc(u"%s %s. Shared: %s" % (p["family"], p["said"], p["shared"]))) for p in r["parts"])),
        u'<div class="dt-label">Details &middot; click a line to open it</div><div class="dt-rows">%s</div>' % u"".join(
            pages.fold(i, t, [l for l in lines if l != report.NONE_TO_LOCK]) for i, (t, lines) in enumerate(report.sections(r)))])
