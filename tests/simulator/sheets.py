# -*- coding: utf-8 -*-
"""A made-up Revit project with linked models, for running all of Sheet Clash without Revit.

    import sheets
    project = sheets.Project()             a host on the cloud and its links. Change it between runs
    said = sheets.run(project, folder, quick=True, answers={...})      one press of a button

Runs in Python 3 and in the IronPython 2.7.12 that Revit's Poché has. It stands in for the calls Sheet Clash makes
and refuses what Revit refuses there, no more: it can't show that a call works in Revit. Every name is made up."""
import os
import sys
import types


class Id(object):
    def __init__(self, v):
        self.v = v

    def ToString(self):
        return u"%d" % self.v

    def __eq__(self, other):
        return isinstance(other, Id) and other.v == self.v

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        return hash(self.v)


Id.InvalidElementId = Id(-1)
NEXT = [1000]


class Element(object):
    def __init__(self, name=u"", **kw):
        NEXT[0] += 1
        self.Id, self.UniqueId, self.Name = Id(NEXT[0]), u"uid-%d" % NEXT[0], name
        self.__dict__.update(kw)

    def get_Parameter(self, which):
        return None


class TitleBlock(Element):
    pass


class ScheduleSheetInstance(Element):
    pass


class SheetCollection(Element):
    pass


class Revision(Element):
    pass


class ViewSheetSet(Element):
    pass


class ViewSchedule(Element):
    pass


class RevitLinkInstance(Element):
    def GetTypeId(self):
        return self.link.Id

    def GetLinkDocument(self):
        return self.link.doc if self.link.loaded else None


class RevitLinkType(object):
    """IronPython can't read the name of a link type, so this one has none to read."""
    IsNestedLink = False

    def __init__(self, name, doc, loaded=True):
        NEXT[0] += 1
        self.Id, self.text, self.doc, self.loaded = Id(NEXT[0]), name, doc, loaded

    def GetLinkedFileStatus(self):
        return u"Loaded" if self.loaded else u"Unloaded"

    def GetExternalFileReference(self):
        raise Exception(u"a cloud link has no external file reference")

    def get_Parameter(self, which):
        return Value(self.text) if which == "ALL_MODEL_TYPE_NAME" else None


class Value(object):
    def __init__(self, v):
        self.v = v

    def AsString(self):
        return self.v

    def AsInteger(self):
        return self.v


class ViewSheet(Element):
    def __init__(self, number, name, collection=None, revisions=(), in_list=True, placeholder=False, views=1):
        Element.__init__(self, name)
        self.SheetNumber, self.IsPlaceholder, self.in_list, self.views = number, placeholder, in_list, views
        self.SheetCollectionId = collection.Id if collection else Id.InvalidElementId
        self.revisions = list(revisions)

    def GetAllRevisionIds(self):
        return [r.Id for r in self.revisions]

    def GetCurrentRevision(self):
        return self.revisions[-1].Id if self.revisions else Id.InvalidElementId

    def GetRevisionNumberOnSheet(self, rid):
        return u"%d" % ([r.Id for r in self.revisions].index(rid) + 1)

    def GetAllPlacedViews(self):
        if self.IsPlaceholder:
            raise Exception(u"a placeholder sheet has no views")
        return [Id(1)] * self.views

    def get_Parameter(self, which):
        return Value(1 if self.in_list else 0) if which == "SHEET_SCHEDULED" else None


class Doc(object):
    IsFamilyDocument, IsWorkshared, PathName = False, True, u""
    Application = types.ModuleType("application")
    Application.VersionNumber = u"2025"

    def __init__(self, title, elements=(), guid=None):
        self.Title, self.elements, self.guid = title, list(elements), guid
        self.IsModelInCloud = guid is not None

    def GetCloudModelPath(self):
        path = types.ModuleType("path")
        path.GetModelGUID = lambda: self.guid
        return path

    def GetWorksharingCentralModelPath(self):
        return u"M:/models/%s.rvt" % self.Title

    def GetElement(self, uid):
        return next(e for e in self.elements if getattr(e, "UniqueId", None) == uid)


class Collector(object):
    def __init__(self, doc):
        self.found = doc.elements

    def OfClass(self, kind):
        return [e for e in self.found if isinstance(e, kind)]

    def OfCategory(self, category):
        self.found = [e for e in self.found if isinstance(e, TitleBlock)]
        return self

    def WhereElementIsNotElementType(self):
        return self.found


def module(name, **kw):
    m = types.ModuleType(name)
    m.__dict__.update(kw)
    return m


def refuse(*args, **kw):
    raise Exception(u"Sheet Clash is read only: it may not do this")


DB = module("DB", FilteredElementCollector=Collector, ElementId=Id, ViewSheet=ViewSheet, SheetCollection=SheetCollection,
            Revision=Revision, ViewSheetSet=ViewSheetSet, ScheduleSheetInstance=ScheduleSheetInstance, ViewSchedule=ViewSchedule,
            RevitLinkType=RevitLinkType, RevitLinkInstance=RevitLinkInstance, Transaction=refuse, SubTransaction=refuse,
            LinkedFileStatus=module("LinkedFileStatus", Loaded=u"Loaded"),
            ModelPathUtils=module("ModelPathUtils", ConvertModelPathToUserVisiblePath=lambda p: p),
            BuiltInCategory=module("BuiltInCategory", OST_TitleBlocks=1), Element=Element,
            BuiltInParameter=module("BuiltInParameter", **dict((n, n) for n in (
                "SHEET_SCHEDULED", "ALL_MODEL_TYPE_NAME", "SYMBOL_NAME_PARAM", "ELEM_TYPE_PARAM", "SHEET_NUMBER", "SHEET_NAME",
                "SHEET_CURRENT_REVISION", "SHEET_CURRENT_REVISION_DATE", "SHEET_COLLECTION", "RVT_LINK_FILE_NAME_WITHOUT_EXT"))))


def make_doc(title, guid, letter, count, revisions=(u"Bid",), collections=(), extra=()):
    revs = [Revision(SequenceNumber=i + 1, RevisionDate=u"2026-03-0%d" % (i + 1), Description=d) for i, d in enumerate(revisions)]
    cols = [SheetCollection(c) for c in collections]
    sheets = [ViewSheet(u"%s%d.%d.%02d" % (letter, 1 + i // 400, 1 + i // 40, i % 40 + 1), u"%s %d – Área 3½ & <core>" % (title.split(u"_")[1], i + 1),
                        cols[i % len(cols)] if cols else None, revs) for i in range(count)] + list(extra)
    placed = [TitleBlock(OwnerViewId=s.Id) for s in sheets if not s.IsPlaceholder]
    legend = [ScheduleSheetInstance(OwnerViewId=s.Id, IsTitleblockRevisionSchedule=i % 2 == 0) for i, s in enumerate(sheets[:6])]
    sets = [ViewSheetSet(u"Bid", Views=sheets[:count // 2])]
    return Doc(title, revs + cols + sheets + placed + legend + sets, guid)


class Project(object):
    """A cloud host with the user's name in its title, a link placed twice, one that isn't loaded, and one with a name
    that starts like another's."""
    def __init__(self, count=12):
        twin = [ViewSheet(u"M1.1.03", u"Twin of the first model's third sheet"), ViewSheet(u"Z.WP", u"Working sheet")]
        hidden = [ViewSheet(u"A9.1.01", u"Left out of lists", in_list=False), ViewSheet(u"A9.1.02", u"To come", placeholder=True)]
        self.ar = make_doc(u"PROJ_AR_someone", u"guid-ar", u"A", count, collections=[u"PACKAGE 1", u"PACKAGE 2"], extra=hidden)
        self.me = make_doc(u"PROJ_ME", u"guid-me", u"M", count)
        self.me2 = make_doc(u"PROJ_ME_LEVEL2", u"guid-me2", u"M9.", count, extra=twin)
        self.el = make_doc(u"PROJ_EL", u"guid-el", u"E", count)
        self.links = [RevitLinkType(d.Title + u".rvt", d) for d in (self.me, self.me2, self.el)]
        self.links.append(RevitLinkType(u"PROJ_ST.rvt", None, loaded=False))
        placed = [RevitLinkInstance(link=t) for t in self.links + self.links[:1]]
        self.ar.elements += self.links + placed


class Output(object):
    def __init__(self):
        self.html, self.styles = [], []

    def set_title(self, t):
        self.title = t

    def add_style(self, css):
        self.styles.append(css)

    def print_html(self, h):
        self.html.append(h)

    def linkify(self, ids, title=None):
        assert isinstance(ids, Id)
        return u'<a href="#">%s</a>' % title


def run(project, folder, quick=True, answers=None, doc=None):
    """One press of Quick Check or Check and Label Run. answers: {dialog: what the person does}. -> what was shown."""
    answers, out = answers or {}, Output()
    said = {"out": out, "asked": [], "opened": []}

    def dialog(name, default):
        def show(*args, **kw):
            said["asked"].append((name, args, kw))
            given = answers.get(name, default)
            return given(*args, **kw) if callable(given) else given
        return show

    dialogs = module("poche_dialogs", ask_text=dialog("ask_text", u""), pick=dialog("pick", None), choose=dialog("choose", u"done"),
                     notice=dialog("notice", None), confirm=dialog("confirm", True))
    doc = doc or project.ar
    pyrevit = module("pyrevit", DB=DB, revit=module("revit", doc=doc, uidoc=module("uidoc")),
                     script=module("script", get_output=lambda: out))
    sys.modules.update({"pyrevit": pyrevit, "poche_dialogs": dialogs})
    for name in ("poche_sheetcheck_run", "poche_sheetcheck_revit", "poche_allsheets"):
        sys.modules.pop(name, None)
    os.environ["POCHE_EXCHANGE"], os.environ["USERNAME"] = str(folder), "someone"
    os.startfile = said["opened"].append
    import poche_sheetcheck_run
    poche_sheetcheck_run.main(quick=quick, script_file=__file__)
    return said
