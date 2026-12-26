# -*- coding: utf-8 -*-
"""What the Build Family button and the Dynamo script share around the engine: reading the file from the
family page, checking that it may be built, running it, saving the report, and saying what to do next.

The file from the page is a "build file" (format dlg-build/1): {"format", "recipe", "standards"}. It carries the
standards it was checked with, so there is one file to download. A plain recipe works too when a standards.json is given.
"""
import hashlib
import io
import json
import os
import time

import poche_family_recipe as R
import poche_family_report as report

BUILD_FILE = u"dlg-build/1"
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
            key = json.dumps([hit["recipe"], hit["standards"] is None], sort_keys=True)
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


def needs(family):
    """names of the families that must be loaded before this one is built."""
    return sorted(set(n["family"] for n in family.get("nested", [])))


def after(recipe, name):
    """the families of this recipe that nest this one."""
    return [f for f in recipe["families"] if name in needs(f)]


def file_name(r):
    return u"%s v%s %s %s" % (r["recipe"]["family"], r["recipe"]["version"], r["where"], r["when"].replace(u":", u""))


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


def run(doc, recipe, standards, name, folder, how, where=u"revit", code=None, listen=None, try_hollow=True,
        try_round=True, try_swap=True):
    """build one family in the open document, then save its report and type catalog in folder. code = code_id() of
    what runs, worked out from disk when it isn't given. listen: see poche_family_engine.build. try_hollow and
    try_round = the two trials in poche_family_settle, for a family with no nested parts. try_swap = the one in
    poche_family_swap, for a family with them.
    {"report", "text": path of the .txt, "file": path of the .json to upload, "catalog": path or None, "problems"}"""
    import poche_family_engine as engine
    import poche_family_settle as settle
    import poche_family_swap as swapping
    app, problems, family = doc.Application, [], R.family_of(recipe, name)
    versions = {"Revit": u"%s" % app.VersionNumber, "host": how, "code": code or code_on_disk()}
    when, tried, stop, not_tried = u"" + time.strftime("%Y-%m-%d %H:%M"), None, None, None
    say = Progress(folder, u"%s v%s in progress %s.txt" % (name, recipe["version"], time.strftime("%Y-%m-%d %H%M%S")))
    say(u"%s, recipe %s version %s, %s, code %s" % (name, recipe["id"], recipe["version"], how, versions["code"]))
    learned, undone = settle.ask(doc, say)           # first, in the empty family, so it never touches a built one
    if not undone:
        stop = u"The test questions could not be undone, so nothing was built."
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
    if try_swap and solid and needs(family) and not stop:
        try:                                         # only when a second family is loaded that could take the place
            rows, undone = swapping.swap(doc, recipe, standards, family, where, when, versions, listen, say)
        except Exception as ex:                      # it must not cost the real build
            rows, undone = [{"settles": swapping.SWAP, "asked": u"the trial itself", "expected": u"no error",
                             "answer": u"%s" % ex}], not doc.IsModifiable
        learned += rows
        if not rows:
            not_tried = swapping.why_not_tried(doc, family)
        if not undone:
            stop = u"The trial with a swapped part could not be undone, so nothing was built."
    say(u"building")
    r = engine.build(doc, recipe, standards, name, where, when, versions, listen, say=say, stop=stop)
    r["learned"], r["tried"], r["swap_not_tried"] = learned, tried, not_tried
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
    except (IOError, OSError) as ex:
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


def summary(done, recipe, name):
    """(headline, [what to do next]) in plain words."""
    r = done["report"]
    b, cases = r["break"], [c for c in r["cases"] if not c.get("skipped")]
    bad = [c for c in cases if c.get("faults")]
    upload = u"Upload the report to the family page: %s" % done["file"] if done["file"] else u"Copy the whole report below."
    if b:
        stay = u"Nothing in the family was changed." if b["undone"] else u"The family was left half built. Close it without saving."
        return u"Not built. Step %s of %s, %s: %s" % (b["step_number"], b["steps"], b["step"], b["error"]), [stay, upload]
    if bad:
        return u"It was built, but %d of %d test sizes went wrong." % (len(bad), len(cases)), [
            u"Close the family without saving.", upload]
    steps = [upload]
    if r["result"] != report.PASSED:
        steps.insert(0, u"Don't use it in a project yet.")
        steps[1:1] = [u"%s." % x["why"] for x in r["refused"] if x.get("why")]
        return u"It was built and no test size went wrong, but %s." % (u" and ".join(left_open(r)) or u"not everything was checked"), steps
    look = u"Look at it%s." % (u" in the 3D view" if R.family_of(recipe, name)["kind"] == "3d" else u"")
    if report.lock_lines(r):
        steps[:0] = [look, report.LOCK_HOW + u" Then nobody can change them by dragging.\n%s" % u"\n".join(
            u"     " + line for line in report.lock_lines(r)), u"Save it as %s.rfa" % name]
    else:
        steps.insert(0, u"%s Then save it as %s.rfa" % (look, name))
    if r.get("unused"):
        steps.insert(0, u"Take out what this family doesn't use: in the Project Browser, under Families, right-click %s and pick "
                        u"Delete." % u" and ".join(r["unused"]))
    if done["catalog"]:
        steps.insert(len(steps) - 1, u"Copy the type catalog into the same folder: %s" % done["catalog"])
    for f in after(recipe, name):
        steps.append(u"Next: open a new %s, load %s, and build %s." % (f["template"], u" and ".join(needs(f)), f["name"]))
    return u"Revit built it, and all %d test sizes passed." % len(cases), steps


def left_open(r):
    out = []
    if r["refused"]:
        out.append(u"%d settings have to be made by hand (see the report)" % len(r["refused"]))
    bare = [c for c in r["cases"] if c.get("no_answers")]
    if bare:
        out.append(u"the formulas could not be checked at %d sizes" % len(bare))
    loose = [l for l in r["locks"] if l["held"] < l["tests"] or not l["tests"]]
    if loose:
        out.append(u"%d locks could not be checked" % len(loose))
    return out
