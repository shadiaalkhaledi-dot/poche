# -*- coding: utf-8 -*-
"""The project's one list of everything that broke.

    python failures.py add <list.json> <report.json> --family "Name" [--test <broken script>] [--rule "..."]
    python failures.py show <list.json>          writes the readable .md beside it and prints the counts

The list holds family names, so it lives with the project files, never in GitHub."""
import io
import json
import os
import sys
import time

FOUND_IN = ("Revit", "simulator", "code check")
KINDS = ("script fault", "wrong call", "Revit refused it", "a size that breaks", "a formula")


def load(path):
    if not os.path.isfile(path):
        return []
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)["failures"]


def save(path, rows):
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps({"format": "dlg-failures/1", "failures": rows}, indent=1, ensure_ascii=False))
    with io.open(os.path.splitext(path)[0] + ".md", "w", encoding="utf-8") as f:
        f.write(as_markdown(rows))


def counts(rows):
    """the two numbers the family page shows."""
    return {"caught before Revit": len([r for r in rows if r["found_in"] != "Revit"]),
            "reached Revit": len([r for r in rows if r["found_in"] == "Revit"])}


def add(rows, report, family, test="", rule=""):
    """one row per thing that broke in a report, unless the same one is open already."""
    where = "Revit" if report["where"] == "revit" else "simulator"
    found = ([report["break"]] if report["break"] else []) + [r for r in report["refused"]]
    new = []
    for b in found:
        same = [r for r in rows if (r["family"], r["error"], r["call"], r["found_in"]) == (
            family, b["error"], b.get("call", ""), where) and r["state"] == "open"]
        if same:
            same[0]["times"] += 1
            continue
        new.append({"id": len(rows) + len(new) + 1, "date": report["when"][:10], "family": family, "found_in": where,
                    "step": b.get("step", ""), "call": b.get("call", ""), "error": b["error"], "kind": b.get("kind") or "refused",
                    "cause": b.get("why", ""), "fix": "", "rule": rule, "test": test, "state": "open", "times": 1,
                    "source": report["job"]})
    rows += new
    return new


def as_markdown(rows):
    c = counts(rows)
    out = [u"# Failure list", u"", u"Made from the list next to it by `failures.py`. Don't edit this copy.", u"",
           u"Caught before Revit: **%d**. Reached Revit: **%d**." % (c["caught before Revit"], c["reached Revit"]), u"",
           u"| No. | Date | Family | Found in | What broke | Why | Fix | Test | State |", u"|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        cells = [r["id"], r["date"], r["family"], r["found_in"], u"%s (%s)" % (r["error"], r["kind"]), r["cause"], r["fix"],
                 r["test"] or u"none yet", r["state"]]
        out.append(u"| " + u" | ".join((u"%s" % x).replace(u"|", u"/") for x in cells) + u" |")
    return u"\n".join(out) + u"\n"


def main(args):
    rows = load(args[1])
    if args[0] == "add":
        with io.open(args[2], encoding="utf-8") as f:
            report = json.load(f)
        more = dict(zip([a[2:] for a in args[3::2]], args[4::2]))
        for r in add(rows, report, more["family"], more.get("test", ""), more.get("rule", "")):
            print("Added %d: %s" % (r["id"], r["error"]))
    save(args[1], rows)
    print(", ".join("%s: %d" % kv for kv in sorted(counts(rows).items())))


if __name__ == "__main__":
    main(sys.argv[1:])
