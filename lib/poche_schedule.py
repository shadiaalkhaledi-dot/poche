# -*- coding: utf-8 -*-
"""The naming system as a Revit KEY SCHEDULE: 'POCHÉ - NAMING SYSTEM'.

The team edits it in Revit like any schedule; Poché tools read it live.
One row per code / kind:
  Key Name        the label (CPBS, PCN, IFT...)
  Poché Type      code | code (keep keyword) | kind | kind (numbered) | default kind
  Poché Name      the workstream's full name (codes)
  Poché Matches   Stage values for codes (ZONE - * allowed); words for kinds   (; separated)
  Poché Keywords  words in a revision description that mean this code          (; separated)

Needs 4 text project parameters on the schedule's category (created once,
from a temporary shared-parameter file; the user's own file is restored).
A key schedule also gives that category's elements a key parameter; Poché
uses a category the project barely uses (see CATEGORY_PREFERENCE).

API (Revit API 25.5): ViewSchedule.CreateKeySchedule / GetValidCategoriesForKeySchedule /
IsKeySchedule, ScheduleDefinition.GetSchedulableFields / AddField, SchedulableField.GetName,
TableSectionData.CanInsertRow / InsertRow / LastRowNumber, Document.Regenerate, BuiltInParameter.REF_TABLE_ELEM_NAME,
Application.SharedParametersFilename / OpenSharedParameterFile, DefinitionGroups.Create,
ExternalDefinitionCreationOptions(name, SpecTypeId.String.Text), Create.NewInstanceBinding,
BindingMap.Insert(Definition, Binding, GroupTypeId.Data).
"""
from poche_names import name_of
import io
import os
import tempfile

from System import Guid
from pyrevit import DB

SCHEDULE_NAME = u"POCHÉ - NAMING SYSTEM"
PARAMS = [  # fixed GUIDs, so every project gets the very same parameters
    (u"Poché Type", u"8f2b6c1e-4d7a-4b0e-9e51-3c2a1f6d7b01"),
    (u"Poché Name", u"8f2b6c1e-4d7a-4b0e-9e51-3c2a1f6d7b02"),
    (u"Poché Matches", u"8f2b6c1e-4d7a-4b0e-9e51-3c2a1f6d7b03"),
    (u"Poché Keywords", u"8f2b6c1e-4d7a-4b0e-9e51-3c2a1f6d7b04"),
]
CATEGORY_PREFERENCE = ["OST_Parking", "OST_Planting", "OST_SpecialityEquipment", "OST_GenericModel"]


def find_schedule(doc):
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule):
        try:
            if v.IsKeySchedule and name_of(v) == SCHEDULE_NAME:
                return v
        except Exception:
            pass
    return None


def _pick_category(doc):
    valid = [eid.ToString() for eid in DB.ViewSchedule.GetValidCategoriesForKeySchedule()]
    for name in CATEGORY_PREFERENCE:
        try:
            bic = getattr(DB.BuiltInCategory, name)
            cat = DB.Category.GetCategory(doc, bic)
        except Exception:
            cat = None
        if cat is not None and cat.Id.ToString() in valid:
            return cat
    raise Exception(u"No suitable category for a key schedule in this project.")


def _bound_names(doc):
    names = set()
    it = doc.ParameterBindings.ForwardIterator()
    while it.MoveNext():
        names.add(name_of(it.Key))
    return names


def _ensure_params(doc, cat):
    """Create and bind the 4 text parameters (inside the caller's transaction)."""
    missing = [(n, g) for n, g in PARAMS if n not in _bound_names(doc)]
    if not missing:
        return
    app = doc.Application
    original = app.SharedParametersFilename
    tmp = os.path.join(tempfile.gettempdir(), u"poche_shared_parameters.txt")
    with io.open(tmp, "w", encoding="utf-8") as f:
        f.write(u"")
    try:
        app.SharedParametersFilename = tmp
        dfile = app.OpenSharedParameterFile()
        grp = None
        for g in dfile.Groups:
            if name_of(g) == u"Poche":
                grp = g
        if grp is None:
            grp = dfile.Groups.Create(u"Poche")
        cats = DB.CategorySet()
        cats.Insert(cat)
        for name, guid in missing:
            opts = DB.ExternalDefinitionCreationOptions(name, DB.SpecTypeId.String.Text)
            opts.GUID = Guid(guid)
            defn = grp.Definitions.Create(opts)
            binding = app.Create.NewInstanceBinding(cats)
            if not doc.ParameterBindings.Insert(defn, binding, DB.GroupTypeId.Data):
                doc.ParameterBindings.ReInsert(defn, binding, DB.GroupTypeId.Data)
    finally:
        try:
            app.SharedParametersFilename = original or u""
        except Exception:
            pass


def _key_elements(doc, vs):
    return list(DB.FilteredElementCollector(doc, vs.Id).ToElements())


def _set_text(el, name, value):
    p = el.LookupParameter(name)
    if p is not None and not p.IsReadOnly:
        p.Set(value or u"")


def write_rows(doc, vs, rows):
    """Replace the schedule's rows (inside the caller's transaction).
    rows: [type, label, name, matches, keywords, numbered] (poche_naming format)."""
    old = _key_elements(doc, vs)
    if old:                       # clear first, so key names never clash with the new rows
        from System.Collections.Generic import List
        ids = List[DB.ElementId]()
        for e in old:
            ids.Add(e.Id)
        doc.Delete(ids)
        doc.Regenerate()
    body = vs.GetTableData().GetSectionData(DB.SectionType.Body)
    for r in rows:
        r = list(r) + [u""] * 6
        typ = r[0].strip().lower()
        flag = r[5].strip().lower() in (u"yes", u"y", u"true", u"1")
        if typ == u"kind" and flag:
            typ = u"kind (numbered)"
        elif typ == u"code" and flag:
            typ = u"code (keep keyword)"
        before = set(e.Id.ToString() for e in _key_elements(doc, vs))
        # column headings live in the body section, so try after them first
        spot = None
        for idx in (body.LastRowNumber + 1, body.LastRowNumber, body.FirstRowNumber + 1, body.FirstRowNumber):
            try:
                if body.CanInsertRow(idx):
                    spot = idx
                    break
            except Exception:
                pass
        if spot is None:
            raise Exception(u"Revit does not allow adding rows to the key schedule here")
        body.InsertRow(spot)
        doc.Regenerate()
        new = [e for e in _key_elements(doc, vs) if e.Id.ToString() not in before]
        if not new:
            raise Exception(u"Revit did not add a row to the key schedule")
        el = new[0]
        el.get_Parameter(DB.BuiltInParameter.REF_TABLE_ELEM_NAME).Set(r[1].strip())
        _set_text(el, PARAMS[0][0], typ)
        _set_text(el, PARAMS[1][0], r[2])
        _set_text(el, PARAMS[2][0], r[3])
        _set_text(el, PARAMS[3][0], r[4])


def create_or_update(doc, rows):
    """Make sure the schedule exists with its fields, then write rows. One transaction."""
    t = DB.Transaction(doc, u"Poché: naming system schedule")
    t.Start()
    try:
        vs = find_schedule(doc)
        if vs is None:
            cat = _pick_category(doc)
            _ensure_params(doc, cat)
            vs = DB.ViewSchedule.CreateKeySchedule(doc, cat.Id)
            vs.Name = SCHEDULE_NAME
            have = [vs.Definition.GetField(i).GetName() for i in range(vs.Definition.GetFieldCount())]
            doc.Regenerate()
            for sf in vs.Definition.GetSchedulableFields():
                n = sf.GetName(doc)
                if n in [p[0] for p in PARAMS] and n not in have:
                    vs.Definition.AddField(sf)
        write_rows(doc, vs, rows)
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit did not commit the schedule")
        return vs
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise


def read_rows(doc):
    """[type, label, name, matches, keywords, numbered] rows, or None without a schedule."""
    vs = find_schedule(doc)
    if vs is None:
        return None
    rows = []
    for el in _key_elements(doc, vs):
        def txt(n):
            p = el.LookupParameter(n)
            return (p.AsString() or u"") if p is not None else u""
        label = el.get_Parameter(DB.BuiltInParameter.REF_TABLE_ELEM_NAME).AsString() or u""
        typ = txt(PARAMS[0][0]).strip().lower()
        if typ.startswith(u"kind"):
            flag = u"yes" if u"numbered" in typ else u"no"
            typ = u"kind"
        elif typ.startswith(u"code"):
            flag = u"yes" if u"keep" in typ else u""
            typ = u"code"
        else:
            flag = u""
        rows.append([typ, label, txt(PARAMS[1][0]), txt(PARAMS[2][0]), txt(PARAMS[3][0]), flag])
    return rows


def current_system(doc):
    """(system, source). The key schedule, when the project has one, is the source of truth
    (edited live in Revit); otherwise the system saved in the model; otherwise (None, None)."""
    import poche_store as store
    import poche_naming as N
    stored = store.load_system(doc)
    try:
        rows = read_rows(doc)
    except Exception:
        rows = None
    if rows:
        return N.system_from_rows(rows, stored or N.empty_system()), u"schedule"
    return (stored, u"model") if stored else (None, None)
