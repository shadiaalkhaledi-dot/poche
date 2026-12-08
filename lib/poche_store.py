# -*- coding: utf-8 -*-
"""Poché project memory: keeps the naming system INSIDE the Revit model
(Extensible Storage on one DataStorage element), so it travels with the
model, syncs to central and differs per project.

API (Revit API 25.5, db-extensiblestorage.md, db-e.md, db-d.md):
  Schema.Lookup, SchemaBuilder(...).AddSimpleField/SetRead/WriteAccessLevel/Finish
  DataStorage.Create, Element.GetEntity / SetEntity, Entity.Get<T> / Set<T>
  ExtensibleStorageFilter(schemaGuid)
"""
from System import Guid, String
from pyrevit import DB
from Autodesk.Revit.DB.ExtensibleStorage import (Schema, SchemaBuilder, Entity, DataStorage,
                                                  AccessLevel, ExtensibleStorageFilter)
import poche_naming as N

SCHEMA_GUID = Guid("6f1d8c2a-0b5e-4f7e-9a1c-70c4e5a2d901")
FIELD = "SystemJson"


def _schema(create=False):
    s = Schema.Lookup(SCHEMA_GUID)
    if s is not None or not create:
        return s
    sb = SchemaBuilder(SCHEMA_GUID)
    sb.SetSchemaName("PocheNamingSystem")
    sb.SetVendorId("POCHE")
    sb.SetDocumentation("Poché: this project's naming system (JSON).")
    sb.SetReadAccessLevel(AccessLevel.Public)
    sb.SetWriteAccessLevel(AccessLevel.Public)
    sb.AddSimpleField(FIELD, String)
    return sb.Finish()


def _storage(doc):
    els = DB.FilteredElementCollector(doc).OfClass(DataStorage) \
        .WherePasses(ExtensibleStorageFilter(SCHEMA_GUID)).ToElements()
    return els[0] if els else None


def load_system(doc):
    """The project's system as a dict, or None when the project has none yet."""
    schema = _schema()
    if schema is None:
        return None
    ds = _storage(doc)
    if ds is None:
        return None
    ent = ds.GetEntity(schema)
    if ent is None or not ent.IsValid():
        return None
    text = ent.Get[String](FIELD)
    return N.loads(text) if text else None


def save_system(doc, system):
    """Write (or replace) the system. Opens its own transaction."""
    schema = _schema(create=True)
    t = DB.Transaction(doc, u"Poché: save naming system")
    t.Start()
    try:
        ds = _storage(doc) or DataStorage.Create(doc)
        ent = Entity(schema)
        ent.Set[String](FIELD, N.dumps(system))
        ds.SetEntity(ent)
        t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise


def clear_system(doc):
    ds = _storage(doc)
    if ds is None:
        return
    t = DB.Transaction(doc, u"Poché: remove naming system")
    t.Start()
    doc.Delete(ds.Id)
    t.Commit()
