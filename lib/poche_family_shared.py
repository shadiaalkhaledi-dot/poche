# -*- coding: utf-8 -*-
"""The office's own shared parameters, made from their name, kind and id in the recipe.

A schedule knows a shared parameter by its id (GUID), not by its name. Revit only makes one from a shared parameter
file, and it works with one file at a time. So a new, empty file is used for a moment, and the file the person had set
is put back straight after. The office's own file is never opened or changed. No id is kept in this code.

A definition dies with the file object it came from, and .NET clears that one away at any moment once nothing holds it. In Revit on
2026-12-29 the first three of a family's shared parameters were added and the fourth, 29 parameters later, was "not valid". So the file
is held for as long as it is in use, and it is made for one parameter at a time, just before that one is added.

Calls checked against Autodesk's Revit reference:
  Application: SharedParametersFilename OpenSharedParameterFile   DefinitionFile.Groups  DefinitionGroups.Create
  DefinitionGroup.Definitions  Definitions.Create  ExternalDefinitionCreationOptions: GUID ("If not explicitly set, a
  random GUID is used") Description   FamilyManager: AddParameter(ExternalDefinition, group, instance)
  get_Parameter(Guid)   FamilyParameter: IsShared Definition
"""
import io
import os

from pyrevit import DB


class SharedError(Exception):
    """Revit wouldn't do what the shared parameters need."""


class SharedFile(object):
    """open() gives the definitions, close() puts the person's own file back. Always call close()."""

    def __init__(self, app, say=None):
        self.app, self.say = app, say
        self.folder, self.before, self.held = None, None, None

    def open(self, wanted):
        """{name: (definition, id)} for a list of (name, id as text, kind as Revit's own object, tooltip)."""
        import tempfile
        if self.before is None:                      # only the first time: that is the person's own
            try:
                self.before = u"%s" % (self.app.SharedParametersFilename or u"")
            except Exception:                        # the reference says it may do this when none was ever set
                self.before = u""
        self.folder = tempfile.mkdtemp()
        path = os.path.join(self.folder, "poche shared parameters.txt")
        io.open(path, "w").close()
        if self.say:                                 # if Revit dies here, this line says what to put back
            self.say(u"Revit's shared parameter file was: %s" % (self.before or u"none"))
        self.app.SharedParametersFilename = path
        book = self.app.OpenSharedParameterFile()
        if book is None:
            raise SharedError(u"Revit could not open the empty shared parameter file it needs for a moment.")
        group, out = book.Groups.Create("Poche"), {}
        self.held = [book, group]                    # not used again, but the definitions need them alive
        for name, guid, kind, tooltip in wanted:
            options = DB.ExternalDefinitionCreationOptions(name, kind)
            mine = type(options.GUID)(guid)          # Revit's own kind of id, without importing anything from .NET
            options.GUID = mine
            options.Description = tooltip
            out[name] = (group.Definitions.Create(options), mine)
        return out

    def close(self):
        """what went wrong with putting the file back, in plain words, or None."""
        if self.folder is None:
            return None
        try:
            self.app.SharedParametersFilename = self.before
            now = u"%s" % (self.app.SharedParametersFilename or u"")
        except Exception as ex:
            now = u"an error: %s" % ex
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder = self.held = None
        return None if now == self.before else u"Revit's shared parameter file could not be put back. It is %s" % now


def differences(fm, name, guid, mine, kind):
    """how the parameter in the family differs from what the recipe says of the office's: a list of plain words, empty when it is the same."""
    got = fm.get_Parameter(mine)
    if got is None:
        return [u"the family has no parameter with its id"]
    out = []
    if not got.IsShared:
        out.append(u"Revit doesn't call it shared")
    if (u"%s" % got.GUID).lower() != guid.lower():
        out.append(u"its id is %s" % got.GUID)
    if got.Definition.Name != name:
        out.append(u"it is called '%s'" % got.Definition.Name)
    have = got.Definition.GetDataType().TypeId
    if have != kind.TypeId:
        out.append(u"its kind is %s" % have)
    return out
