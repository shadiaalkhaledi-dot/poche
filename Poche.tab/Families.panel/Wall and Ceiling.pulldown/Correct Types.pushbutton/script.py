# -*- coding: utf-8 -*-
"""Families > Wall and Ceiling > Correct Types.  Corrects words on types from a list file (lib/poche_types_correct.py): one
transaction, after a yes. Never script.exit() after the change is kept, because Revit would undo it."""
__title__ = "Correct\nTypes"
__doc__ = (u"Corrects wall and ceiling types, such as a rating, a name or how thick a layer is, from a list made for this "
           u"project.\n\n"
           u"Use when: a check found types that say the wrong thing, and you have the list with the fixes.\n"
           u"Changes in the model: only the fields in the list, and only where the type still says what the list expected. "
           u"One undo step, after a preview.")

import io
import json
import os
import time

from pyrevit import revit
import poche_dialogs as D
import poche_types as T
import poche_types_correct as C
import poche_types_revit as R
import poche_ui as ui

doc = revit.doc
KW = {"eyebrow": u"Wall and Ceiling", "section": "families"}


def say(title, message, rows=()):
    D.notice(title, message, detail=u"\n".join(rows) or None, ok=u"Close", width=760 if rows else 520, **KW)


def some(n):
    return u"%d fix%s" % (n, u"" if n == 1 else u"es")


def main():
    if doc is None or doc.IsFamilyDocument:
        return say(u"Open a project first", u"Wall and ceiling types live in a project, not in a family.")
    if doc.IsReadOnly:
        return say(u"This model is read only", u"Open a model you can change, then click Correct Types again.")
    folder, model = os.path.join(ui.exchange_dir(__file__), "types"), R.model_name(doc)
    data, others = C.newest([folder, os.path.join(os.path.expanduser("~"), "Downloads")], model)
    if data is None:
        return say(u"No list for this project", u"This project is %s. Save the list with its fixes in Downloads, then click Correct "
                   u"Types again." % model, [u"There is a list for %s. It is not used here." % x for x in others])
    wrong = C.faults(data)
    if wrong:
        return say(u"The list has mistakes", u"Nothing was changed. Send this back to whoever made the list.", wrong[:20])

    todo, right, left = C.plan(doc, data["fixes"])
    rest = [u"Right already: %s, %s" % (f["type"], f["parameter"]) for f in right]
    rest += [u"Left alone: %s, %s: %s." % (f["type"], f["parameter"], why) for f, why in left]
    if not todo:
        return say(u"Nothing to change", u"No fix in the list is needed here." if not left else u"The fixes that are left can't be made here.", rest)
    lines = []
    for f in todo:
        lines += [u"%s \u00b7 %s" % (f["type"], f["parameter"]), u"Now:", f["before"] or u"nothing", u"Will be:", C.words(f["now"]) or u"nothing", u""]
    if not D.confirm(u"Make %s in %s?" % (some(len(todo)), model), u"%s One undo takes it all back." % (
                         u"Every one that is placed gets the new thickness too." if [f for f in todo if C.LAYER.match(f["parameter"])]
                         else u"Only these words change. No layer, size or material does."), yes=u"Correct them", detail=u"\n".join(lines + rest), width=760, **KW):
        return None

    broke = C.correct(doc, todo)
    if broke:
        return say(u"Nothing was changed", u"Everything was undone. Send this to Claude.", [broke])
    path = os.path.join(folder, T.file_name(u"corrected in " + model, time.strftime("%Y-%m-%d %H%M%S")))
    try:
        if not os.path.isdir(folder):
            os.makedirs(folder)
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps({"format": u"poche-types-corrected", "model": model, "list": data.get("name"),
                                      "version": data.get("version"), "fixed": [
                                          dict((k, x[k]) for k in ("type", "parameter", "before", "now")) for x in todo],
                                      "right_already": [[x["type"], x["parameter"]] for x in right],
                                      "left_alone": [[x["type"], x["parameter"], why] for x, why in left]},
                                     indent=1, sort_keys=True, ensure_ascii=False))
    except (IOError, OSError) as ex:
        path = u"The report could not be saved: %s" % ex
    return say(u"%s made" % some(len(todo)), u"Read back from the types, and they say what the list says. Save the project to keep it.",
               [u"%s \u00b7 %s" % (f["type"], f["parameter"]) for f in todo] + rest + [u"", path])


main()
