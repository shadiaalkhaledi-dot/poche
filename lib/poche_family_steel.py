# -*- coding: utf-8 -*-
"""Puts dashed lines of hidden steel on the face of a door leaf, and ties them to the door's own switch, Show Steel Behind.

Why: lines that a steel part draws itself can't show through the stone. Revit's Draw in Foreground lifts a line over its own family only, and the stone
is another family. A person saw that on 2026-12-30: with the stone turned off in the view, the lines were there. A detail item on the face, in the
family that holds the stone, shows, as a room sign did.

Two jobs, in two families:
1. The leaf. A person has loaded the detail items: families with a Leaf Width and a Leaf Height, and "Steel Left" or "Steel Right" in the name. All
   lines of this leaf's side are placed on the origin plane that the face lies on, held to the origin across and to the level, linked to the leaf's sizes
   of the same name, and their Visible follows Show Steel Behind. That parameter is added when the leaf doesn't have it. Then the sizes change and go back.
2. The door. Every nested part with a Show Steel Behind is looked at in the background. Those with lines on their face are linked to the door's switch.
   The others, the steel parts with the old covered lines, are taken off the switch and turned off, so no line is drawn twice.

One transaction each, tested before and after Revit keeps it, and undone when anything is wrong. It never loads, saves or closes the open family.

NOT PROVEN IN REVIT YET: taking a nested part off a parameter by linking it to nothing, which is what Revit's reference says. Calls checked against
Poch\u00e9's Revit 2025 reference: FamilyManager: AddParameter SetDescription Set Types CurrentType AssociateElementParameterToFamilyParameter
GetAssociatedFamilyParameter CanElementParameterBeAssociated, BuiltInParameter.IS_VISIBLE_PARAM, Level.GetPlaneReference, View.ViewDirection, and those of
poche_family_swing and poche_family_engine.ways_in.
"""
import hashlib
import io
import os
import re
import sys
import time

from pyrevit import DB

import poche_family_report as report
import poche_family_run as run
import poche_family_swing as swing
from poche_family_engine import (FRONT, MM, NEAR, BuildError, first_line, is_2d, is_origin, mirrored, own_mistake, put_down, undo, upright, ways_in,
                                 whole_text)
from poche_names import name_of

LINES, SWITCHED = u"Steel lines", u"Steel switch"
SWITCH = u"Show Steel Behind"
WIDTH, HEIGHT = u"Leaf Width", u"Leaf Height"
MORE = u" Braces"                                    # the second drawing of a leaf ends in this
LEAF_STEPS = [u"finding the leaf and its sizes", u"placing, linking and locking", u"testing", u"keeping it", u"testing once more"]
DOOR_STEPS = [u"reading the switches", u"linking the panels", u"testing the switch", u"keeping it", u"testing once more"]
BY = {WIDTH: (50.0, -50.0), HEIGHT: (60.0, -60.0)}   # mm: how much a size changes in the tests. Any other: 1


# ---------------------------------------------------------------- what is there
def symbols(doc):
    """[(family name, type)] of the loaded line drawings."""
    out = []
    for s in swing.everything(doc, DB.FamilySymbol):
        if is_2d(s.Family) and re.search(r"steel (left|right)", name_of(s.Family), re.I):
            out.append((name_of(s.Family), s))
    return sorted(out, key=lambda t: t[0])


def placed(doc):
    ids = [s.Id.ToString() for _, s in symbols(doc)]
    return [i for i in swing.everything(doc, DB.FamilyInstance) if i.SuperComponent is None and i.Symbol.Id.ToString() in ids]


def side_of(title):
    """left or right, by the name of the open leaf. None when it says neither or both."""
    words = re.findall(r"[a-z]+", title.lower())
    said = [w for w in (u"left", u"right") if w in words]
    return said[0] if len(said) == 1 else None


def for_side(doc, side):
    """the loaded drawings of this side, one type of each family."""
    out = {}
    for name, s in symbols(doc):
        if re.search(r"steel %s(?![a-z])" % side, name, re.I):
            out.setdefault(name, s)
    return [(n, out[n]) for n in sorted(out)]


def lacking(names):
    """a leaf has two drawings, the tubes and the braces. Which of the two isn't loaded?"""
    return sorted(set([n[:-len(MORE)] if n.endswith(MORE) else n + MORE for n in names]) - set(names))


def switch_of(part):
    return part.LookupParameter(SWITCH)


def switched(doc):
    """the nested 3D parts that have the switch. An outer part's own parts show up too and are not among them."""
    return [i for i in swing.everything(doc, DB.FamilyInstance) if i.SuperComponent is None and not is_2d(i.Symbol.Family) and switch_of(i) is not None]


def host_switch(doc):
    hit = [p for p in doc.FamilyManager.Parameters if p.Definition.Name == SWITCH]
    return hit[0] if hit else None


def leaf_is_offered(doc):
    try:
        return not is_2d(doc.OwnerFamily) and bool(symbols(doc))
    except Exception:                                # only a question for the first window
        return False


def door_is_offered(doc):
    """a door with the switch, and at least one part that has it too and doesn't follow it yet."""
    try:
        if is_2d(doc.OwnerFamily) or host_switch(doc) is None:
            return False
        return bool([p for p in switched(doc) if doc.FamilyManager.GetAssociatedFamilyParameter(switch_of(p)) is None])
    except Exception:
        return False


def look_inside(doc):
    """{family name: True, False or why it can't be read}. True = it holds lines on its face. No change may be open."""
    out = {}
    for part in switched(doc):
        family = part.Symbol.Family
        name, inner = name_of(family), None
        if name in out:
            continue
        try:
            if not family.IsEditable:
                raise BuildError(u"Revit says it can't be edited.")
            inner = doc.EditFamily(family)
            out[name] = bool(placed(inner))
        except Exception as ex:
            if own_mistake(ex):
                raise
            out[name] = first_line(ex)
        finally:
            if inner is not None:
                inner.Close(False)
    return out


def this_code():
    text = u""
    for n in ("poche_family_steel.py", "poche_family_swing.py"):
        with io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), n), encoding="utf-8") as f:
            text += f.read().replace(u"\r\n", u"\n")
    return u"" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def same(name):
    """a size's name without the ways it can be written: Panel_Width is Leaf Width."""
    return re.sub(r"[ _]+", u" ", name.lower()).replace(u"panel ", u"leaf ").strip()


class Job(swing.Work):
    """what both jobs share. The windows, the report and the undo of one try come from the swing tool."""
    steps, settles = LEAF_STEPS, u""

    def __init__(self, doc, say):
        swing.Work.__init__(self, doc, None, swing.START, False, say)
        self.fm, self.shown = doc.FamilyManager, True     # there is no swing to look for
        self.count = 0

    def start(self, k):
        self.step, self.item = k, u""
        self.say(self.steps[k])

    def tell(self, asked, answer, expected=None):
        self.say(u"%s: %s" % (asked, answer))
        self.told.append({"settles": self.settles, "asked": asked, "expected": expected, "answer": answer})

    def tie(self, setting, p, words):
        """link one setting of a part to a parameter of the open family, or to nothing."""
        if setting is None:
            raise BuildError(u"%s is not there." % words)
        if not self.fm.CanElementParameterBeAssociated(setting):
            raise BuildError(u"Revit says %s can't be linked." % words)
        self.fm.AssociateElementParameterToFamilyParameter(setting, p)
        now = self.fm.GetAssociatedFamilyParameter(setting)
        if (now is None) != (p is None) or p is not None and now.Id != p.Id:
            raise BuildError(u"%s didn't take its link." % words)

    def case(self, name, sizes, when):
        """sizes = [(parameter, value as Revit keeps it)]. Tried, judged and undone."""
        self.item = name
        change = DB.SubTransaction(self.doc)
        change.Start()
        numbers = {}
        try:
            for p, v in sizes:
                self.fm.Set(p, v)
                numbers[p.Definition.Name] = v if isinstance(v, int) else round(v * MM, 3)
            self.doc.Regenerate()
            faults = self.faults()
        except Exception as ex:
            if own_mistake(ex):
                raise
            faults = [first_line(ex)]
        finally:
            change.RollBack()
        self.doc.Regenerate()
        self.cases.append({"name": name + when, "numbers": numbers, "faults": faults})

    def judge(self):
        self.item = u""
        bad = [c for c in self.cases if c["faults"]]
        if bad:
            raise BuildError(u"%s: %s" % (bad[0]["name"], bad[0]["faults"][0]))


class Leaf(Job):
    settles = u"placing dashed lines on the face of a leaf with a script"

    def __init__(self, doc, items, say):
        Job.__init__(self, doc, say)
        self.items, self.parts, self.sizes = items, [], []

    def names(self):
        out = dict((p.Id.ToString(), n) for n, p, _ in self.parts if p.IsValidObject)
        out.update((l.Id.ToString(), u"a lock of %s" % n) for n, _, locks in self.parts for l in locks if l.IsValidObject)
        return out

    def find(self):
        doc = self.doc
        if placed(doc):
            raise BuildError(u"The steel lines are in this family already.")
        planes = [p for p in swing.everything(doc, DB.ReferencePlane) if is_origin(p)]
        across, along = [[p for p in planes if abs(getattr(p.Normal, a)) > 0.999] for a in ("X", "Y")]
        levels = sorted(swing.everything(doc, DB.Level), key=lambda l: abs(l.Elevation))
        views = [v for v in swing.everything(doc, DB.View) if v.ViewType == DB.ViewType.Elevation and not v.IsTemplate and v.ViewDirection.Y < -0.999]
        if len(across) != 1 or len(along) != 1 or not levels or not views:
            raise BuildError(u"The family should have two origin planes, a level and a front view. One is missing.")
        self.near, self.face, self.level, self.view = across[0], along[0], levels[0], sorted(views, key=name_of)[0]
        self.tell(u"the lines lie on", name_of(self.face))
        self.tell(u"they are held to", u"%s and %s" % (name_of(self.near), name_of(self.level)))

    def switch(self):
        p = host_switch(self.doc)
        if p is None:
            p = self.fm.AddParameter(SWITCH, DB.GroupTypeId.Visibility, DB.SpecTypeId.Boolean.YesNo, True)
            self.fm.SetDescription(p, u"Dashed lines of the steel frame on the stone, in front views. Set by the family around it.")
            now = self.fm.CurrentType
            for t in list(self.fm.Types):
                self.fm.CurrentType = t
                self.fm.Set(p, 0)
            if now is not None:
                self.fm.CurrentType = now
            self.tell(SWITCH, u"added, off")
        else:
            self.tell(SWITCH, u"was there already")
        if not p.IsInstance:
            raise BuildError(u"'%s' is a type parameter here. It should be an instance one." % SWITCH)
        self.param = p

    def place_all(self):
        self.switch()
        for name, symbol in self.items:
            self.item = name
            if not symbol.IsActive:
                symbol.Activate()
                self.doc.Regenerate()
            self.parts.append(self.place_one(name, symbol))
        self.count, self.item = len(self.parts), u""

    def place_one(self, name, symbol):
        spot, tried = self.spot(), []
        for how, put in ways_in(self.doc, symbol, spot, self.view, self.face, self.level):
            trial, had = DB.SubTransaction(self.doc), len(self.sizes)
            trial.Start()
            try:
                part = put_down(self.doc, put)
                upright(self.doc, part, self.view)
                if mirrored(part, self.view):
                    raise BuildError(u"It is mirrored there.")
                self.link_sizes(name, part)
                now = part.Location.Point
                by = DB.XYZ(spot.X - now.X, 0, spot.Z - now.Z)
                if by.GetLength() * MM > 1e-6:
                    DB.ElementTransformUtils.MoveElement(self.doc, part.Id, by)
                    self.doc.Regenerate()
                kinds = DB.FamilyInstanceReferenceType
                locks = [self.hold(part, self.near.GetReference(), kinds.CenterLeftRight, name_of(self.near)),
                         self.hold(part, self.level.GetPlaneReference(), kinds.CenterFrontBack, name_of(self.level))]
                self.tie(part.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM), self.param, u"Visible of %s" % name)
                self.doc.Regenerate()
                trial.Commit()
            except Exception as ex:
                trial.RollBack()
                del self.sizes[had:]
                if own_mistake(ex):
                    raise
                tried.append(u"%s: %s" % (how, first_line(ex)))
                continue
            for t in tried:
                self.tell(u"%s, placed" % name, t)
            self.tell(u"%s, placed" % name, how)
            self.lift(name, part)
            return name, part, locks
        raise BuildError(u"Revit took no way to place, link and lock it. %s" % u" ".join(tried))

    def spot(self):
        return DB.XYZ(self.near.GetPlane().Origin.X, self.face.GetPlane().Origin.Y, self.level.Elevation)

    def link_sizes(self, name, part):
        """every size that the drawing keeps for each placed one, without a formula of its own, goes to the leaf's size of the same name."""
        mine, done = dict((same(p.Definition.Name), p) for p in self.fm.Parameters if u"%s" % p.StorageType == u"Double"), []
        for setting in list(part.Parameters):
            if u"%s" % setting.StorageType != u"Double" or setting.IsReadOnly or setting.Definition is None:
                continue
            inner = setting.Definition.Name
            if u"formula" in inner.lower() or setting.Id.Value < 0:
                continue
            host = mine.get(same(inner))
            if host is None:
                raise BuildError(u"This leaf has no size called '%s'." % inner)
            self.tie(setting, host, u"'%s' of %s" % (inner, name))
            done.append(inner)
            self.sizes.append((name, inner, host))
        if WIDTH not in done or HEIGHT not in done:
            raise BuildError(u"%s has no %s or no %s to link." % (name, WIDTH, HEIGHT))
        self.doc.Regenerate()

    def hold(self, part, ref, kind, words):
        refs = list(part.GetReferences(kind))
        if len(refs) != 1:
            raise BuildError(u"It gives %d references for its middle. It should give one." % len(refs))
        first = None
        for a, b in ((ref, refs[0]), (refs[0], ref)):
            trial = DB.SubTransaction(self.doc)
            trial.Start()
            try:
                lock = self.doc.FamilyCreate.NewAlignment(self.view, a, b)
                if not lock.IsLocked:
                    lock.IsLocked = True
                if not lock.IsLocked:
                    raise BuildError(u"The lock doesn't close.")
                trial.Commit()
                return lock
            except Exception as ex:
                trial.RollBack()
                if own_mistake(ex):
                    raise
                first = first or first_line(ex)
        raise BuildError(u"It can't be locked to '%s': %s" % (words, first))

    def lift(self, name, part):
        p, on = part.LookupParameter(FRONT), False
        try:
            if p is not None and p.AsInteger() != 1:
                p.Set(1)
            on = p is not None and p.AsInteger() == 1
        except Exception:
            on = False
        self.tell(u"%s, %s" % (name, FRONT), u"on" if on else u"not set", u"on")
        if not on:
            self.by_hand.append(u"Select %s in the Front view and tick '%s' in Properties, if it is there." % (name, FRONT))

    def faults(self):
        out, want = [], self.spot()
        value = lambda p: self.fm.CurrentType.AsDouble(p)
        shows = self.fm.CurrentType.AsInteger(self.param)
        for name, part, _ in self.parts:
            if not part.IsValidObject:
                out.append(u"%s is gone." % name)
                continue
            now = part.Location.Point
            off = max(abs(now.X - want.X), abs(now.Z - want.Z)) * MM
            if off > NEAR:
                out.append(u"%s is %.2f mm from its corner of the leaf." % (name, off))
            if part.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM).AsInteger() != shows:
                out.append(u"%s doesn't follow %s." % (name, SWITCH))
            for inner, host in [(i, h) for n, i, h in self.sizes if n == name]:
                a, b = part.LookupParameter(inner).AsDouble() * MM, (value(host) or 0) * MM
                if abs(a - b) > NEAR:
                    out.append(u"%s in %s is %.2f. %s is %.2f." % (inner, name, a, host.Definition.Name, b))
        return out

    def test(self, when=u""):
        self.case(u"as it is", [], when)
        self.case(u"%s on" % SWITCH, [(self.param, 1)], when)
        self.case(u"%s off" % SWITCH, [(self.param, 0)], when)
        done = []
        for _, inner, host in self.sizes:
            if inner in done or host.Formula:        # a worked out size can't be typed
                continue
            done.append(inner)
            for by in BY.get(inner, (1.0,)):
                self.case(u"%s %+g" % (host.Definition.Name, by), [(host, self.fm.CurrentType.AsDouble(host) + by / MM)], when)
        self.case(u"back as it was", [], when)
        self.judge()


class Door(Job):
    steps, settles = DOOR_STEPS, u"linking the switch of nested parts with a script"

    def __init__(self, doc, inside, say):
        Job.__init__(self, doc, say)
        self.inside, self.on, self.off = inside, [], []

    def names(self):
        return dict((p.Id.ToString(), name_of(p.Symbol.Family)) for p in switched(self.doc))

    def find(self):
        self.param = host_switch(self.doc)
        if self.param is None:
            raise BuildError(u"This door has no %s." % SWITCH)
        for p in switched(self.doc):
            name = name_of(p.Symbol.Family)
            if self.inside.get(name) not in (True, False):
                raise BuildError(u"Poch\u00e9 couldn't look inside %s: %s" % (name, self.inside.get(name)))
            (self.on if self.inside[name] else self.off).append((p.Id, name))
        if not self.on:
            raise BuildError(u"No panel in this door has the new steel lines.")

    def connect(self):
        for i, name in self.on:
            self.item = name
            self.tie(switch_of(self.doc.GetElement(i)), self.param, u"%s of %s" % (SWITCH, name))
        for i, name in self.off:
            self.item = name
            p = switch_of(self.doc.GetElement(i))
            if self.fm.GetAssociatedFamilyParameter(p) is not None:
                self.tie(p, None, u"%s of %s" % (SWITCH, name))
            p = switch_of(self.doc.GetElement(i))
            if p.AsInteger() != 0:
                p.Set(0)
        self.doc.Regenerate()
        self.count, self.item = len(self.on), u""
        self.tell(u"follow the switch", u", ".join(sorted(n for _, n in self.on)))
        self.tell(u"old lines turned off", u", ".join(sorted(n for _, n in self.off)) or u"none")

    def faults(self):
        out, shows = [], self.fm.CurrentType.AsInteger(self.param)
        for rows, want in ((self.on, shows), (self.off, 0)):
            for i, name in rows:
                p = self.doc.GetElement(i)
                if p is None:
                    out.append(u"%s is gone." % name)
                elif switch_of(p).AsInteger() != want:
                    out.append(u"%s of %s is %d. It should be %d." % (SWITCH, name, switch_of(p).AsInteger(), want))
        return out

    def test(self, when=u""):
        for words, sizes in ((u"as it is", []), (u"%s on" % SWITCH, [(self.param, 1)]), (u"%s off" % SWITCH, [(self.param, 0)])):
            self.case(words, sizes, when)
        self.judge()


def do(w, doc, work, name, title, folder, how, listen, where):
    """one transaction: find, change, test, keep, test again. Then the report."""
    when = u"" + time.strftime("%Y-%m-%d %H:%M")
    versions = dict(run.about_run(doc, how, None), steel=this_code())
    broke, undone, kept = None, True, False
    change = DB.Transaction(doc, title)
    again = None
    try:
        change.Start()
        if listen:
            listen(change, w.said, w.names)
        w.start(0)
        w.find()
        w.start(1)
        work()
        w.start(2)
        w.test()
        w.start(3)
        if change.Commit() != DB.TransactionStatus.Committed:
            raise BuildError(u"Revit didn't keep it. %s" % u" ".join(m["text"] for m in w.said if m["error"]))
        kept = True
        w.start(4)
        again = DB.Transaction(doc, "Poche: test the steel lines")
        again.Start()
        if listen:
            listen(again, [], w.names)
        w.test(u", after Revit kept it")
    except Exception as ex:
        lines = swing.lines_of(sys.exc_info()[2], (u"poche_family_steel", u"poche_family_swing"))
        if change.GetStatus() == DB.TransactionStatus.Started:
            undone = undo(change)
        broke = report.make_break(w.steps[w.step], first_line(ex), type(ex).__name__, None, u"poche_family_steel.py" if lines else u"", w.item, lines, undone=undone and not kept, words=whole_text(ex))
        broke.update(step_number=w.step + 1, steps=len(w.steps))
    finally:
        if again is not None and again.GetStatus() == DB.TransactionStatus.Started:
            undo(again)
    w.hidden = w.count
    done = swing.saved(doc, w, name, where, when, versions, folder, w.say, broke, undone, kept)
    done["steps"] = steps(done["report"])
    return done


def progress(folder, name):
    return run.Progress(folder, u"%s in progress %s.txt" % (name, time.strftime("%Y-%m-%d %H%M%S")))


def put_in(doc, items, folder, how, listen=None, where=u"revit"):
    w = Leaf(doc, items, progress(folder, LINES))
    return do(w, doc, w.place_all, LINES, "Poche: steel lines on the face", folder, how, listen, where)


def connect(doc, inside, folder, how, listen=None, where=u"revit"):
    w = Door(doc, inside, progress(folder, SWITCHED))
    return do(w, doc, w.connect, SWITCHED, "Poche: link Show Steel Behind", folder, how, listen, where)


def headline(r):
    lines = r["job"].startswith(LINES)
    if not r["break"]:
        return (u"%d drawings of steel lines are on the face, and they followed every test." if lines else u"The switch works %d panels now, and the old lines are off.") % r["hidden"]
    if r["kept"]:
        return u"It is in the family, but it failed the test after Revit kept it."
    return u"Nothing in the family was changed." if r["undone"] else u"It stopped halfway and could not be undone."


def steps(r):
    if r["break"] and r["kept"]:
        return [u"Press Ctrl+Z once to take it out again.", u"Send the report to Claude."]
    if r["break"]:
        return [u"Send the report to Claude."] if r["undone"] else [u"Close this family without saving.", u"Send the report to Claude."]
    if r["job"].startswith(LINES):
        return r["by_hand_after"] + [u"Save the panel. The family editor may show the lines in grey, because the switch is off.", u"Send the report to Claude."]
    return [u"Save the door and load it into the project.", u"In a front view, tick %s on the door: the dashed lines should show." % SWITCH,
            u"If it is wrong, press Ctrl+Z once in the door family.", u"Send the report and a picture to Claude."]


def page(done):
    lines = done["report"]["job"].startswith(LINES)
    return swing.page(done, headline, counted=u"Drawings placed" if lines else u"Panels linked")
