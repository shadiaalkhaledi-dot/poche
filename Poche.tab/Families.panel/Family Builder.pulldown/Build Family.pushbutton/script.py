# -*- coding: utf-8 -*-
"""Families > Build Family.

Builds one family from the file the family page made, inside the new, empty family that is open, then tries
every test size and saves a report. The work is in lib/poche_family_engine.py; its header lists the Revit
calls it makes and where they were checked. This file only asks, starts it and shows what happened.

It builds only what was approved: the yes to the tables and the page's check stamp must both be for exactly
this recipe. It never loads a family. Nested families are loaded, and a family that is built in the open file is saved, by hand.

A family with a part that swaps takes two clicks. After the first one a person ties the parts to their parameter, which no
script can do. The second one finds the same family open and offers to check it, without building anything. So does a family with
a 2D part that Revit lets no script place.

A recipe of several small parts offers to build them all in one go. Each gets a new file of its own, and what passed is saved in
one folder. A person loads them from there: see lib/poche_family_set.py.

It can open the new family for you, at Fine and with its name: see lib/poche_family_start.py. The report it saves then holds a
picture and the reports of the small parts too, so there is one file to send. The page says where every family of the recipe stands: see
lib/poche_family_record.py, which also moves Revit's backups out of the folders with parts.

In an empty family from the wall based generic template it also offers a trial: can a script cut an opening in the wall that follows
its planes? The trial is undone, and only its report stays: see lib/poche_family_wall.py.

In the family of a pivot door's leaf with a plan swing loaded, it offers to place that swing: locked to the hinge and the face, linked to the
width and the thickness, and tested. See lib/poche_family_swing.py. In a door whose panels hold such a swing, it offers to hide everything else in plan:
see lib/poche_family_hide.py.

In a leaf with drawings of its steel loaded, it offers to put those dashed lines on the face. In the door around it, it links them to Show Steel Behind:
see lib/poche_family_steel.py.

In a pair of pivot doors with its elevation lines loaded (a detail item), it offers to place them in the elevation: in front of the face, locked, linked to the
door's sizes and ticks, and tested. See lib/poche_family_lines.py.
"""
__title__ = "Build\nFamily"
__doc__ = (u"Builds a Revit family from the file you downloaded from the family page, tries every test size, and saves a report to upload back.\n\nUse when: a recipe is approved and checked, and a new family is open from the right template. Or a door leaf is open with its plan swing loaded, to place and lock the swing. Or a door is open whose panels hold a swing, to hide the rest in plan. Or a door is open with its elevation lines loaded, to place and lock them. Or a leaf or its door is open, to put the dashed steel lines on the stone.\nChanges in the model: fills the open, empty family, or adds the swing to the open leaf, or hides the parts of the open door in plan, or adds the lines. One undo step, and everything is undone if it stops halfway. It doesn't save the family you build in.")

import io
import os

from pyrevit import DB, HOST_APP, forms, revit, script
from poche_names import name_of
import poche_dialogs as D
import poche_family_hide as hiding
import poche_family_lines as lines
import poche_family_listen as listen
import poche_family_page as page
import poche_family_recipe as R
import poche_family_record as known
import poche_family_report as report
import poche_family_run as run
import poche_family_set as parts
import poche_family_share as sharing
import poche_family_start as start
import poche_family_steel as steel
import poche_family_swing as swing
import poche_family_wall as wall
import poche_outside as outside
import poche_ui as ui

SEC = "families"                                     # Verdigris
TRY_HOLLOW, TRY_ROUND = False, False                 # two small trials before the first family. False skips one
TRY_SWAP = True                                      # the trial before a family with parts, when a second one is loaded
ALL = u"all the small parts"
SHARE = u"shared"                                    # tick Shared in the 2D parts that are saved
WALL = u"wall"                                       # the trial in an empty wall based family
SWING = u"swing"                                     # place a loaded plan swing in the open leaf
LINES = u"lines"                                     # place loaded elevation lines in the open door
HIDE = u"hide door"                                  # hide everything in plan but the panels that hold a swing
STEEL = u"steel lines"                               # put loaded drawings of the steel on the face of the open leaf
SWITCH = u"steel switch"                             # link them to the door's Show Steel Behind
HIDE_CARD = (HIDE, u"Hide the door in plan", u"Frames and hardware too. Only the swings in the panels stay visible")
STEEL_CARDS = {STEEL: (STEEL, u"Put the steel lines on the stone", u"In the open leaf: places them, links them and tests them"),
               SWITCH: (SWITCH, u"Link Show Steel Behind", u"In the open door: the panels follow it, and the old covered lines go off")}
SHOWN = 6                                            # how many files the first window lists

doc = revit.doc
home = os.path.join(ui.exchange_dir(__file__), "families")
notes = os.path.join(home, "check")                  # about families that wait for a step by hand
reports, built, begun = [os.path.join(home, n) for n in ("reports", "built", "main")]      # small parts go in built, families it opened in main
downloads = os.path.join(os.path.expanduser("~"), "Downloads")


def stop(title, message, detail=None):
    """say why, and leave. Only before the open family is changed: after script.exit() pyRevit answers Revit with
    Cancelled, and Revit takes back everything the click did, also what was committed."""
    D.notice(title, message, detail=detail, eyebrow=u"Families", section=SEC, ok=u"Close")
    script.exit()


def newer_poche():
    """is a newer Poch\u00e9 out? It goes by the last answer, and asks again in the background."""
    try:
        folder = os.path.abspath(__file__)
        while not folder.lower().endswith(".extension"):
            up = os.path.dirname(folder)
            if up == folder:
                return False
            folder = up
        is_out = outside.newer(folder, outside.answer_file())
        outside.look_for_newer(folder, outside.answer_file())
        return is_out
    except Exception:                                # only a reminder
        return False


def tidy():
    """Revit's own backups out of the folders that parts are loaded from."""
    for folder in (built, begun):
        try:
            known.tidy(folder, os.path.join(home, "backups"))
        except Exception:                            # the steps say to leave them out too
            continue


def where_it_stands(recipe):
    """(every family of the recipe, the page's card about them)."""
    try:
        rows = known.stands(recipe, reports, [built, begun])
        return rows, page.stands(rows, known.next_step(recipe, rows))
    except Exception:                                # a list that can't be made must not cost the report
        return [], u""


def show(done, recipe, name):
    """the page, and a last window with the report."""
    held = start.to_send(doc, done, recipe, reports)
    out = script.get_output()
    ui.setup(out, u"Poch\u00e9 \u00b7 Build Family", SEC)
    r = done["report"]
    headline, steps = run.summary(done, recipe, name)
    steps = start.in_its_own_words(steps, name, doc.PathName, held)
    selected = bool(r["by_hand"]) and select([i for h in r["by_hand"] for i in h["ids"]])
    out.print_html(page.page(r, name, headline, steps, done["problems"], selected, where_it_stands(recipe)[1]))
    if done["file"] and D.confirm(u"The report is saved", headline + u"\n\nThe page behind this window says what to do now.",
                                  yes=u"Open its folder", no=u"Close", detail=u"%s\n\nin %s" % (os.path.basename(done["file"]), os.path.dirname(done["file"])),
                                  eyebrow=u"Families", section=SEC):
        open_folder(os.path.dirname(done["file"]))


def find_templates(names):
    """{template name: path}. The first time a person picks each one, and that is remembered on this computer."""
    path, known = os.path.join(home, "templates.json"), {}
    if os.path.isfile(path):
        try:
            known = R.load(path)
        except (IOError, OSError, ValueError):       # damaged: ask again
            known = {}
    out = {}
    for name in names:
        if not os.path.isfile(known.get(name) or u""):
            D.notice(u"Pick the template once", u"Pick %s in the next window, the same one you use for File > New > Family. "
                     u"Poch\u00e9 remembers it." % name, eyebrow=u"Families", section=SEC, ok=u"Pick it")
            known[name] = forms.pick_file(files_filter=u"Family template (*.rft)|*.rft", init_dir=HOST_APP.app.FamilyTemplatePath)
            if not known[name]:
                script.exit()
        out[name] = known[name]
    try:
        if not os.path.isdir(home):
            os.makedirs(home)
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(report.as_json(known))
    except (IOError, OSError):                       # only a memory: next time it asks again
        pass
    return out


def build_parts(recipe, standards, small):
    """every small part in one go, each in a new file. Parts built before can be left out."""
    before, left = parts.built_before(reports, recipe), {}
    if before and D.confirm(u"Leave out what you have built already?", u"%d of these parts passed before, drawn exactly the same. Leave them out if you saved them." % len(before),
                            yes=u"Leave them out", no=u"Build all", detail=u"\n".join(u"%s, built %s" % (n, before[n]["when"]) for n in sorted(before)),
                            eyebrow=u"Families", section=SEC):
        small = [f for f in small if f["name"] not in before]
        for n in before:
            place = os.path.join(built, before[n]["folder"]) if before[n]["folder"] else None
            left[n] = place if place and os.path.isdir(place) else None
        if not small:
            stop(u"Nothing left to build", u"All the small parts are built already. Load them in a new family, then pick the family that holds them.",
                 u"\n".join(parts.load_too(left)))
    try:
        sizes = sum(len(R.cases(recipe, R.family_of(recipe, f["name"]))) for f in small)
    except (KeyError, R.RecipeError) as ex:
        stop(u"This file can't be built", u"Something in the recipe doesn't add up. Tell the family page.", u"%s" % ex)
    folder = parts.new_folder(built, u"%s v%s" % (recipe["id"], recipe["version"]))
    if not D.confirm(u"Build %d parts?" % len(small), u"Poch\u00e9 builds each part in a new file of its own, tries its test sizes, and saves "
                     u"the ones that pass in one folder. What you have open is not touched. Revit is busy until it is done.", yes=u"Build them",
                     detail=u"\n".join([f["name"] for f in small] + [u"", u"Test sizes %d" % sizes, u"Folder     %s" % folder]),
                     eyebrow=u"Families", section=SEC):
        script.exit()
    templates = find_templates(sorted(set(f["template"] for f in small)))
    done = parts.build(HOST_APP.app, recipe, standards, templates, folder, reports, u"Poche button", listen=listen.listen,
                       leave_out=list(left))
    headline, steps = parts.summary(done, recipe, left)
    out = script.get_output()
    ui.setup(out, u"Poch\u00e9 \u00b7 Build Family", SEC)
    out.print_html(page.set_page(done, recipe, headline, steps, where_it_stands(recipe)[1]))
    if done["file"] and D.confirm(u"The report is saved", headline + u"\n\nThe page behind this window says what to do now.",
                                  yes=u"Open its folder", no=u"Close", detail=u"%s\n\nin %s" % (os.path.basename(done["file"]), os.path.dirname(done["file"])),
                                  eyebrow=u"Families", section=SEC):
        open_folder(os.path.dirname(done["file"]))
    script.exit()


def open_new(recipe, family, missing, rows):
    """a new family for this one, saved with its name and opened at Fine. Then a person loads the parts, and clicks again."""
    name = family["name"]
    if not D.confirm(u"Open a new family for %s?" % name, u"Poch\u00e9 makes it from the template, sets it to %sFine, saves it with its name and opens it. "
                     u"What you have open stays open." % (u"1 : %d and " % start.SCALE if family["kind"] == "2d" else u""), yes=u"Open it",
                     detail=family["template"], eyebrow=u"Families", section=SEC):
        return
    path = start.place(os.path.join(begun, u"%s v%s" % (recipe["id"], recipe["version"])), name)
    template = find_templates([family["template"]])[family["template"]]
    try:
        start.start(HOST_APP.app, HOST_APP.uiapp, template, path, family["kind"] == "2d")
    except Exception as ex:
        stop(u"The new family didn't open", u"Use File > New > Family and pick the template below. Then click Build Family again.", u"%s\n\n%s" % (family["template"], ex))
    lines = [u"From %s:\n%s\n" % (place or u"the folder where you saved it" if len(names) == 1 else place or u"the folders where you saved them", u"\n".join(names))
             for place, names in known.where_parts_are(missing, rows)]
    stop(u"%s is open" % name, u"Load its parts now: Insert > Load Family. They are named below. Then click Build Family again." if missing else
         u"It is empty and ready. Click Build Family again to build it.", u"\n".join(lines) or path)


def make_shared(recipe, files):
    """tick Shared in the saved 2D parts, so a project can keynote each one."""
    if not D.confirm(u"Make %d saved parts shared?" % len(files), u"Then a project can keynote each part by itself. Poch\u00e9 opens each file, ticks Shared and saves it. "
                     u"You load them into the bigger family by hand. A shared part can't go back to not shared under the same name.",
                     yes=u"Make them shared", detail=u"\n".join(files), eyebrow=u"Families", section=SEC):
        script.exit()
    rows = sharing.share(HOST_APP.app, files)
    tidy()                                           # saving left a backup of each
    names = [os.path.splitext(os.path.basename(f))[0] for f in files]
    holders = [f["name"] for f in recipe["families"] if [n for n in run.needs(f) if n in names]]
    out = script.get_output()
    ui.setup(out, u"Poch\u00e9 \u00b7 Build Family", SEC)
    out.print_html(page.share_page(recipe, rows, sharing.steps(rows, holders)))
    script.exit()


def try_wall():
    """the trial with an opening in the wall of this empty family."""
    if not D.confirm(u"Try an opening in this wall?", u"Poch\u00e9 cuts an opening, moves it and makes the wall thicker, then undoes all of it. "
                     u"What Revit answers goes in a report.", yes=u"Try it", eyebrow=u"Families", section=SEC):
        script.exit()
    done = wall.ask_revit(doc, reports, u"Poche button")
    out = script.get_output()
    ui.setup(out, u"Poch\u00e9 \u00b7 Build Family", SEC)
    out.print_html(wall.page(done))
    if done["file"] and D.confirm(u"The report is saved", u"Send it to Claude, then close this family without saving.", yes=u"Open its folder", no=u"Close",
                                  detail=u"%s\n\nin %s" % (os.path.basename(done["file"]), os.path.dirname(done["file"])), eyebrow=u"Families", section=SEC):
        open_folder(os.path.dirname(done["file"]))
    script.exit()


def place_swing():
    """a loaded plan swing goes in the open leaf: placed, locked, linked and tested."""
    if swing.placed(doc):
        if D.confirm(u"The swing is in already", u"Poch\u00e9 can ask Revit whether the floor plan shows it. Nothing is changed. To place it again, delete it first.",
                     yes=u"Check it", no=u"Close", eyebrow=u"Families", section=SEC):
            show_swing(swing.check_it(doc, reports, u"Poche button"))
        script.exit()
    try:
        leaf = swing.Leaf(doc)
        found = u"\n".join(u"%s from %s, now %g" % (word, p.Definition.Name, round(leaf.size(p), 2)) for word, p in (
            (u"Width    ", leaf.width), (u"Thickness", leaf.thickness)))
        near, far, face = name_of(leaf.near), name_of(leaf.far), name_of(leaf.face)
    except Exception as ex:
        stop(u"The swing can't be placed here", u"Poch\u00e9 didn't find the leaf's edges and sizes in this family.", u"%s" % ex)
    types = swing.swings(doc)
    which = 0 if len(types) == 1 else D.choose(u"Which swing?", [(i, name_of(t), name_of(t.Family)) for i, t in enumerate(types)],
                                               eyebrow=u"Families", section=SEC, message=u"More than one type is loaded.")
    if which is None:
        script.exit()
    end = D.choose(u"Where is the hinge?", [
        (swing.START, u"On the left in plan", u"The swing is held to %s" % near),
        (swing.END, u"On the right in plan", u"The swing goes in mirrored, held to %s" % far)],
        eyebrow=u"Families", section=SEC, start=swing.guess(doc.Title), message=u"Look at the floor plan with the opening side at the bottom.")
    if end is None:
        script.exit()
    how = D.choose(u"Place the swing in %s?" % doc.Title, [
        (u"hide", u"Place it, and hide the leaf in plan", u"Only the swing shows in a floor plan. 3D and elevations stay as they are"),
        (u"place", u"Only place it", u"The leaf stays visible in plan")],
        eyebrow=u"Families", section=SEC, message=u"Poch\u00e9 locks it to %s and %s, links it, and tries other sizes. Nothing is saved, and one Ctrl+Z takes it out.\n\n%s" % (
            near if end == swing.START else far, face, found))
    if how is None:
        script.exit()
    show_swing(swing.put_in(doc, types[which], end, how == u"hide", reports, u"Poche button", listen=listen.listen))
    # no script.exit() from here on: Revit would take the swing out again (see stop)


def place_lines():
    """loaded elevation lines go in the open door: placed, locked, linked and tested."""
    if lines.placed(doc):
        stop(u"The elevation lines are in already", u"Delete them, and the plane '%s', to place them again. Nothing was changed." % lines.OWN)
    try:
        door = lines.Door(doc)
        found = [u"%s from %s, now %g" % (a, b, round(door.value(b), 2)) for a, b in door.links() if b != lines.STEEL]
    except Exception as ex:
        stop(u"The elevation lines can't be placed here", u"Nothing was changed.", u"%s" % ex)
    types = lines.items(doc)
    which = 0 if len(types) == 1 else D.choose(u"Which elevation lines?", [(i, name_of(t), name_of(t.Family)) for i, t in enumerate(types)],
                                               eyebrow=u"Families", section=SEC, message=u"More than one type is loaded.")
    if which is None:
        script.exit()
    if not D.confirm(u"Place the elevation lines?", u"Poch\u00e9 puts them in front of the leaves, locks and links them, turns on their three ticks, and tries other sizes. Revit is busy for a "
                     u"few minutes. Nothing is saved, and one Ctrl+Z takes it all out.", yes=u"Place them", detail=u"\n".join(found), eyebrow=u"Families", section=SEC):
        script.exit()
    show_swing(lines.put_in(doc, types[which], reports, u"Poche button", listen=listen.listen), lines)
    # no script.exit() from here on (see stop)


def hide_door():
    """hide every part of the open door in plan, except the ones that hold a plan swing."""
    try:
        inside = hiding.look_inside(doc)
        away, stay, unknown = hiding.sort(doc, inside)
    except Exception as ex:
        stop(u"Poch\u00e9 couldn't look inside the parts", u"Nothing was changed.", u"%s" % ex)
    if not stay:
        stop(u"No part with a plan swing", (u"Poch\u00e9 couldn't look inside the parts below. Close them if they are open in Revit, then click again." if unknown else
                                            u"Load the panels with their swing into this door first.") + u" Nothing was changed.",
             u"\n".join(u"%s: %s" % (n, inside[n]) for n in sorted(set(unknown))) or None)
    detail = [u"Hidden in plan:"] + hiding.counted(away) + [u"", u"Left alone, for the swing inside:"] + hiding.counted(stay)
    if unknown:
        detail += [u"", u"Left alone, Poch\u00e9 couldn't look inside:"] + hiding.counted(unknown)
    if not D.confirm(u"Hide %d parts in plan?" % len(away), u"Only the swings stay visible in a floor plan. 3D and elevations stay as they are. "
                     u"Nothing is saved, and one Ctrl+Z takes it back.", yes=u"Hide them", detail=u"\n".join(detail), eyebrow=u"Families", section=SEC):
        script.exit()
    done = hiding.hide(doc, inside, reports, u"Poche button", listen=listen.listen)
    out = script.get_output()                        # no script.exit() from here on (see stop)
    ui.setup(out, u"Poch\u00e9 \u00b7 Build Family", SEC)
    out.print_html(hiding.page(done))
    if done["file"] and D.confirm(u"The report is saved", hiding.headline(done["report"]) + u"\n\nThe page behind this window says what to do now.", yes=u"Open its folder", no=u"Close",
                                  detail=u"%s\n\nin %s" % (os.path.basename(done["file"]), os.path.dirname(done["file"])), eyebrow=u"Families", section=SEC):
        open_folder(os.path.dirname(done["file"]))


def steel_lines():
    """the loaded drawings of this leaf's steel go on its face."""
    if steel.placed(doc):
        stop(u"The lines are in already", u"Nothing was changed. To place them again, delete them first.")
    side = steel.side_of(doc.Title) or D.choose(u"Which leaf is this?", [(u"left", u"The left leaf", u"Seen from the front"), (u"right", u"The right leaf", u"Seen from the front")],
                                               eyebrow=u"Families", section=SEC, message=u"The name of the open family doesn't say it.")
    if side is None:
        script.exit()
    items = steel.for_side(doc, side)
    names = [n for n, _ in items]
    if not items or steel.lacking(names):
        stop(u"Load the drawings first", u"The %s leaf needs two drawings of its steel. Use Insert > Load Family, then click Build Family again." % side,
             u"\n".join(steel.lacking(names)) or u"The two with Steel %s in the name" % side.capitalize())
    if not D.confirm(u"Put the steel lines in %s?" % doc.Title, u"Poch\u00e9 places them on the face of the stone, links them to the sizes and to Show Steel Behind, and tries other sizes. "
                     u"Nothing is saved, and one Ctrl+Z takes it back.", yes=u"Put them in", detail=u"\n".join(names), eyebrow=u"Families", section=SEC):
        script.exit()
    show_steel(steel.put_in(doc, items, reports, u"Poche button", listen=listen.listen))


def steel_switch():
    """the door's Show Steel Behind works the new lines, and the old ones go off."""
    try:
        inside = steel.look_inside(doc)
    except Exception as ex:
        stop(u"Poch\u00e9 couldn't look inside the parts", u"Nothing was changed.", u"%s" % ex)
    unknown = [n for n in sorted(inside) if inside[n] not in (True, False)]
    new, old = [[n for n in sorted(inside) if inside[n] is w] for w in (True, False)]
    if unknown:
        stop(u"Poch\u00e9 couldn't look inside a part", u"Close it if it is open in Revit, then click again. Nothing was changed.", u"\n".join(u"%s: %s" % (n, inside[n]) for n in unknown))
    if not new:
        stop(u"No panel with the new lines", u"Load the panels with their steel lines into this door first. Nothing was changed.")
    if not D.confirm(u"Link Show Steel Behind?", u"The panels follow the switch, and the old lines behind the stone go off. Nothing is saved, and one Ctrl+Z takes it back.",
                     yes=u"Link it", detail=u"\n".join([u"Follow the switch:"] + new + [u"", u"Old lines off:"] + (old or [u"none"])), eyebrow=u"Families", section=SEC):
        script.exit()
    show_steel(steel.connect(doc, inside, reports, u"Poche button", listen=listen.listen))


def show_steel(done):
    out = script.get_output()                        # no script.exit() from here on (see stop)
    ui.setup(out, u"Poch\u00e9 \u00b7 Build Family", SEC)
    out.print_html(steel.page(done))
    if done["file"] and D.confirm(u"The report is saved", steel.headline(done["report"]) + u"\n\nThe page behind this window says what to do now.", yes=u"Open its folder", no=u"Close",
                                  detail=u"%s\n\nin %s" % (os.path.basename(done["file"]), os.path.dirname(done["file"])), eyebrow=u"Families", section=SEC):
        open_folder(os.path.dirname(done["file"]))


def show_swing(done, tool=swing):
    """bring the view it is in up, add its picture to the report, and show the page. tool = whose page it is."""
    try:
        revit.uidoc.ActiveView = done["plan"]
        revit.uidoc.RefreshActiveView()
    except Exception:                                # the page says to open it
        pass
    start.to_send_picture(doc, done)
    out = script.get_output()
    ui.setup(out, u"Poch\u00e9 \u00b7 Build Family", SEC)
    out.print_html(tool.page(done))
    if done["file"] and D.confirm(u"The report is saved", tool.headline(done["report"]) + u"\n\nThe page behind this window says what to do now.", yes=u"Open its folder", no=u"Close",
                                  detail=u"%s\n\nin %s" % (os.path.basename(done["file"]), os.path.dirname(done["file"])), eyebrow=u"Families", section=SEC):
        open_folder(os.path.dirname(done["file"]))


def open_folder(path):
    try:
        os.startfile(path)
    except Exception as ex:
        D.notice(u"The folder didn't open", u"Open it by hand. The report is there.", detail=u"%s\n%s" % (path, ex),
                 eyebrow=u"Families", section=SEC, ok=u"Close")      # not stop(): the family is built by now


def select(ids):
    """select the parts for the step by hand. If it doesn't work, the page says to do that by hand too."""
    try:
        revit.get_selection().set_to([doc.GetElement(i) for i in ids])
        return True
    except Exception:
        return False


open_family = doc is not None and doc.IsFamilyDocument
is_newer = newer_poche()
tidy()

# ---- 0. is this a family that waits for its check? -------------------------------
note = run.built_here(doc, notes) if open_family else None
is_door = open_family and hiding.is_offered(doc)
extra = ([HIDE_CARD] if is_door else []) + [STEEL_CARDS[k] for k, there in (
    (STEEL, open_family and steel.leaf_is_offered(doc)), (SWITCH, open_family and steel.door_is_offered(doc))) if there]
choice = None
if note:
    swap = u" and ".join(p["name"] for p in R.swaps(R.family_of(note["recipe"], note["name"])))
    by_hand = u" and ".join(p["part"] for p in note["made"].get("to_place") or [])
    linked = u" and ".join(sorted(set(l["part"] for l in note["made"].get("to_link") or [])))
    choice = D.choose(u"Check %s?" % note["name"], [
        (u"check", u"Check this family", u"Tries every test size%s. Nothing is changed" % (
            u", with %s doing the swapping" % swap if swap else u"")),
        (u"build", u"Build another family", u"Open a new, empty family for it first")] + extra,
        eyebrow=u"Families", section=SEC, message=u"Poch\u00e9 built the open family on %s. Check it once %s." % (
            note["when"], u" and ".join(([u"you have placed " + by_hand] if by_hand else []) + ([u"you have linked " + linked] if linked else []) + ([u"its parts are tied to " + swap] if swap else []))))
    if choice is None:
        script.exit()
    if choice == u"check":
        reasons = run.why_not(note["recipe"], note["standards"])
        if reasons:
            stop(u"This family can't be checked", u"Its recipe isn't approved any more.", u"\n".join(reasons))
        show(run.check(doc, note, reports, u"Poche button", listen=listen.listen), note["recipe"], note["name"])
        script.exit()

# ---- 1. which file ---------------------------------------------------------------
found = run.find([os.path.join(home, "recipes"), downloads])[:SHOWN]
options = [(i, u"%s, version %s" % (f["recipe"].get("detail") or f["recipe"].get("id"), f["recipe"].get("version")),
            os.path.basename(f["path"])) for i, f in enumerate(found)]
options = extra[::-1] + options
if open_family and swing.is_offered(doc):
    options.insert(0, (SWING, u"Place the plan swing", u"In the open leaf: locks it, links it and tests it"))
if open_family and lines.is_offered(doc):
    options.insert(0, (LINES, u"Place the elevation lines", u"In the open door: locks them, links them and tests them"))
if open_family and wall.is_wall_based(doc):
    options.append((WALL, u"Trial: an opening in the wall", u"For this empty wall based family. Nothing is kept but a report"))
options.append((u"pick", u"Pick another file", u"The build file you downloaded from the family page"))
choice = choice if choice in (HIDE, STEEL, SWITCH) else D.choose(u"Build a family", options, eyebrow=u"Families", section=SEC,
                  message=u"Pick the file from the family page. These are the newest in your Downloads folder." + (
                      u"\n\nA newer Poch\u00e9 is out. Click Help > Update, then pyRevit > Reload, and come back." if is_newer else u""))
if choice is None:
    script.exit()


def build(choice):
    """the trial in a wall, or a family from the chosen file."""
    if choice == WALL:
        try_wall()
    if choice == u"pick":
        path = forms.pick_file(files_filter=u"Family build file (*.json)|*.json", init_dir=downloads)
        if not path:
            script.exit()
        chosen = run.read(path)
        if not chosen:
            stop(u"This is not a build file", u"Pick the .json file you downloaded from the family page.", path)
    else:
        chosen = found[choice]
    recipe, standards = chosen["recipe"], chosen["standards"]
    if standards is None and os.path.isfile(os.path.join(home, "standards.json")):
        standards = R.load(os.path.join(home, "standards.json"))
    reasons = run.why_not(recipe, standards)
    if reasons:
        stop(u"This file can't be built yet", u"Go back to the family page, then download it again.", u"\n".join(reasons))

    # ---- 2. which family, and is the right template open ------------------------------
    families = recipe["families"]
    loaded = [name_of(f) for f in DB.FilteredElementCollector(doc).OfClass(DB.Family)] if open_family else []
    rows, small = [], parts.small_parts(recipe)
    stand = where_it_stands(recipe)[0]
    so_far = dict((r["family"], known.words(r) + u". ") for r in stand if r["state"] != known.TO_DO)
    if len(small) > 1:
        rows.append((ALL, u"All %d small parts in one go" % len(small), u"Each in a new file of its own, saved in one folder"))
    for i, f in enumerate(families):
        missing = [n for n in run.needs(f) if n not in loaded]
        rows.append((f["name"], u"%d. %s" % (i + 1, f["name"]),
                     so_far.get(f["name"], u"") + (
                         u"Load %s into this family first" % u" and ".join(missing) if missing and open_family else
                         u"Ready to build" if open_family else u"Poch\u00e9 opens a new family for it")))
    flat = [f["name"] for f in small if f["kind"] == "2d"]
    to_share = [r["file"] for r in stand if r["family"] in flat and r.get("saved")] if len(small) > 1 else []
    if to_share:
        rows.append((SHARE, u"Make the saved 2D parts shared", u"So a project can keynote each part. %d are saved" % len(to_share)))
    # begin at the family that is open, or else at the next one to build
    open_yet = [r["family"] for r in stand if not r["done"]]
    here = [f["name"] for f in families if open_family and doc.Title.lower() in (f["name"].lower(), f["name"].lower() + u".rfa")]
    begin = (here or ([ALL] if len([n for n in open_yet if n in [f["name"] for f in small]]) > 1 else open_yet) or [None])[0]
    name = rows[0][0] if len(rows) == 1 else D.choose(
        u"Which family?", rows, eyebrow=u"Families", section=SEC, message=u"Build them in this order. Each one goes inside the next.", start=begin)
    if name is None:
        script.exit()
    if name == SHARE:
        make_shared(recipe, to_share)
    if name == ALL:
        build_parts(recipe, standards, small)
    family = R.family_of(recipe, name)
    missing = [n for n in run.needs(family) if n not in loaded]
    if not open_family or (missing and doc.Title.lower() not in (name.lower(), name.lower() + u".rfa")):
        open_new(recipe, family, missing, stand)
    if not open_family:
        stop(u"Open a new family first", u"Use File > New > Family and pick the template below. Then click Build Family again.",
             family["template"])
    if missing:
        stop(u"Load the inner family first", u"Use Insert > Load Family for the family below. Then click Build Family again.",
             u"\n".join(missing))

    # ---- 3. show it, then build ------------------------------------------------------
    try:
        sizes, _ = R.cases(recipe, family), R.locks(family)
    except (KeyError, R.RecipeError) as ex:
        stop(u"This file can't be built", u"Something in the recipe doesn't add up. Tell the family page.", u"%s" % ex)
    detail = u"\n".join([u"Recipe     %s, version %s" % (recipe["id"], recipe["version"]), u"Open now   %s" % doc.Title,
                         u"Parameters %d" % len(family["parameters"]),
                         u"Parts      %d" % sum(len(family.get(k, [])) for k in ("solids", "lines", "nested")),
                         u"Test sizes %d" % len(sizes)])
    if not D.confirm(u"Build %s?" % name, u"Poch\u00e9 fills the open family, then tries every test size. Revit is busy until it is "
                     u"done. Nothing is saved.", yes=u"Build", detail=detail, eyebrow=u"Families", section=SEC):
        script.exit()
    done = run.run(doc, recipe, standards, name, reports, u"Poche button", listen=listen.listen,
                   try_hollow=TRY_HOLLOW, try_round=TRY_ROUND, try_swap=TRY_SWAP, notes=notes)

    # ---- 4. what happened ------------------------------------------------------------
    show(done, recipe, name)


if choice == SWING:
    place_swing()
elif choice == LINES:
    place_lines()
elif choice == HIDE:
    hide_door()
elif choice == STEEL:
    steel_lines()
elif choice == SWITCH:
    steel_switch()
else:
    build(choice)
