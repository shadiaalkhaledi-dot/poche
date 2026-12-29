# -*- coding: utf-8 -*-
"""The Keynotes steps around the window: find the project's files, open the window, save, reload. For the Keynotes button,
and for any Poché tool that needs notes in the project's file (lib/poche_keynotes_add.py).

    Keynotes(doc, home).main()           the button
    Keynotes(doc, home).add(notes)       another tool's notes, reviewed and saved the same way
"""
import io
import os

from pyrevit import forms, revit
import poche_dialogs as D
import poche_keynotes as K
import poche_keynotes_desk as N
import poche_keynotes_excel as E
import poche_keynotes_project as P
import poche_keynotes_revit as R
import poche_keynotes_try as T
import poche_keynotes_window as W
import poche_spelling as S
from poche_sheetcheck_revit import model_key, model_path

EYE = u"Keynotes"


class Keynotes(object):
    def __init__(self, doc, home):
        """home: exchange\\keynotes, where Poché keeps what it remembers."""
        self.doc, self.home, self.memory = doc, home, N.Memory(os.path.join(home, u"projects.json"))

    @staticmethod
    def find_file(what):
        if what == u"excel":
            return forms.pick_file(files_filter=u"Keynote Excel (*.xlsm;*.xlsx)|*.xlsm;*.xlsx")
        return forms.pick_file(files_filter=u"Keynote text file (*.txt)|*.txt")

    def ask_files(self, linked, near):
        """(text, excel), or None when the person closed the question. near: an Excel that most likely writes the file."""
        there = linked and os.path.isfile(linked)
        options = []
        if near:
            options.append((u"near", u"Use %s" % os.path.basename(near), u"Poch\u00e9 found this Excel beside the text file."))
        options.append((u"excel", u"Find the Excel", u"Changes go to the Excel, and from there to the text file."))
        if there:
            options.append((u"none", u"There is no Excel", u"Changes go straight to %s." % os.path.basename(linked)))
        else:
            options.append((u"text", u"Find the text file", u"For a team that works without an Excel."))
        message = u"This model is linked to %s. " % os.path.basename(linked) if linked else u"This model isn't linked to a keynote file. "
        if linked and not there:
            message += u"Poch\u00e9 can't open it from here. "
        key = D.choose(u"Which keynote file does this project use?", options, eyebrow=EYE, detail=linked if linked else None,
                       message=message + u"Poch\u00e9 remembers your answer for this project.")
        if key is None:
            return None
        text = linked if there else None
        if key == u"none":
            return text, None
        path = near if key == u"near" else self.find_file(key)
        if not path:
            return None
        return (text, path) if key != u"text" else (path, None)

    def open_project(self, model, again=False):
        """the project's files, read. None when the person stopped."""
        linked = R.linked_file(self.doc)
        there = linked if linked and os.path.isfile(linked) else None
        while True:
            known = self.memory.get(model)
            text, excel = there or known.get(u"text"), known.get(u"excel")
            ready = u"excel" in known and not again and (not excel or os.path.isfile(excel)) and \
                (excel or text and os.path.isfile(text))
            if not ready:
                found = self.ask_files(linked, N.beside(there) if there else None)
                if found is None:
                    return None
                text, excel = found
            try:
                project = P.Project(text, excel)
            except Exception as ex:
                D.notice(u"Poch\u00e9 can't read this file", u"%s" % ex, detail=excel or text, ok=u"Choose again", eyebrow=EYE)
                again = True
                continue
            self.memory.keep(model, text=project.text, excel=excel or u"")
            return project, linked

    def tried(self, project):
        """the first save on this computer is tried on a copy. True when the way of writing works here."""
        if not project.excel or self.memory.tried() == E.WAY:
            return True
        if not D.confirm(u"Try it on a copy first?", u"This is the first time Poch\u00e9 writes to an Excel on this computer. It copies "
                         u"your Excel, changes only the copy and checks it. That takes up to a minute, and Revit waits.",
                         yes=u"Try it on a copy", no=u"Not now", eyebrow=EYE):
            return False
        report = T.run(project.excel, self.home)
        saved = os.path.join(report.folder, u"Report.txt")
        with io.open(saved, "w", encoding="utf-8", newline=u"") as f:
            f.write(report.as_text())
        if report.good():
            self.memory.tried(E.WAY)
            return True
        failed = u"\n".join(u"%s%s" % (what, u": " + more if more else u"") for state, what, more in report.lines if not state)
        if D.confirm(u"The test on a copy failed", u"Your Excel was not changed. Your changes are still in the window.",
                     yes=u"Open the report", no=u"Back to the notes", detail=failed, eyebrow=EYE):
            os.startfile(report.folder)
        return False

    @staticmethod
    def settle(desk, conflicts):
        """asks for every note that someone else changed too. False when the person closed the question."""
        for c in conflicts:
            ours = c.change.now[0] if c.change.now else u"Removed"
            theirs = c.theirs[0] if c.theirs else u"Removed"
            key = D.choose(u"Someone else changed %s too" % c.code, [
                (u"theirs", u"Keep theirs", theirs), (u"mine", u"Use mine", ours)],
                message=u"It changed after you opened this window. Nothing was written yet.", eyebrow=EYE)
            if key is None:
                return False
            desk.settle(c, key == u"mine")
        return True

    @staticmethod
    def same(project, linked):
        """True when the model is linked to the text file this project writes."""
        return bool(linked) and os.path.normcase(os.path.normpath(linked)) == os.path.normcase(os.path.normpath(project.text))

    def reload(self, project, linked):
        """(what to say). Raises when Revit refuses."""
        same = self.same(project, linked)
        told = R.reload_keynotes(self.doc, project.text, same)
        return [u"Keynotes reloaded in this model" if same else u"This model is now linked to the text file"] + (
            [u"Revit also said: " + u"; ".join(told[:5])] if told else [])

    def finish(self, project, linked, out, publish):
        """reloads the keynotes, then says what happened. True when the model has them."""
        loaded = False
        said, problem = list(out.said), out.problem
        if publish and out.wrote_text:
            try:
                said += self.reload(project, linked)
                loaded = True
            except Exception as ex:
                problem = u"Revit could not reload the keynotes: %s" % ex
        if out.kept:
            said += [u"", u"Copies from before this save, in case you need them:"] + out.kept
        D.notice(u"Saved, with one problem" if problem else u"Saved", problem, detail=u"\n".join(said), eyebrow=EYE)
        return loaded

    def ask_library(self, model, folders):
        """which finishes library this project uses. (name, finishes), or None when the person closed the question."""
        found = N.libraries(folders)
        if not found:
            D.notice(u"No finishes library yet", u"On your keynotes page, open Finishes, choose the project and press Save all for "
                     u"Poch\u00e9. The file goes to your Downloads. Then press Finishes library here again.", ok=u"Back to the notes", eyebrow=EYE)
            return None
        names = sorted(found)
        key = D.choose(u"Which finishes library does this project use?", [
            (name, name, u"%d finishes, saved %s" % (len(found[name][u"finishes"]), found[name][u"made"][:10] or u"on an unknown date"))
            for name in names] + [(u"", u"None", u"Only this project's own notes.")],
            message=u"Every project has its own. Poch\u00e9 remembers your answer for this project.", eyebrow=EYE)
        if key is None:
            return None
        self.memory.keep(model, finishes=key)
        return self.open_library(key, found)

    def open_library(self, name, found):
        """(name, finishes), and a copy of the file beside Poch\u00e9's other notes."""
        if name not in found:
            return u"", []
        try:
            N.keep_library(self.home, found[name])
        except (IOError, OSError):
            pass                                                         # the one in Downloads still works
        return name, found[name][u"finishes"]

    def work(self, project, linked, model, notes=()):
        """one window, opened again until it is saved or closed. True to choose another file. notes: what another tool needs,
        and self.codes gets the answer."""
        rows = project.rows()
        folders = [self.home, os.path.join(os.path.expanduser(u"~"), u"Downloads")]
        found = R.used(self.doc, dict((r.code, r.text) for r in rows if r.code and r.text))
        desk = N.Desk(rows, found.uses, N.bank_notes(folders), N.page_notes(folders, model),
                      S.open_speller(os.path.join(self.home, u"known words.txt")), found.types, found.unread)
        desk.use_library(*self.open_library(self.memory.get(model).get(u"finishes"), N.libraries(folders)))
        review = bool(notes)
        if notes:
            if not desk.groups() and [n for n in notes if n[u"text"] not in desk.wanted(notes)]:
                D.notice(u"This list needs a title first", u"Every note goes under a title, and this list has none. Add one in the %s, "
                         u"then try again." % project.target, eyebrow=EYE)
                return False
            desk.want(notes)
            if not desk.changes() and not project.extra(desk):
                if not self.same(project, linked) and not D.confirm(
                        u"Link this model to another keynote file?", u"The notes are all there, but this model reads its keynotes "
                        u"from another file, or from none.", yes=u"Link it", no=u"Leave it",
                        detail=u"Now: %s\nThen: %s" % (linked or u"no file", project.text), eyebrow=EYE):
                    return False
                try:                                                     # the project has them all: the model may be behind
                    self.reload(project, linked)
                    self.codes = desk.wanted(notes)
                except Exception as ex:
                    D.notice(u"Revit could not reload the keynotes", u"%s" % ex, eyebrow=EYE)
                return False
        while True:
            what, publish = W.show(desk, project.about(), project.target, K.habits(desk.rows), project.extra, review,
                                   lambda: self.ask_library(model, folders), bool(notes))
            if what == W.SELECT:
                try:
                    R.select(revit.uidoc, found.ids[desk.lost])
                except Exception as ex:
                    D.notice(u"Revit couldn't show these tags", u"%s" % ex, detail=desk.places(desk.lost), eyebrow=EYE)
                return False
            if what != W.SAVE:
                return what == W.FILES
            review = True
            reason = E.why_not(project.excel) if project.excel and desk.changes() else None
            if reason:                                                   # before the test on a copy, which takes a minute
                D.notice(u"Nothing was saved", reason, detail=u"Your changes are still in the window.", ok=u"Back to the notes",
                         eyebrow=EYE)
                continue
            if desk.changes() and not self.tried(project):
                continue
            try:
                out = project.save(desk, publish)
            except Exception as ex:
                D.notice(u"Nothing was saved", u"%s" % ex, detail=u"Your changes are still in the window.", ok=u"Back to the notes",
                         eyebrow=EYE)
                continue
            if out.conflicts:
                self.settle(desk, out.conflicts)
                continue
            if self.finish(project, linked, out, publish) and notes:
                self.codes = desk.wanted(notes)
            return False

    def main(self):
        self.add(())

    def add(self, notes):
        """{its text as asked: code} for the notes that are in the project's file and in this model now. None when that failed or
        the person closed the window: the window has said why."""
        self.codes = None
        if self.doc is None or self.doc.IsFamilyDocument:
            D.notice(u"Open a project first", u"Keynotes belong to a project, not to a family.", eyebrow=EYE)
            return None
        model, again = model_key(model_path(self.doc)), False
        while True:
            found = self.open_project(model, again)
            if found is None or not self.work(found[0], found[1], model, notes):
                return self.codes
            again = True
