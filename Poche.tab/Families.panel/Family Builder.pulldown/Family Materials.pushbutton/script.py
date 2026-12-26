# -*- coding: utf-8 -*-
"""Families > Family Materials.

Gives a loaded family its materials in the project. A material that is already in the project is used; one is
created only when there isn't one. Only empty material parameters are filled: a material someone chose stays.
Families carry material parameters only, so this never runs inside a family.

Which material each parameter wants is in a materials list (see lib/poche_materials.py), a data file read from
exchange\\families or Downloads.

API used, checked against the Revit API 2025 reference:
  Material.Create, Color, Transparency, MaterialClass, MaterialCategory, AppearanceAssetId,
  CutForegroundPatternId, CutForegroundPatternColor, UseRenderAppearanceForShading ........ db-m.md
  AppearanceAssetElement.GetAppearanceAssetElementByName, Duplicate ........................ db-a.md
  FillPatternElement.GetFillPatternElementByName, GetFillPattern, FillPattern.IsSolidFill .. db-f.md
  FamilyInstanceFilter, Family.GetFamilySymbolIds, IsInPlace ............................... db-f.md
  Parameter.AsElementId, Set, IsReadOnly, Definition.GetDataType, ForgeTypeId.NameEquals ... db-n-p.md, db-d.md, db-f.md
  WorksharingUtils.GetCheckoutStatus ........................................................ db-w-z.md
"""
__title__ = "Family\nMaterials"
__doc__ = (u"Gives a loaded family its materials. Uses the materials your project already has, and creates one only when "
           u"there isn't one.\n\nUse when: a family is loaded in the project and its parts have no material yet.\n"
           u"Changes in the model: new materials, and the family's empty material parameters. A material someone "
           u"already chose stays. One undo step, after a preview.")

import io
import os
import time

from pyrevit import DB, revit, script
from poche_names import name_of
import poche_dialogs as D
import poche_materials as M
import poche_ui as ui

SEC = "families"
NEAR_SHOWN = 4                                       # how many close materials the question lists
CREATE, PICK, LEAVE = u"create", u"pick", u"leave"

doc = revit.doc
home = os.path.join(ui.exchange_dir(__file__), "families")
downloads = os.path.join(os.path.expanduser("~"), "Downloads")
NOTHING = DB.ElementId.InvalidElementId


def stop(title, message, detail=None):
    D.notice(title, message, detail=detail, eyebrow=u"Families", section=SEC, ok=u"Close")
    script.exit()


def every(cls):
    return DB.FilteredElementCollector(doc).OfClass(cls)


# ---- 1. the project and the materials list ----------------------------------------
if doc is None or doc.IsFamilyDocument:
    stop(u"Open the project first", u"Materials belong in the project, never in a family. Load the family into the "
         u"project, then click Family Materials there.")
if doc.IsReadOnly:
    stop(u"This model is read only", u"Open a model you can change, then click Family Materials again.")
list_path, wants = M.newest([home, downloads])
if wants is None:
    stop(u"The materials list is missing", u"Save the list you were given in your Downloads folder. Then click Family "
         u"Materials again.", u"Looked in\n%s\n%s" % (home, downloads))
if M.faults(wants):
    stop(u"The materials list has a mistake", u"Nothing was changed. Send this back to be fixed.",
         u"\n".join([list_path] + M.faults(wants)))

# ---- 2. which family -----------------------------------------------------------------
picked = {}
for eid in revit.uidoc.Selection.GetElementIds():
    e = doc.GetElement(eid)
    if isinstance(e, DB.FamilyInstance):
        picked[e.Symbol.Family.Id.ToString()] = e.Symbol.Family
if len(picked) == 1:
    family = list(picked.values())[0]
else:
    families = sorted([f for f in every(DB.Family) if not f.IsInPlace and f.FamilyCategory is not None
                       and f.FamilyCategory.CategoryType == DB.CategoryType.Model], key=lambda f: name_of(f).lower())
    if not families:
        stop(u"No families here", u"Load the family into this project first.")
    key = D.pick([(i, None, name_of(f), name_of(f.FamilyCategory)) for i, f in enumerate(families)],
                 u"Which family needs materials?", button=u"Next", noun=u"families", eyebrow=u"Families", section=SEC,
                 message=u"Next time you can select one in the model first, and this question is skipped.")
    if key is None:
        script.exit()
    family = families[key]
if family.IsInPlace:
    stop(u"This is an in-place family", u"Pick a family that was loaded into the project.")
family_name = name_of(family)

# ---- 3. its material parameters, on the types and on the placed ones -------------------
materials = {}
for m in every(DB.Material):
    materials.setdefault(name_of(m), m.Id)


def own_material(p):
    d = p.Definition
    return (d is not None and d.GetDataType().NameEquals(DB.SpecTypeId.Reference.Material)
            and d.BuiltInParameter == DB.BuiltInParameter.INVALID)


def held_by_other(e):
    if not doc.IsWorkshared:
        return False
    status = DB.WorksharingUtils.GetCheckoutStatus(doc, e.Id)
    if isinstance(status, tuple):                    # IronPython may take the version that also gives the owner
        status = status[0]
    return status == DB.CheckoutStatus.OwnedByOtherUser


empty, kept, blocked = {}, {}, {}
order = []


def look_at(e, where):
    away = None
    for p in e.Parameters:
        if not own_material(p):
            continue
        name = p.Definition.Name
        if name not in order:
            order.append(name)
        now = p.AsElementId()
        chosen = doc.GetElement(now) if now is not None and now != NOTHING else None
        if chosen is not None:
            kept.setdefault((name, name_of(chosen)), []).append(where)
            continue
        if p.IsReadOnly:
            blocked.setdefault((name, u"another parameter sets it"), []).append(where)
            continue
        if away is None:
            away = (u"a colleague is working on it" if held_by_other(e) else
                    u"it is in a group" if e.GroupId != NOTHING else u"")
        if away:
            blocked.setdefault((name, away), []).append(where)
        else:
            empty.setdefault(name, []).append((e.Id, p.Id))


types = [doc.GetElement(i) for i in family.GetFamilySymbolIds()]
for t in types:
    look_at(t, name_of(t))
for t in types:
    for one in DB.FilteredElementCollector(doc).WherePasses(DB.FamilyInstanceFilter(doc, t.Id)):
        look_at(one, u"a placed %s" % name_of(t))
if not order:
    stop(u"No material parameters", u"%s has no material parameters of its own, so there is nothing to fill." % family_name)

kept_lines = [u"%s: %s (%d)" % (n, m, len(w)) for (n, m), w in sorted(kept.items())]
notes = [u"%s: %d left empty, %s" % (n, len(w), why) for (n, why), w in sorted(blocked.items())]
if not empty:
    stop(u"Nothing to fill", u"Every material parameter Poch\u00e9 can change already has a material. Nothing was changed.",
         u"\n".join(kept_lines + notes))

# ---- 4. use, create, or ask -------------------------------------------------------------
covered = M.covers(family_name, wants)
rows = M.plan([n for n in order if n in empty], wants if covered else {"parameters": {}, "materials": {}}, list(materials))
answers = {}
for r in rows:
    if r["do"] not in (u"ask", u"pick"):
        continue
    asked = r["wants"] or r["parameter"]
    if asked not in answers:
        options = [((u"use", n), u"Use %s" % n, u"Already in the project") for n in r["near"][:NEAR_SHOWN]]
        if r["wants"]:
            options.append((CREATE, u"Create %s" % r["wants"], u"A new material in this project"))
        options += [(PICK, u"Pick another material", u"From everything in the project"),
                    (LEAVE, u"Leave it empty", u"Change nothing for this one")]
        answer = D.choose(u"Which material for %s?" % r["parameter"], options, eyebrow=u"Families", section=SEC,
                          message=(u"The project has no %s, but it has something close." % r["wants"]) if r["wants"] else
                          u"The materials list doesn't %s." % (u"know this parameter" if covered else u"cover this family yet"))
        if answer == PICK:
            name = D.pick([(n, None, n, None) for n in sorted(materials, key=lambda n: n.lower())],
                          u"Material for %s" % r["parameter"], noun=u"materials", eyebrow=u"Families", section=SEC)
            answer = (u"use", name) if name is not None else None
        if answer is None:
            script.exit()
        answers[asked] = answer
    answer = answers[asked]
    if answer == CREATE:
        r["do"], r["material"] = u"create", r["wants"]
    elif answer == LEAVE:
        r["do"], r["material"] = u"leave", None
    else:
        r["do"], r["material"] = u"use", answer[1]
new = M.to_create(rows)
filled = [r for r in rows if r["material"]]

# ---- 5. preview -----------------------------------------------------------------------------
out = script.get_output()
accent = ui.setup(out, u"Poch\u00e9 \u00b7 Family Materials", SEC)


def render(sub, done=False):
    try:
        out.clear()
        ui.setup(out, u"Poch\u00e9 \u00b7 Family Materials", SEC)
    except Exception:
        pass
    lines = []
    for r in rows:
        count = len(empty[r["parameter"]])
        what = {u"use": u"already in the project", u"create": u"created" if done else u"will be created",
                u"leave": u"left empty"}[r["do"]]
        right = u"%d of %d set" % (r.get("held", 0), count) if done else u"%d to fill" % count
        ok = r["material"] and (not done or r.get("held") == count)
        lines.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main"><div class="dt-title">%s</div>'
                     u'<div class="dt-meta">%s</div></div><div class="dt-right">%s%s</div></div>'
                     % (ui.glyph("inventory", accent), ui.esc(r["parameter"]),
                        ui.esc(u" \u00b7 ".join(x for x in (r["material"], what) if x)),
                        ui.dot("ok" if ok else "none" if not r["material"] else "attention"),
                        ui.esc(right if r["material"] else u"")))
    more = u"".join(u'<div class="dt-label">%s</div><div class="dt-card dt-pre">%s</div>'
                    % (ui.esc(t), ui.esc(u"\n".join(x))) for t, x in ((u"Left alone", kept_lines), (u"Notes", notes)) if x)
    out.print_html(u'<div class="dt-page">%s%s<div class="dt-rows">%s</div>%s%s</div>' % (
        ui.header(u"Families", family_name, sub),
        ui.stats([(len(set(r["material"] for r in rows if r["do"] == u"use")), u"Already here", None),
                  (len(new), u"Created" if done else u"To create", None),
                  (len(kept_lines), u"Left alone", None)]),
        u"".join(lines), more, ui.footer([u"Material.Create", u"AppearanceAssetElement.Duplicate", u"Parameter.Set"])))


render(u"Nothing changes until you confirm.")
if not filled:
    stop(u"Nothing to do", u"Every parameter was left empty. Nothing was changed.")
if not D.confirm(u"Give %s its materials?" % family_name,
                 u"%s %s Materials that were already chosen stay." % (
                     u"Poch\u00e9 creates %d new material%s." % (len(new), u"" if len(new) == 1 else u"s") if new else
                     u"No new materials are needed.", u"One undo takes it all back."),
                 yes=u"Do it", detail=u"\n".join(u"%s: %s%s" % (r["parameter"], r["material"],
                                                 u" (new)" if r["do"] == u"create" else u"") for r in filled),
                 eyebrow=u"Families", section=SEC, width=540):
    script.exit()


# ---- 6. create, then fill ---------------------------------------------------------------------
def pattern(name):
    if name == M.SOLID:
        for e in every(DB.FillPatternElement):
            if e.GetFillPattern().IsSolidFill:
                return e
        return None
    return DB.FillPatternElement.GetFillPatternElementByName(doc, DB.FillPatternTarget.Drafting, name)


def look(name, sources):
    """the material's own copy of a rendered look: one with its name that is already here, or a copy of the first
    source found. A source is an appearance, or a material that has one."""
    asset = DB.AppearanceAssetElement.GetAppearanceAssetElementByName(doc, name)
    if asset is not None:
        return asset
    for s in sources:
        asset = DB.AppearanceAssetElement.GetAppearanceAssetElementByName(doc, s)
        if asset is None and s in materials:
            asset = doc.GetElement(doc.GetElement(materials[s]).AppearanceAssetId)
        if asset is not None:
            return asset.Duplicate(name)
    return None


def create(name, spec):
    m = doc.GetElement(DB.Material.Create(doc, name))
    m.UseRenderAppearanceForShading = False
    m.Color = DB.Color(*spec["color"])
    m.Transparency = spec.get("transparency", 0)
    if spec.get("class"):
        m.MaterialClass = spec["class"]
    if spec.get("category"):
        m.MaterialCategory = spec["category"]
    if spec.get("description"):
        p = m.get_Parameter(DB.BuiltInParameter.ALL_MODEL_DESCRIPTION)
        if p is not None and not p.IsReadOnly:
            p.Set(spec["description"])
    if spec.get("cut_pattern"):
        e = pattern(spec["cut_pattern"])
        if e is None:
            notes.append(u"%s: the project has no cut pattern %s, so it has none" % (name, spec["cut_pattern"]))
        else:
            m.CutForegroundPatternId = e.Id
            m.CutForegroundPatternColor = DB.Color(*(spec.get("cut_color") or [0, 0, 0]))
    if spec.get("look_from"):
        asset = look(name, spec["look_from"])
        if asset is None:
            notes.append(u"%s: nothing to copy a rendered look from, so choose its appearance by hand" % name)
        else:
            m.AppearanceAssetId = asset.Id
    return m.Id


def own(element_id, parameter_id):
    """the same parameter again. Two can have one name, so it is found by its id."""
    e = doc.GetElement(element_id)
    for p in (e.Parameters if e is not None else []):
        if p.Id == parameter_id:
            return p
    return None


error = None
change = DB.Transaction(doc, u"Poch\u00e9: family materials")
change.Start()
try:
    for name in new:
        materials[name] = create(name, wants["materials"][name])
    for r in filled:
        for element_id, parameter_id in empty[r["parameter"]]:
            own(element_id, parameter_id).Set(materials[r["material"]])
    if change.Commit() != DB.TransactionStatus.Committed:
        error = u"Revit did not keep the change."
except Exception as ex:
    error = u"%s" % ex
    if change.HasStarted() and not change.HasEnded():
        change.RollBack()

# ---- 7. read it back, and say so ----------------------------------------------------------------
if error is None:
    for r in filled:
        for element_id, parameter_id in empty[r["parameter"]]:
            p = own(element_id, parameter_id)
            if p is not None and p.AsElementId() == materials[r["material"]]:
                r["held"] = r.get("held", 0) + 1
complete = error is None and all(r.get("held") == len(empty[r["parameter"]]) for r in filled)
result = {"family": family_name, "version": wants.get("version"), "when": time.strftime("%Y-%m-%d %H:%M"),
          "result": u"NOTHING CHANGED: %s" % error if error else u"DONE" if complete else u"SOME WERE NOT SET",
          "rows": [{"parameter": r["parameter"], "material": r["material"], "do": r["do"], "held": r.get("held", 0),
                    "slots": len(empty[r["parameter"]])} for r in rows], "kept": kept_lines, "notes": notes}
folder = os.path.join(home, "reports")
saved = os.path.join(folder, u"Materials %s %s.txt" % (
    u"".join(c for c in family_name if c not in u'\\/:*?"<>|'), time.strftime("%Y-%m-%d %H%M%S")))
try:
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(saved, "w", encoding="utf-8") as f:
        f.write(M.as_text(result))
except (IOError, OSError) as ex:
    saved = None
    notes.append(u"The report could not be saved: %s" % ex)
if error:
    stop(u"Nothing was changed", u"Revit did not accept the materials. Everything was undone.",
         error + (u"\n\nReport: %s" % saved if saved else u""))
render(u"Done. One undo takes it all back." if complete else u"Some were not set. See the brass dots.", done=True)
if D.confirm(u"%s has its materials" % family_name if complete else u"Some materials were not set",
             u"%d created, %d already in the project." % (len(new), len(set(r["material"] for r in rows if r["do"] == u"use"))),
             yes=u"Open the report's folder", no=u"Close", detail=u"\n".join(notes) or None, eyebrow=u"Families",
             section=SEC) and saved:
    try:
        os.startfile(folder)
    except Exception as ex:
        stop(u"The folder didn't open", u"Open it by hand. The report is there.", u"%s\n%s" % (folder, ex))
