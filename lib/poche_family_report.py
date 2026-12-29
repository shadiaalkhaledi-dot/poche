# -*- coding: utf-8 -*-
"""One report for a family build, the same in the Revit simulator and in Revit.

make_report() gives a plain dictionary (format dlg-report/1), as_text() the readable version and
save() writes both. Nothing in here touches Revit, so it runs in IronPython 2.7 and in Python 3.
"""
import io
import json
import os

FORMAT = u"dlg-report/1"
STEPS = [u"template and category", u"family type", u"parameters", u"reference planes", u"dimensions and labels",
         u"subcategories", u"solids", u"locks", u"nested parts and links", u"visibility and detail levels",
         u"formulas", u"types", u"tests"]
TEMPLATE = u"Template has "                          # log lines that say what was there, not what was made
KINDS = [u"script fault", u"wrong call", u"Revit refused it", u"a size that breaks", u"a formula"]

THICKER = u"whether a family in a wall follows a thicker wall"
BROKE, FAILED, INCOMPLETE, CLEAN, PASSED = (u"BROKE", u"FAIL", u"INCOMPLETE", u"NO DIFFERENCE EXPECTED", u"PASS")


def text_of(value):
    return u"%s" % (value,)


def classify(kind_of_error, error, call=u"", namespace=u""):
    """which of the five kinds of fault this is."""
    words, call = text_of(error).lower(), text_of(call)
    if call.endswith(u"SetFormula") or u"formula" in words:
        return u"a formula"
    if (u"no method matches" in words or u"cannot be read" in words or u"has no attribute" in words
            or u"expected " in words and u", got " in words or u"overload" in words or u"takes exactly" in words):
        return u"wrong call"
    if u"too small" in words or u"tolerance" in words or u"must stay above zero" in words or kind_of_error == "SizeError":
        return u"a size that breaks"
    if text_of(namespace).startswith(u"Autodesk"):
        return u"Revit refused it"
    return u"script fault"


def make_break(step, error, error_type=u"", kind=None, call=u"", item=u"", lines=(), made=(), undone=True, why=u"",
               namespace=u"", words=u""):
    """what the report says about the thing that stopped the build. error = its first line, words = all of it."""
    made = [m for m in made if not text_of(m.get("what")).startswith(TEMPLATE)]
    return {"step": step, "step_number": STEPS.index(step) + 1 if step in STEPS else None, "steps": len(STEPS),
            "call": call, "item": item, "lines": list(lines), "error": text_of(error), "error_type": error_type,
            "kind": kind or classify(error_type, error, call, namespace), "why": why,
            "made": [{"step": m.get("step"), "what": m.get("what"), "name": m.get("name") or u""} for m in made],
            "undone": undone, "words": words or text_of(error)}


def make_report(where, job, when, versions, broke=None, refused=(), log=(), cases=(), not_known=(), sure=None,
                recipe=None, output=(), locks=(), unproven=(), by_hand=(), late=(), to_place=(), to_link=()):
    """where = "simulator" or "revit". cases = [{"name", "numbers", "faults"}], and "skipped" with the reason for a
    case left out on purpose. locks = one line per lock over all cases: {"id", "plane", "held_by", "tests", "held",
    "worst"}. unproven = Revit calls the simulator leans on that no Revit report has shown yet. by_hand = parts that a person
    still has to tie to a family type parameter, see hand_step. to_place = 2D parts that only a person can place, see place_step. to_link = links that only a
    person can make, see link_step. late = sizes that were right only when Revit was asked twice.
    When that is all that keeps a run from passing, they are in "look" too, and a person looks at them. The result is worked out here, so neither side can call a
    run better than it was."""
    left = list(by_hand) + list(to_place) + list(to_link)
    faults, look = [c for c in cases if c.get("faults")], [l for l in late if l.get("kept")]
    if broke:
        result = BROKE
    elif faults:
        result = FAILED
    elif where != "revit":
        result = INCOMPLETE if not_known or left or look else CLEAN      # the simulator never says PASS
    else:
        whole = cases and not refused and not left and not [c for c in cases if c.get("no_answers")] and not [l for l in locks if l["held"] < l["tests"] or not l["tests"]]
        result = PASSED if whole and not look else INCOMPLETE
        look = look if whole else []
    return {"format": FORMAT, "where": where, "job": job, "when": when, "versions": dict(versions), "recipe": recipe,
            "result": result, "break": broke, "refused": list(refused), "log": list(log), "cases": list(cases),
            "locks": list(locks), "not_known": list(not_known), "sure": sure or {}, "unproven": list(unproven),
            "output": [text_of(o) for o in output], "by_hand": list(by_hand), "to_place": list(to_place), "to_link": list(to_link),
            "late": list(late), "look": look if result == INCOMPLETE and not left else []}


def typed(l, which=u"value"):
    """what a person types for a size of "late", such as "Plate Height 160 mm". which = "usual" for the way back."""
    out = []
    for s in l.get("sizes") or []:
        v = s[which]
        if s["kind"] == u"yesno":
            out.append(u"%s %s" % (s["parameter"], u"ticked" if v else u"not ticked"))
        elif v is not None:
            out.append(u"%s %s%s" % (s["parameter"], (u"%.3f" % v).rstrip(u"0").rstrip(u"."),
                                     {u"length": u" mm", u"angle": u"\u00b0"}.get(s["kind"], u"")))
    return u", ".join(out)


def look_step(r):
    """[(title, lines)] of the sizes a person looks at before the family is saved."""
    late = r.get("look") or []
    if not late:
        return []
    lines = [u"Click Create > Family Types and move the window aside, so you see the 3D view."]
    for l in late:
        fixed = [s["parameter"] for s in l["sizes"] if s["fixed"]]
        lines.append(u"Pick the type %s%s, then click Apply. Look whether every part follows.%s%s" % (
            l["type"], u" and set " + typed(l) if l["sizes"] else u"", u" Then set it back: %s." % typed(l, u"usual") if l["sizes"] else u"",
            u" %s has a fixed size as its formula. Clear it first, and put it back after." % u" and ".join(fixed) if fixed else u""))
    return [(u"Look at %s before you save" % (u"one size" if len(late) == 1 else u"%d sizes" % len(late)), lines + [
        u"If a part stays behind, close the family without saving, and say which one."])]


def place_step(r):
    """[(title, lines)] for the 2D parts that Revit lets no script place."""
    parts = r.get("to_place") or []
    if not parts:
        return []
    one, first = len(parts) == 1, parts[0]
    same = [p for p in parts if (p["family"], p["type"], p["view"], p["on"]) == (first["family"], first["type"], first["view"], first["on"])] == parts
    one_view = [p for p in parts if p["view"] == first["view"]] == parts
    show = lambda p: u"open the view %s from the Project Browser. At the bottom of the view, set the detail level to Fine." % p["view"]
    begin = lambda p: ([] if one_view else [show(p)]) + [
        u"click %s > Detail Component and pick %s, type %s." % (u"Annotate" if p["on"] else u"Create", p["family"], p["type"])] + ([
        u"on the ribbon pick Place on Work Plane. On the bar under it, see that Placement Plane is %s." % p["on"]] if p["on"] else [])
    lines = [show(first)[0].upper() + show(first)[1:]] if one_view else []
    lines += [] if not same else [l[0].upper() + l[1:] for l in begin(first)]
    for p in parts:
        if not same:
            lines += [u"%s: %s" % (p["part"], l) for l in begin(p)]
        lines.append(u"%s: click near where %s cross." % (p["part"], u" and ".join(h["plane"] for h in p["holds"])))
        lines += [u"%s: click Modify > Align, then the plane %s, then the %s of the part. Click the open padlock to close it." % (
            p["part"], h["plane"], h["by"]) for h in p["holds"]]
        if p.get("detail"):
            lines.append(u"%s: in its Properties, next to Visibility/Graphics Overrides, click Edit and tick only %s." % (p["part"], u" and ".join(p["detail"])))
        if p.get("visible"):
            lines.append(u"%s: in its Properties, click the small box beside Visible and pick %s." % (p["part"], p["visible"]))
    if first["on"]:
        lines.append(u"Select %s and see that Draw in Foreground is ticked in Properties." % (u"it" if one else u"all %d" % len(parts)))
    lines.append(u"Click Build Family again and pick Check. Poch\u00e9 then checks every size before you save.")
    return [(u"Place %s by hand" % (parts[0]["part"] if one else u"%d 2D parts" % len(parts)), lines)]


def link_step(r):
    """[(title, lines)] for the sizes inside placed parts that Revit lets no script link."""
    links = r.get("to_link") or []
    if not links:
        return []
    lines = []
    for part in sorted(set(l["part"] for l in links)):
        mine = [l for l in links if l["part"] == part]
        lines.append(u"Select %s. In Properties, click the small box at the right end of the row %s, pick %s and click OK.%s" % (
            part, mine[0]["nested"], mine[0]["host"], u"".join(u" Then the same for %s: pick %s." % (l["nested"], l["host"]) for l in mine[1:])))
    lines.append(u"Click Build Family again and pick Check. Poch\u00e9 then checks every size before you save.")
    return [(u"Link %s by hand" % (u"one size" if len(links) == 1 else u"%d sizes" % len(links)), lines)]


def hand_step(r):
    """[(title, lines)] of what only a person can do: tie the placed parts to the parameter that swaps them."""
    out = []
    for h in r.get("by_hand") or []:
        n = len(h["parts"])
        them, these = (u"it", u"the") if n == 1 else (u"them", u"these %d together: the" % n)
        out.append((u"Tie the %s to %s (1 step)" % (u"part" if n == 1 else u"%d parts" % n, h["parameter"]), [
            u"Select %s placed %s (%s)." % (these, u" and ".join(h["families"]), u", ".join(h["parts"])),
            u"On the Options Bar, just under the ribbon, open the Label list and pick %s. Some versions of Revit have Label on the "
            u"ribbon instead.%s" % (h["parameter"], u"" if n == 1 else u" If it is grey, select one part and do them one at a time."),
            u"Click Build Family again and pick Check. Poch\u00e9 then checks %s before you save." % them]))
    return out


def template_lines(r):
    """what the open template holds. Only worth reading when the build stopped before it had made anything of its own."""
    b = r["break"]
    if not b or (b["step_number"] or 0) > STEPS.index(u"reference planes") + 1:
        return []
    found = [m for m in r["log"] if text_of(m["what"]).startswith(TEMPLATE)]
    return [u"", u"WHAT THE OPEN TEMPLATE HAS"] + [u"- %s: %s%s" % (
        m["what"][len(TEMPLATE):], m["name"], u"".join(u", %s %s" % (k, v) for k, v in sorted(m["numbers"].items())))
        for m in found] if found else []


def count_made(made):
    order, seen = [], {}
    for m in made:
        what = m["what"] or u"thing"
        if what not in seen:
            order.append(what)
        seen[what] = seen.get(what, 0) + 1
    return u", ".join(u"%d %s" % (seen[w], w) for w in order)


LOCK_HOW = u"In this family, click Create > Family Types. Tick the box in the Lock column beside each of these, then click OK. Leave the others open."
NONE_TO_LOCK = u"Nothing to lock in Family Types: every size here starts at a plane that stays put."
NOT_YET = u"Don't tick Lock beside any parameter yet. This family isn't ready."


def to_tick(r):
    """[(group, names)] of the parameters whose Lock box in Family Types is ticked by hand. Only after every test passed, or
    when a look at a few sizes is all that is left."""
    return [(g["group"], g["names"]) for g in r.get("to_lock") or []] if r["result"] == PASSED or r.get("look") else []


def none_to_tick(r):
    """True for a family that is ready and has no such parameter."""
    return not r.get("to_lock") and (r["result"] == PASSED or bool(r.get("look")))


def as_text(r):
    """the report in plain words, the break first."""
    return u"\n".join(all_lines(r)) + u"\n"


def sections(r):
    """[(title, lines)] of the same report, for a page that shows them one by one."""
    out = [(u"About this build", [])]
    lines = all_lines(r)
    for i, line in enumerate(lines):
        if not line:
            continue
        if i and not lines[i - 1]:
            head = line.split(u":")[0]               # what comes after it is a count or names, and stays as it is
            out.append((head.capitalize().replace(u"revit", u"Revit") + line[len(head):], []))
        else:
            out[-1][1].append(line)
    return out[1:] + out[:1]


def all_lines(r):
    """every line of the report. An empty one stands before each title."""
    out = [u"%s: %s%s" % (r["job"], r["result"], u" (the open family was checked, nothing was built)" if r.get("checked") else u""),
           u"%s, %s" % (u"Revit simulator" if r["where"] == "simulator" else u"Revit", r["when"]),
           u"Versions: " + u", ".join(u"%s %s" % (k, v) for k, v in sorted(r["versions"].items()))]
    if r["recipe"]:
        out.append(u"Recipe: %s version %s, family %s" % (r["recipe"].get("id"), r["recipe"].get("version"),
                                                           r["recipe"].get("family")))
    if r.get("standards") and r["standards"]["written"] != r["standards"]["built"]:
        out.append(u"Written for standards version %(written)s, built with version %(built)s" % r["standards"])
    for title, lines in place_step(r) + link_step(r) + hand_step(r) + look_step(r):
        out += [u"", title.upper()] + [u"%d. %s" % (i + 1, line) for i, line in enumerate(lines)]
    b = r["break"]
    if to_tick(r):
        out += [u"", u"PARAMETERS TO LOCK IN FAMILY TYPES, BEFORE YOU SAVE (%d)" % sum(len(names) for _, names in to_tick(r)),
                LOCK_HOW] + [u"- %s: %s" % (g, u", ".join(names)) for g, names in to_tick(r)]
    elif r.get("to_lock") and r["where"] == u"revit":
        out.append(NOT_YET)
    elif none_to_tick(r):
        out.append(NONE_TO_LOCK)
    if b:
        out += [u"", u"WHERE IT BROKE"]
        out.append(u"Step %s of %s, %s" % (b["step_number"], b["steps"], b["step"]) if b["step_number"] else u"Before step 1")
        if b["call"] or b["item"]:
            out.append(u"Doing: " + u", ".join(x for x in (b["call"], b["item"]) if x))
        if b["lines"]:
            out.append(u"Script lines: " + u", ".join(text_of(n) for n in b["lines"]))
        out.append(u"Error: " + b["error"])
        if b.get("words") and b["words"] != b["error"]:
            out.append(u"In full: " + b["words"])
        if b["why"]:
            out.append(u"Why: " + b["why"])
        out.append(u"Kind of fault: " + b["kind"])
        out.append(u"Made before it broke: " + (count_made(b["made"]) or u"nothing"))
        out += template_lines(r)
        out.append(u"Everything was undone. The family was not changed." if b["undone"] else
                   u"NOT undone. Close the family without saving.")
    if r.get("plane_types"):
        left = [p for p in r["plane_types"] if p["read"] != p["wanted"]]
        out += [u"", u"TYPES OF THE REFERENCE PLANES: %d, not set: %d" % (len(r["plane_types"]), len(left))]
        out += [u"- %s: %s" % (t, u", ".join(p["plane"] for p in r["plane_types"] if p["wanted"] == t and p not in left))
                for t in sorted(set(p["wanted"] for p in r["plane_types"] if p not in left))]
        for t, said in sorted(set((p["wanted"], p["read"]) for p in left)):
            out.append(u"- Not set to %s: %s. Revit said: %s" % (t, u", ".join(p["plane"] for p in left if (p["wanted"], p["read"]) == (t, said)), said))
        if left:
            out.append(u"- No size depends on it. By hand: select the planes and pick their Subcategory in Properties.")
    if r.get("choices"):
        out += [u"", u"FAMILY TYPE PARAMETERS, READ BACK FROM EVERY TYPE"]
        out += [u"- %s in %s: %s%s" % (c["parameter"], c["type"], c["now"] or u"nothing", u"" if c["now"] == c["wanted"] else
                                       u". It should be %s" % c["wanted"]) for c in r["choices"]]
    if r["refused"]:
        out += [u"", u"REFUSED, BUT THE SCRIPT CARRIED ON (%d)" % len(r["refused"])]
        for x in r["refused"]:
            doing = u", ".join(w for w in (x.get("call"), x.get("item")) if w)
            out.append(u"- %sline %s, %s: %s%s" % (u"%s, " % x["step"] if x.get("item") else u"", x.get("line"), doing,
                                                   x.get("words") or x.get("error"), u" (%s)" % x["why"] if x.get("why") else u""))
    if r.get("revit_said"):
        out += [u"", u"WHAT REVIT SAID WHEN IT KEPT THE CHANGES (%d)" % len(r["revit_said"])]
        out += [u"- %s: %s" % (u"ERROR" if m["error"] else u"warning", m["text"]) for m in r["revit_said"]]
    if r["cases"]:
        bad = [c for c in r["cases"] if c.get("faults")]
        left_out = len([c for c in r["cases"] if c.get("skipped")])
        out += [u"", u"TEST SIZES: %d, with faults: %d%s" % (len(r["cases"]) - left_out, len(bad), u". %d more skipped" % left_out if left_out else u"")]
        took = [c["seconds"] for c in r["cases"] if c.get("seconds") is not None]
        if took:
            out.append(u"Each size took %.1f seconds on average, %.1f at most." % (sum(took) / len(took), max(took)))
        for c in bad:
            out.append(u"- " + c["name"])
            out += [u"    " + text_of(f) for f in c["faults"][:8]]
            if len(c["faults"]) > 8:
                out.append(u"    and %d more, all in the .json file" % (len(c["faults"]) - 8))
        for c in r["cases"]:
            if c.get("skipped"):
                out.append(u"- SKIPPED %s: %s" % (c["name"], c["skipped"]))
        bare = [c["name"] for c in r["cases"] if c.get("no_answers")]
        if bare:
            out.append(u"- FORMULAS NOT CHECKED at %d sizes, because Revit gave no answers to compare with: %s" % (
                len(bare), u", ".join(bare[:8]) + (u" and more" if len(bare) > 8 else u"")))
    if r["locks"]:
        out += [u"", u"PARTS HELD TO PLANES (%d)" % len(r["locks"])]
        for l in r["locks"]:
            moved = l.get("moved")
            out.append(u"- %s to %s: %s in %d of %d tests%s%s" % (
                l["id"], l["plane"], u"held" if l["held"] == l["tests"] else u"NOT HELD", l["held"], l["tests"],
                u"" if moved is None else u", it had to move in %d" % moved if moved else u", it never has to move",
                u"" if l["held"] == l["tests"] else u", worst %.3f mm" % l["worst"] if l["worst"] > 0.01 else
                u", the rest could not be measured"))
    if r.get("outlines"):
        out += [u"", u"OUTLINES OF THE FILLS, AS REVIT NAMES THEM"] + [u"- " + line for line in r["outlines"]]
    if r.get("without"):
        out += [u"", u"LOCKS REVIT DIDN'T TAKE, AND THE RECIPE CAN DO WITHOUT (%d)" % len(r["without"]),
                u"The tests still measured where these parts are."]
        out += [u"- %s: %s" % (l["id"], l["why"]) for l in r["without"]]
    if r.get("late"):
        out += [u"", u"CAME RIGHT ONLY WHEN REVIT WAS ASKED TWICE (%d)" % len(r["late"])]
        out += [u"- %s%s. First: %s%s" % (l["name"], u" (%s)" % typed(l) if typed(l) else u"", l["first"], u"" if "kept" not in l else
                                          u" It wasn't tested again after Revit kept the family." if l.get("untested") else
                                          u" It was late again after Revit kept the family." if l["kept"] else
                                          u" After Revit kept the family it was right at once.") for l in r["late"]]
    if r.get("dropped"):
        d = dict({"of": r["dropped"]["sizes"]}, **r["dropped"])      # engine 8 didn't write "of"
        bad = [c for c in r["cases"] if c["name"] == u"after Revit kept the changes" and c.get("faults")]
        out += [u"", u"AFTER REVIT KEPT THE FAMILY", u"- %s sizes were tested again. %s" % (
            u"All %d" % d["sizes"] if d["sizes"] == d["of"] else u"%d of %d" % (d["sizes"], d["of"]), u"Something changed, see the test sizes." if bad else u"The result was the same.")]
        if d["locks"]:
            out.append(u"- Revit took out %d of the locks that hold parts to planes: %s" % (len(d["locks"]), u", ".join(d["locks"])))
            judged = len(d["locks"]) - len(d["not judged"])
            if judged and not [c for c in r["cases"] if c.get("faults")]:
                out.append(u"- %d of them had to move in the tests, and their parts still did. So something else still holds them." % judged)
        if d.get("doubles"):
            out.append(u"- Revit took out %d locks that it had twice. The other one is still there: %s" % (len(d["doubles"]), u", ".join(d["doubles"])))
        if d["not judged"]:
            out.append(u"- NOT JUDGED, because their planes never move in the tests: " + u", ".join(d["not judged"]))
    if r.get("unused"):
        out += [u"", u"LOADED BUT NOT USED, take out before you save: %s" % u", ".join(r["unused"])]
    if r.get("found_hidden"):
        out += [u"", u"MEASURED ONLY WHEN HIDDEN SHAPES WERE ASKED FOR: %s" % u", ".join(r["found_hidden"])]
    if r.get("shared"):
        out += [u"", u"OFFICE SHARED PARAMETERS (%d)" % len(r["shared"])]
        out += [u"- %s: %s" % (s["name"], u", ".join(s["different"]) or u"read back by its id, and the same as the recipe says")
                for s in r["shared"]]
    odd = [f for f in r.get("formulas") or [] if not f["determined"] or not f["text"]]
    if odd:
        out += [u"", u"FORMULAS THAT REVIT GIVES BACK DIFFERENTLY"]
        out += [u"- %s, %s: text '%s', determined by formula: %s, value %s%s" % (
            f["name"], f["when"], f["text"], u"yes" if f["determined"] else u"no", f["value"],
            u". It could not be read: " + f["unread"] if f.get("unread") else u"") for f in odd]
    if r.get("learned"):
        out += [u"", u"WHAT REVIT ANSWERED"]
        for q in r["learned"]:
            same = u"" if q["expected"] is None else u" (as expected)" if q["answer"] == q["expected"] else u" (expected %s)" % q["expected"]
            out.append(u"- %s: %s%s" % (q["asked"], q["answer"], same))
    if r.get("swap_not_tried"):
        out += [u"", u"THE TRIAL THAT SWAPS A NESTED PART", u"- " + r["swap_not_tried"]]
    if r.get("tried"):
        t = r["tried"]
        out += [u"", u"TRIED FIRST AND UNDONE", u"- %s %s." % (t["question"], t["answer"].rstrip(u"."))]
        out += [u"    " + line for line in as_text(t["report"]).splitlines()] if t["report"] and not t["worked"] else []
    if r["not_known"]:
        out += [u"", u"NOT KNOWN YET (%d)" % len(r["not_known"])]
        for n in r["not_known"]:
            out.append(u"- %s%s" % (n["what"], u". " + n["settle"] if n.get("settle") else u""))
    if r["sure"]:
        out += [u"", u"Revit calls used, by how sure we are: " + u", ".join(
            u"%s %d" % (k, r["sure"][k]) for k in (u"revit", u"reference", u"seen", u"assumed") if r["sure"].get(k))]
    if r["unproven"]:
        out += [u"", u"NOT PROVEN IN REVIT YET", u"This run leans on: " + u", ".join(r["unproven"])]
    if r["output"]:
        out += [u"", u"WHAT THE SCRIPT SAID"] + r["output"]
    return out


def as_json(data, indent=1):
    """text for a file. IronPython 2.7 can't write a letter such as \u00e9 or \u00b0 the usual way, as an escape, so they stay letters."""
    return u"" + json.dumps(data, indent=indent, sort_keys=True, ensure_ascii=False)


def save(r, folder, name):
    """write <name>.json and <name>.txt. Returns the path of the readable one."""
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(os.path.join(folder, name + u".json"), "w", encoding="utf-8") as f:
        f.write(as_json(r))
    path = os.path.join(folder, name + u".txt")
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(as_text(r))
    return path
