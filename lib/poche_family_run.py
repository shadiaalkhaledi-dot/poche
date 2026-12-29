# -*- coding: utf-8 -*-
"""What the Build Family button and the Dynamo script share around the engine: reading the file from the
family page, checking that it may be built, running it, saving the report, and saying what to do next.

The file from the page is a "build file" (format dlg-build/1): {"format", "recipe", "standards"}. It carries the
standards it was checked with, so there is one file to download. A plain recipe works too when a standards.json is given.

A family with a swapped part needs a step by hand and then a second click. The first one leaves a note (format
poche-made/1) with the recipe and the ids of what it made, so the second one knows the open family again and checks it.
"""
import hashlib
import io
import json
import os
import time

import poche_family_recipe as R
import poche_family_report as report
from poche_names import name_of

BUILD_FILE = u"dlg-build/1"
NOTE = u"poche-made/1"
BIGGEST = 5000000                                    # bytes. A build file is far smaller
FILES = ("poche_names", "poche_family_recipe", "poche_family_report", "poche_family_shared", "poche_family_engine",
         "poche_family_settle", "poche_family_swap", "poche_family_run")                         # what a build runs on, in the order they need each other
NEWEST = 60                                          # how many files of a folder are looked at


def unpack(data):
    """(recipe, standards or None) of a file's content. (None, None) when it is something else."""
    kind = data.get("format") if isinstance(data, dict) else None
    if kind == BUILD_FILE:
        return data.get("recipe"), data.get("standards")
    return (data, None) if kind == R.FORMAT else (None, None)


def read(path):
    """{"path", "recipe", "standards", "when"} of a file from the page, or None."""
    try:
        if os.path.getsize(path) > BIGGEST:
            return None
        with io.open(path, encoding="utf-8-sig") as f:
            text = f.read()
        if BUILD_FILE not in text and R.FORMAT not in text:
            return None
        recipe, standards = unpack(json.loads(text))
    except (IOError, OSError, ValueError):
        return None
    return recipe and {"path": path, "recipe": recipe, "standards": standards, "when": os.path.getmtime(path)}


def find(folders):
    """every build file or recipe in these folders, newest first. The same recipe in two places is listed once."""
    paths, out, seen = [], [], set()
    for folder in folders:
        if os.path.isdir(folder):
            paths += [os.path.join(folder, n) for n in os.listdir(folder) if n.lower().endswith(".json")]
    for path in sorted(paths, key=os.path.getmtime, reverse=True)[:NEWEST]:
        hit = read(path)
        if hit:
            key = report.as_json([hit["recipe"], hit["standards"] is None], None)
            if key not in seen:
                seen.add(key)
                out.append(hit)
    return out


def why_not(recipe, standards):
    """every reason this file may not be built, in plain words. Empty means it may."""
    if not standards:
        return [u"This file has the recipe but not the standards. Download the build file from the family page."]
    try:
        return R.why_not(recipe, standards)
    except (KeyError, TypeError, AttributeError, R.RecipeError) as ex:
        return [u"This file is damaged or not finished (%s). Download it again from the family page." % ex]


needs = R.needs


def after(recipe, name):
    """the families of this recipe that nest this one."""
    return [f for f in recipe["families"] if name in needs(f)]


def file_name(r):
    return u"%s v%s %s %s%s" % (r["recipe"]["family"], r["recipe"]["version"], r["where"], r["when"].replace(u":", u""), u" check" if r.get("checked") else u"")


def code_id(texts):
    """eight letters that change with any change in the code. texts = {name: text} of FILES. In the report it says
    exactly which code ran, and it is the same for the button and for the Dynamo script made from the same files."""
    h = hashlib.sha256()
    for name in FILES:
        h.update((name + u"\n" + texts[name].replace(u"\r\n", u"\n")).encode("utf-8"))
    return u"" + h.hexdigest()[:8]


def code_on_disk():
    folder, texts = os.path.dirname(os.path.abspath(__file__)), {}
    for name in FILES:
        with io.open(os.path.join(folder, name + ".py"), encoding="utf-8") as f:
            texts[name] = f.read()
    return code_id(texts)


class Progress(object):
    """one line on disk for everything that starts, so a Revit that dies still leaves word of where it was. Every line
    is written and closed at once. A folder that can't be written to never stops a build."""
    def __init__(self, folder, name):
        self.path = os.path.join(folder, name)

    def __call__(self, text):
        try:
            if not os.path.isdir(os.path.dirname(self.path)):
                os.makedirs(os.path.dirname(self.path))
            with io.open(self.path, "a", encoding="utf-8") as f:
                f.write(u"%s  %s\n" % (time.strftime("%H:%M:%S"), text))
        except Exception:
            return

    def done(self):
        try:
            os.remove(self.path)
        except Exception:
            return


def leave_note(folder, recipe, standards, name, r):
    """what the second click needs. Written over the note of an earlier build of the same family."""
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(os.path.join(folder, name + u".json"), "w", encoding="utf-8") as f:
        f.write(report.as_json({"format": NOTE, "recipe": recipe, "standards": standards, "name": name, "made": r["made"],
                                  "when": r["when"], "code": r["versions"]["code"]}))


def built_here(doc, folder):
    """the note about the family that is open now, or None. It is the same one when every plane the build made is there, by
    its id and its name."""
    for path in sorted([os.path.join(folder, n) for n in os.listdir(folder)], key=os.path.getmtime, reverse=True) if os.path.isdir(folder) else []:
        try:
            with io.open(path, encoding="utf-8") as f:
                note = json.load(f)
            if note["format"] != NOTE:
                continue
            own = [n for n, _ in R.references(R.family_of(note["recipe"], note["name"]))]
            found = [(n, doc.GetElement(note["made"]["planes"][n])) for n in own]
        except (IOError, OSError, ValueError, KeyError, TypeError, R.RecipeError):
            continue
        if found and not [n for n, e in found if e is None or name_of(e) != n]:
            return note
    return None


def about_run(doc, how, code):
    return {"Revit": u"%s" % doc.Application.VersionNumber, "host": how, "code": code or code_on_disk()}


def check(doc, note, folder, how, where=u"revit", code=None, listen=None):
    """test the open family that an earlier run() built, after its swapped parts were tied by hand. note = built_here().
    Gives the same as run()."""
    import poche_family_engine as engine
    recipe, name, when = note["recipe"], note["name"], u"" + time.strftime("%Y-%m-%d %H:%M")
    versions = dict(about_run(doc, how, code), **{"built with code": note["code"], "built": note["when"]})
    say = Progress(folder, u"%s v%s check in progress %s.txt" % (name, recipe["version"], time.strftime("%Y-%m-%d %H%M%S")))
    say(u"checking %s, recipe %s version %s, %s, code %s" % (name, recipe["id"], recipe["version"], how, versions["code"]))
    r = engine.check(doc, recipe, note["standards"], name, note["made"], where, when, versions, listen, say)
    return finish(doc, r, recipe, name, folder, say, [])


def run(doc, recipe, standards, name, folder, how, where=u"revit", code=None, listen=None, try_hollow=True,
        try_round=True, try_swap=True, notes=None):
    """build one family in the open document, then save its report and type catalog in folder. code = code_id() of
    what runs, worked out from disk when it isn't given. listen: see poche_family_engine.build. try_hollow and
    try_round = the two trials in poche_family_settle, for a family with no nested parts. try_swap = the one in
    poche_family_swap, for a family with them. notes = the folder for the note that check() needs.
    {"report", "text": path of the .txt, "file": path of the .json to upload, "catalog": path or None, "problems"}"""
    import poche_family_engine as engine
    import poche_family_settle as settle
    import poche_family_swap as swapping
    problems, family = [], R.family_of(recipe, name)
    versions = about_run(doc, how, code)
    when, tried, stop, not_tried = u"" + time.strftime("%Y-%m-%d %H:%M"), None, None, None
    say = Progress(folder, u"%s v%s in progress %s.txt" % (name, recipe["version"], time.strftime("%Y-%m-%d %H%M%S")))
    say(u"%s, recipe %s version %s, %s, code %s" % (name, recipe["id"], recipe["version"], how, versions["code"]))
    learned, undone = settle.ask(doc, say, dragging=bool(needs(family)))   # first, in the empty family, so it never touches a built one
    if not undone:
        stop = u"The test questions could not be undone, so nothing was built."
    if R.swaps(family) and not notes:
        stop = u"This family has a part that swaps. It is built and checked with the Poch\u00e9 button, not here."
    solid = family["kind"] == "3d" and not R.not_built_yet(family)              # the trials all build 3D parts
    alone = solid and not needs(family)
    if try_hollow and alone and not stop:
        try:
            tried = settle.hollow(doc, standards, family, where, when, versions, listen, say)
        except Exception as ex:                      # a trial that can't start must not cost the real build
            tried = {"question": settle.HOLLOW, "answer": u"no answer: the trial itself failed. %s" % ex, "worked": False,
                     "undone": not doc.IsModifiable, "report": None}      # modifiable = its change is still open
        if not tried["undone"]:                      # never build on top of a trial that is still there
            stop = u"The trial with a hollow tube could not be undone, so nothing was built. " + tried["answer"]
    if try_round and alone and not stop:
        rows, undone = settle.circles(doc, say)
        learned += rows
        if not undone:
            stop = u"The trial with a round hole could not be undone, so nothing was built."
    if solid and not stop:                           # does Revit take a 2D part in a view? All its answers, also when the build is undone
        rows, undone = settle.flat_parts(doc, family, say)
        learned += rows
        if not undone:
            stop = u"The trial with a 2D part could not be undone, so nothing was built."
    if try_swap and solid and swapping.first_part(family) and not R.swaps(family) and not stop:      # a swap of its own is tested in the build
        try:                                         # swapped only when a second family is loaded that could take the place
            rows, undone = swapping.swap(doc, recipe, standards, family, where, when, versions, listen, say)
            not_tried = None if [q for q in rows if q["asked"].startswith(swapping.AFTER)] else swapping.why_not_tried(doc, family)
        except Exception as ex:                      # it must not cost the real build
            rows, undone = [{"settles": swapping.SWAP, "asked": u"the trial itself", "expected": u"no error",
                             "answer": u"%s" % ex}], not doc.IsModifiable
        learned += rows
        if not undone:
            stop = u"The trial with a swapped part could not be undone, so nothing was built."
    say(u"building")
    r = engine.build(doc, recipe, standards, name, where, when, versions, listen, say=say, stop=stop)
    r["learned"], r["tried"], r["swap_not_tried"] = learned + r["learned"], tried, not_tried
    if r["made"]:
        try:
            leave_note(notes, recipe, standards, name, r)
        except Exception as ex:                      # the family is built by now: whatever goes wrong here, its report is saved
            problems.append(u"The note for the check could not be saved in %s (%s). Without it a second click can't check this family." % (notes, ex))
    return finish(doc, r, recipe, name, folder, say, problems)


def finish(doc, r, recipe, name, folder, say, problems):
    """save the report and the type catalog."""
    import poche_family_swap as swapping
    family = R.family_of(recipe, name)
    r.pop("made", None)                              # it is in the note
    r["utc"] = u"" + time.strftime("%Y-%m-%d %H:%M", time.gmtime())           # "when" is the time on this computer
    try:
        r["unused"] = swapping.unused(doc, recipe, family)
    except Exception as ex:                          # only a reminder
        r["unused"] = []
        problems.append(u"Could not look for loaded families that aren't used (%s)." % ex)
    say(u"saving the report")
    out = {"report": r, "text": None, "file": None, "catalog": None, "problems": problems}
    try:
        out["text"] = report.save(r, folder, file_name(r))
        out["file"] = out["text"][:-4] + u".json"
        say.done()
    except Exception as ex:
        problems.append(u"The report could not be saved in %s (%s)." % (folder, ex))
    try:
        text = R.catalog(recipe, family)
        if text and not r["break"]:
            path = os.path.join(folder, name + u".txt")
            with io.open(path, "w", encoding="ascii", newline="") as f:
                f.write(text)
            out["catalog"] = path
    except (IOError, OSError, R.RecipeError) as ex:
        problems.append(u"The type catalog could not be written (%s)." % ex)
    return out


def some(names):
    """a few parts by name, many by number: the page names each one further down."""
    return u" and ".join(names) if len(names) < 4 else u"the %d 2D parts" % len(names)


def summary(done, recipe, name):
    """(headline, [what to do next]) in plain words."""
    r = done["report"]
    b, cases, checked = r["break"], [c for c in r["cases"] if not c.get("skipped")], r.get("checked")
    bad = [c for c in cases if c.get("faults")]
    upload = u"Upload the report to the family page: %s" % done["file"] if done["file"] else u"Copy the whole report below."
    if b:
        stay = u"Nothing in the family was changed." if b["undone"] else u"The family was left half built. Close it without saving."
        return u"%s. Step %s of %s, %s: %s" % (u"The check stopped" if checked else u"Not built", b["step_number"], b["steps"], b["step"], b["error"]), [stay, upload]
    if [c for c in bad if checked and c["name"] == u"the open family"]:
        return u"The open family isn't as it was built.", [u"Put right what is named above, then click Build Family and check it again.", upload]
    if bad and checked and r.get("placed") and not [f for c in bad for f in c["faults"] if not f.startswith(tuple(p + u"/" for p in r["placed"]))]:
        return u"%s didn't follow at %d of %d test sizes." % (some(r["placed"]), len(bad), len(cases)), [
            u"Align each one to its two planes again, and close the padlock both times. The planes are named under What went wrong.",
            u"Then click Build Family and check it again. Don't save it before the check has passed.", upload]
    if bad:
        return u"It was built, but %d of %d test sizes went wrong." % (len(bad), len(cases)), [
            u"Close the family without saving.", upload]
    steps = [upload]
    if r.get("to_place") or r.get("to_link") or r.get("by_hand"):
        place = u"place %s" % some([p["part"] for p in r.get("to_place") or []])
        left = ([place] if r.get("to_place") else []) + [u"link %s inside %s" % (l["nested"], l["part"]) for l in r.get("to_link") or []] + [u"%s to %s" % (u", ".join(h["parts"]), h["parameter"]) for h in r.get("by_hand") or []]
        steps.insert(0, u"Do the step above. Save the family after the check has passed, not before.")
        steps[1:1] = [u"%s." % x["why"] for x in r["refused"] if x.get("why")]
        if r.get("to_place") and not checked:
            return u"Revit built the rest, and all %d test sizes passed. No script can %s, so you do that by hand." % (len(cases), place), steps
        return (u"Nothing was tested yet. Still to %s: %s." % (u"do" if r.get("to_place") or r.get("to_link") else u"tie", u"; ".join(left)) if checked else
                u"Revit built it, and all %d test sizes passed. One step is left for you." % len(cases)), steps
    if r["result"] != report.PASSED and not r.get("look"):
        steps.insert(0, u"Don't use it in a project yet.")
        steps[1:1] = [u"%s." % x["why"] for x in r["refused"] if x.get("why")] + in_a_project(recipe, name)
        return u"It was built and no test size went wrong, but %s." % (u" and ".join(left_open(r)) or u"not everything was checked"), steps
    look = u"Look at it%s." % (u" in the 3D view" if R.family_of(recipe, name)["kind"] == "3d" else u"")
    if checked:
        look = u"In Family Types, pick each type and look at it in the 3D view."
    steps[0:0] = [look] + in_a_project(recipe, name) + [u"Save it as %s.rfa" % name] if in_a_project(recipe, name) else [
        u"%s Then save it as %s.rfa" % (look, name)]
    if r.get("unused"):
        steps.insert(0, u"Take out what this family doesn't use: in the Project Browser, under Families, right-click %s and pick "
                        u"Delete." % u" and ".join(r["unused"]))
    ticks = sum(len(names) for _, names in report.to_tick(r))
    if ticks:
        steps.insert(0, u"Tick Lock beside the %s listed above." % (u"parameter" if ticks == 1 else u"%d parameters" % ticks))
    if r.get("look"):
        steps.insert(0, u"Look at the %s named above first. Go on only if every part followed." % (
            u"size" if len(r["look"]) == 1 else u"%d sizes" % len(r["look"])))
    if done["catalog"]:
        steps.insert(len(steps) - 1, u"Copy the type catalog into the same folder: %s" % done["catalog"])
    for f in after(recipe, name):
        steps.append(u"Next: open a new %s, load %s, and build %s." % (f["template"], u" and ".join(needs(f)), f["name"]))
    return u"%s, and all %d test sizes passed.%s" % (
        u"%s swaps its parts" % u" and ".join(p["name"] for p in R.swaps(R.family_of(recipe, name))) if checked else u"Revit built it", len(cases),
        u" At %d of them Revit had to be asked twice, so look at them first." % len(r["look"]) if r.get("look") else u""), steps


def in_a_project(recipe, name):
    """[step], when 2D parts lie in a side or front view. A solid round them can hide them in a project, and only a person sees that."""
    seen = [n["name"] for n in R.family_of(recipe, name).get("nested", []) if n.get("on") and [h for h in n["holds"] if h["axis"] == u"Z"]]
    if not seen:
        return []
    return [u"Before you save: load it into a new, empty project and place it on Level 1. Look at it in all four elevations, zoomed in, at Fine and "
            u"Hidden Line. If %s can't be seen, don't save the family. Send a picture with the report." % u" and ".join(seen)]


def left_open(r):
    out = []
    if r["refused"]:
        out.append(u"%d settings have to be made by hand (see the report)" % len(r["refused"]))
    bare = [c for c in r["cases"] if c.get("no_answers")]
    if bare:
        out.append(u"the formulas could not be checked at %d sizes" % len(bare))
    loose = [l for l in r["locks"] if l["held"] < l["tests"] or not l["tests"]]
    if loose:
        out.append(u"%d parts held to planes could not be checked" % len(loose))
    return out
