# -*- coding: utf-8 -*-
"""Lay two runs of the same family side by side and score them.

    python compare.py <report.json> <other.json> [--family <name>]

A run is a report (simulator or Revit) or the family page's predicted cases. What they are used for:
  report against prediction   does the build do what the recipe says
  Revit against simulator     does the simulator know Revit: every difference is a fault in the simulator
A number that only one side has counts as a difference. So does a case or a build step."""
import io
import json
import sys

LENGTH, ANGLE = 0.01, 0.001                          # mm and degrees, from the project's standards file


def load(path):
    with io.open(path, encoding="utf-8") as f:
        return json.load(f)


def headline(d):
    """how one run ended, in one line. A prediction has no ending."""
    if not d.get("format", "").startswith("dlg-report"):
        return "a prediction"
    b = d["break"]
    loose = [l["id"] for l in d.get("locks", []) if l["held"] < l["tests"] or not l["tests"]]
    return "%s, %d refused, %d test sizes with faults, %d locks not held%s" % (
        d["result"], len(d["refused"]), len([c for c in d["cases"] if c.get("faults")]), len(loose),
        ", broke at %s: %s" % (b["step"], b["error"]) if b else "")


def angles_of(d):
    """the numbers of a report that are angles, by name."""
    return d.get("angles", ())


def side(d, family=None):
    """(cases, log) of a report, or of a prediction {family: [cases]}."""
    if isinstance(d, dict) and d.get("format", "").startswith("dlg-report"):
        return d["cases"], d["log"]
    if isinstance(d, dict):
        d = d.get("families", d)
        d = d[family] if family else list(d.values())[0]
        d = d["cases"] if isinstance(d, dict) else d
    return d, None


def compare_cases(a, b, angles=()):
    """(rows that differ, how many numbers were compared). A row = (case, name, a's number, b's number)."""
    left, right = [dict((c["name"], c) for c in s) for s in (a, b)]
    out, count = [], 0
    for name in [c["name"] for c in a] + [c["name"] for c in b if c["name"] not in left]:
        if name not in left or name not in right:
            out.append((name, "the whole case", name in left, name in right))
            continue
        x, y = [s[name].get("numbers") or {} for s in (left, right)]
        if bool(left[name].get("skipped")) != bool(right[name].get("skipped")):
            out.append((name, "skipped", left[name].get("skipped"), right[name].get("skipped")))
        for key in sorted(set(x) | set(y)):
            count += 1
            near = ANGLE if key in angles else LENGTH
            if key not in x or key not in y or abs(x[key] - y[key]) > near:
                out.append((name, key, x.get(key), y.get(key)))
    return out, count


def compare_logs(a, b):
    """the build steps, one by one: the same things made, in the same order, with the same numbers. What the
    template held is left out: it isn't something the build made."""
    a, b = [[m for m in s if not m["what"].startswith("Template has ")] for s in (a, b)]
    out = []
    for i in range(max(len(a), len(b))):
        x, y = [s[i] if i < len(s) else None for s in (a, b)]
        if x is None or y is None:
            out.append((i + 1, "one side stops here", x and x["name"], y and y["name"]))
            continue
        if (x["what"], x["name"]) != (y["what"], y["name"]):
            out.append((i + 1, "a different step", "%s %s" % (x["what"], x["name"]), "%s %s" % (y["what"], y["name"])))
            continue
        for k in sorted(set(x["numbers"]) | set(y["numbers"])):
            v, w = x["numbers"].get(k), y["numbers"].get(k)
            if v is None or w is None or abs(v - w) > LENGTH:
                out.append((i + 1, "%s %s, %s" % (x["what"], x["name"], k), v, w))
    return out


def score(wrong, count):
    return 100.0 * (count - wrong) / count if count else 0.0


def main(args):
    family = None
    if "--family" in args:
        i = args.index("--family")
        family = args[i + 1]
        args = args[:i] + args[i + 2:]
    if len(args) != 2:
        return __doc__
    first, second = [load(p) for p in args]
    print("First:  %s\nSecond: %s" % (headline(first), headline(second)))
    (a, log_a), (b, log_b) = side(first, family), side(second, family)
    rows, count = compare_cases(a, b, set(angles_of(first)) | set(angles_of(second)))
    print("%d cases, %d numbers, %d different. Match: %.1f percent" % (len(a), count, len(rows), score(len(rows), count)))
    for case, name, x, y in rows[:60]:
        print("- %s, %s: %s against %s" % (case, name, x, y))
    if log_a is not None and log_b is not None:
        steps = compare_logs(log_a, log_b)
        print("%d build steps, %d different" % (max(len(log_a), len(log_b)), len(steps)))
        for n, what, x, y in steps[:60]:
            print("- step %d, %s: %s against %s" % (n, what, x, y))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
