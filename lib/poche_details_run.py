# -*- coding: utf-8 -*-
"""What the Detail Starter and the two Detail Keynotes buttons share: the detail files, checking the notes, the report, and
finding the detail in the open view. Revit API: see lib/poche_details_revit.py.
"""
import os
import traceback

import poche_details as P
import poche_details_revit as R
import poche_details_window as W
import poche_dialogs as D
import poche_keynotes_add as A
from poche_sheetcheck_revit import model_key, model_path


class Run(object):
    def __init__(self, doc, exchange, name=W.EYE):
        self.doc, self.exchange, self.name = doc, exchange, name
        self.home, self.sets = os.path.join(exchange, u"details"), []
        self.memory = P.Memory(os.path.join(self.home, u"words", u"words.json"))
        self.locks = P.Locks(os.path.join(self.home, u"words", u"may write.json"))
        self.done = None                                             # what is changed already, in words, once something is

    def go(self, main):
        """runs a button. An error that nobody expected gets a window and the report, never a raw screen. What was open in the
        model is taken back by its own step before it comes here."""
        try:
            main()
        except Exception as ex:
            whole = traceback.format_exc()
            path = self._write([self.name, u"Stopped by an error. %s" % (self.done or u"Nothing was changed."), u"%s" % whole])
            self.say(u"Something went wrong" if self.done else u"Nothing was changed",
                     (self.done or u"Poch\u00e9 stopped on something it didn't expect.") + u" Send the report.",
                     u"%s\n%s" % (ex, u"The report: %s" % path if path else whole))

    def _write(self, lines):
        path = os.path.join(self.home, u"report", u"last run.txt")
        try:
            P.write_text(path, u"\n".join(lines))
            return path
        except (IOError, OSError):
            return None

    def say(self, title, message, detail=None):
        D.notice(title, message, detail=detail, eyebrow=self.name)

    def ready(self):
        """a project is open and there is a detail file. Otherwise it says what is missing."""
        if self.doc is None or self.doc.IsFamilyDocument:
            self.say(u"Open a project first", u"Details go on a project's sheet, not in a family.")
            return False
        self.model = model_key(model_path(self.doc))
        self.sets, bad = P.read_sets([(self.home, u""), (os.path.join(os.path.expanduser(u"~"), u"Downloads"), u"Poche details ")])
        if not self.sets:
            self.say(u"No details yet", u"Put a detail file (Poche details ... .json) in Downloads, then try again.",
                     u"\n".join(u"%s: %s" % b for b in bad) or None)
        return bool(self.sets)

    def here(self, view, picked):
        """(Spot, State with only that detail) in the open view or sheet. picked: ids of what is selected. None when there is none."""
        known, spots = {}, R.spots(self.doc, view)
        for s in self.sets:
            for v in s[u"views"]:
                known.setdefault(v[u"family"], (s, v))
        mine = [x for x in spots if x.family in known]
        if not mine:
            seen = sorted(set(x.family for x in spots))
            self.say(u"No detail Poch\u00e9 knows is in this view",
                     u"Open the view or the sheet that holds the detail. A detail also needs its own detail file.",
                     u"In this view: %s" % (u", ".join(seen) if seen else u"no detail families"))
            return None
        chosen = [x for x in mine if x.detail.Id.ToString() in picked] or mine
        spot = chosen[0]
        if len(chosen) > 1:
            i = D.choose(u"Which detail?", [(u"%d" % n, known[x.family][1][u"title"], u"%s, %s" % (R.name_of(x.view), x.family))
                                            for n, x in enumerate(chosen)], eyebrow=self.name)
            if i is None:
                return None
            spot = chosen[int(i)]
        s, v = known[spot.family]
        state = W.State([s])
        state.ticked = [v[u"title"]]
        return spot, state

    def notes(self, state, alone=False):
        """what the notes say, until each has a code or is left out on purpose. False when the window was closed.
        alone: nothing is drawn after this. Poché only writes to the keynote file when a person allowed it for this model."""
        doc, memory, model = self.doc, self.memory, self.model
        keys = P.keys_of(state.views())
        while True:
            table = P.open_notes(R.keynotes(doc))
            state.matches = P.match(state.set, keys, table, memory.of(model, state.set))
            state.words, state.ticks = {}, {}
            state.locked = self.locks.locked(model)
            what = W.words(state, table, alone)
            if state.locked or what in (W.ADD, W.GO):                    # closing the window never allows it
                self.locks.keep(model, state.locked)
            memory.keep(model, state.set, state.words, state.ticks)
            if what in (None, W.BACK):
                return False
            state.matches = P.match(state.set, keys, table, memory.of(model, state.set))
            if what == W.GO or self.locks.locked(model):                 # then nothing reaches the keynote file
                return True
            codes = A.add(doc, os.path.join(self.exchange, u"keynotes"), P.to_add(state.set, state.matches))
            if codes is None:                                            # its window has said why
                continue
            self.done = u"The notes were added to the keynote file, but Poch\u00e9 stopped after that."
            # the words may have been changed there too: what the file says now is what the detail says
            now = dict(P.open_notes(R.keynotes(doc)))
            by_words = dict((P.plain(t), now[c]) for t, c in codes.items() if c in now)
            memory.keep(model, state.set, dict((k, by_words[P.plain(m.text)]) for k, m in state.matches.items()
                                               if m.state == P.MISSING and P.plain(m.text) in by_words))
            state.matches = P.match(state.set, keys, P.open_notes(R.keynotes(doc)), memory.of(model, state.set))
            if not any(m.state == P.MISSING for m in state.matches.values()):
                return True


    def codes(self, s, views, matches):
        """parts that hold another project's codes: ([the Swaps a person ticked], [for the preview], [for the report]).
        Ticked from the start, but not a part that other drawings use too: its keynotes there would change as well."""
        ours = set(v[u"family"] for x in self.sets for v in x[u"views"])
        swaps, stale = R.wrong_codes(self.doc, s, views, matches, P.open_notes(R.keynotes(self.doc)), ours)
        picked, notes, said = [], [], list(stale)
        if swaps:
            rows = [(i, u"%s to %s" % (x.old, x.new), u"%s, %s" % x.part,
                     (u"also used %d time%s outside our details" % (x.other, u"" if x.other == 1 else u"s")) if x.other else None)
                    for i, x in enumerate(swaps)]
            other = sum(1 for x in swaps if x.other)
            got = D.pick(rows, u"Replace these codes?", u"These parts came with another project's codes. Poch\u00e9 puts this project's code on the "
                         u"ones you tick." + (u" A part that other drawings use too isn't ticked: its keynotes there would change as well." if other else u""),
                         multiselect=True, button=u"Replace the ticked ones", no=u"Keep them all", lead_width=130,
                         preselect=[i for i, x in enumerate(swaps) if not x.other], eyebrow=self.name, width=760) or []
            picked = [x for i, x in enumerate(swaps) if i in got]
            said += [u"%s, %s: %s to %s, %s. The old one says here: %s. Used outside our details: %d." % (
                x.part + (x.old, x.new, u"replaced" if x in picked else u"kept", x.now or u"nothing", x.other)) for x in swaps]
            if len(picked) < len(swaps):
                notes.append(u"Codes kept that say something else here: %s." % u", ".join(sorted(set(x.old for x in swaps if x not in picked))))
        if stale:
            notes.append(u"%d part%s the wrong code, and there is no code to put instead yet. Keynotes on %s read wrong." % (
                len(stale), u" has" if len(stale) == 1 else u"s have", u"it" if len(stale) == 1 else u"them"))
        return picked, notes, said

    def report(self, plan, one, stopped=None):
        """every reason, in a file: the preview shows only a few. Its path, or None when it can't be written."""
        lines = [u"%s, %s" % (self.name, plan.set[u"name"]),
                 u"Copied from: %s" % (R.where(self.doc, one) if one is not None else u"no keynote placed by hand yet"),
                 u"Details: %s" % u", ".join(v[u"title"] for v in plan.views)]
        if stopped:
            lines += [u"Revit stopped it: %s" % stopped]
        ways = plan.ways or {}
        lines += [u"Keynotes on a part: %d, on a keynote point: %d, left out: %d" % (
            sum(1 for w in ways.values() if w == R.PART), sum(1 for w in ways.values() if w == R.POINT), len(plan.why))]
        lines += [u"%s, %s: %s" % (title, text, u" ".join(said)) for title, text, said in plan.why]
        gone = sorted(m.text for m in plan.matches.values() if m.state == P.MISSING)
        lines += [u"This project's keynote file is %s." % (u"only read" if self.locks.locked(self.model) else u"one Poch\u00e9 may add notes to")]
        lines += [u"Not in the keynote file, so left out: %s" % text for text in gone]
        lines += plan.said
        return self._write(lines)
