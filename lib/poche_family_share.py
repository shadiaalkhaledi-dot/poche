# -*- coding: utf-8 -*-
"""Tick Shared in saved part files, so that a project can keynote, tag and count each part inside a bigger family.

    share(app, paths)        opens each file without showing it, ticks Shared, saves and closes it. [{"path", "said", "ok"}]
    steps(rows, holders)     what to do now, in plain words

A family that a person has open is never touched: not ticked, not saved, not closed. It goes by the file and by the name, because a family
opened with Edit Family has no file. And if Revit hands back a document that was open before, it is left alone too.

A person loads the parts over the old ones in the families that hold them. No family is ever loaded from here.

Autodesk: a shared part can't be replaced by one that isn't shared, so there is no way back but a new name:
https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Cannot-load-non-shared-version-of-family.html
Not known yet: whether the locks and links in the bigger family stay when a shared part is loaded over one that isn't.

Calls checked against Poche's Revit 2025 reference: Application: OpenDocumentFile Documents, Document: OwnerFamily Save Close PathName Title Equals,
BuiltInParameter.FAMILY_SHARED. Nobody has seen them run in Revit yet.
"""
import os

from Autodesk.Revit import DB

DONE, BEFORE, OPEN = u"is shared now", u"was shared already", u"is open in Revit. Save and close it, then click again"


class IsOpen(Exception):
    pass


def share(app, paths):
    out = []
    for path in paths:
        try:
            said, ok = tick(app, path), True
        except IsOpen:
            said, ok = OPEN, False
        except Exception as ex:                      # one file that fails must not cost the others
            said, ok = u"was left as it is: %s" % ex, False
        out.append({"path": path, "said": said, "ok": ok})
    return out


def spelled(path):
    """one spelling for a file, however it is written."""
    return os.path.normcase(os.path.normpath(path)).lower()


def family_name(text):
    """the name of a family from a file or a window's title, which may or may not end in .rfa."""
    name = text.replace(u"\\", u"/").split(u"/")[-1].lower()
    return name[:-4] if name.endswith(u".rfa") else name


def tick(app, path):
    before = list(app.Documents)
    for d in before:
        if family_name(path) in (family_name(d.Title), family_name(d.PathName or u"")) or d.PathName and spelled(d.PathName) == spelled(path):
            raise IsOpen()
    doc = app.OpenDocumentFile(path)
    if [d for d in before if d.Equals(doc)]:         # a person's own: leave it open, as it is
        raise IsOpen()
    try:
        box = lambda: doc.OwnerFamily.get_Parameter(DB.BuiltInParameter.FAMILY_SHARED)
        if box() is None:
            raise ValueError(u"Revit doesn't show a Shared tick for it.")
        if box().AsInteger() == 1:
            return BEFORE
        change = DB.Transaction(doc, "Poche: shared")
        change.Start()
        try:
            box().Set(1)
            change.Commit()
        finally:
            if change.HasStarted() and not change.HasEnded():
                change.RollBack()
        if box().AsInteger() != 1:
            raise ValueError(u"Revit raised no error, but Shared isn't ticked.")
        doc.Save()
        return DONE
    finally:
        doc.Close(False)


def steps(rows, holders):
    """holders = the families that hold these parts, by name."""
    good = [r for r in rows if r["ok"]]
    folders = sorted(set(os.path.dirname(r["path"]) for r in good))
    each = [u"%s: %s" % (d, u", ".join(sorted(os.path.basename(r["path"])[:-4] for r in good if os.path.dirname(r["path"]) == d))) for d in folders]
    out = [u"%s %s." % (os.path.basename(r["path"]), r["said"]) for r in rows if not r["ok"]]
    if not good:
        return out
    for h in holders:
        out += [u"Open %s, the one you saved." % h,
                u"Use Insert > Load Family. Load these from their folder, all at once:\n%s" % u"\n".join(each),
                u"If Revit asks, pick Overwrite the existing version, for all of them.",
                u"In Family Types change one size, click Apply and see that the parts follow. Put it back. Then save."]
    return out + [u"Do the same in every other family you saved that holds one of these parts, such as another detail with the same steel. "
                  u"Then each of them brings the same part into a project."]
