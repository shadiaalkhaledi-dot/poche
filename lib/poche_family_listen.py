# -*- coding: utf-8 -*-
"""Writes down what Revit says when it keeps a family build, instead of letting it ask in its own window.

Revit reports a broken lock or dimension as a message at the end of a change, not as an error from the call that
made it. Its window then offers "Remove Constraints", which would leave a family without its locks. Here a warning
is written down and dismissed, and an error is written down and undoes the build, so the report has Revit's words.

Only for the button (IronPython). A class like this needs more in Dynamo's CPython3, so there Revit's window shows.

Calls checked against Poché's Revit 2025 reference: IFailuresPreprocessor, FailuresAccessor: GetFailureMessages
DeleteWarning, FailureMessageAccessor: GetSeverity GetDescriptionText GetFailingElementIds, Transaction:
Get/SetFailureHandlingOptions, FailureHandlingOptions: SetFailuresPreprocessor SetClearAfterRollback
"""
from pyrevit import DB


class Listener(DB.IFailuresPreprocessor):
    def __init__(self, said, names):
        self.said, self.names = said, names

    def PreprocessFailures(self, accessor):
        try:
            return self.write_down(accessor)
        except Exception as ex:                      # an error in here must never reach Revit: its own window takes over
            self.said.append({"error": True, "text": u"Revit's message could not be read: %s" % ex})
            return DB.FailureProcessingResult.Continue

    def write_down(self, accessor):
        stop, names = False, self.names()
        for f in list(accessor.GetFailureMessages()):
            warning = f.GetSeverity() == DB.FailureSeverity.Warning
            about = u", ".join(names.get(i.ToString(), u"element " + i.ToString()) for i in f.GetFailingElementIds())
            self.said.append({"error": not warning, "text": u"%s%s" % (f.GetDescriptionText(), about and u" (%s)" % about)})
            if warning:
                accessor.DeleteWarning(f)
            else:
                stop = True
        return DB.FailureProcessingResult.ProceedWithRollBack if stop else DB.FailureProcessingResult.Continue


def listen(change, said, names):
    """from now on, what Revit says about this transaction goes into the list said: {"error", "text"}. names() gives
    {element id: what the recipe calls it}, asked when Revit speaks, because an undone element has no name any more."""
    options = change.GetFailureHandlingOptions()
    options.SetFailuresPreprocessor(Listener(said, names))
    options.SetClearAfterRollback(True)
    change.SetFailureHandlingOptions(options)
