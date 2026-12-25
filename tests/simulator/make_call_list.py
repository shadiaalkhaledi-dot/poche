# -*- coding: utf-8 -*-
"""Layer 1, step 1: turn the revit-api-2025 reference files into one list of calls.

    python make_call_list.py <folder with the reference .md files> <output .json>

The reference has a regular layout: "[CLASS] Name" or "[ENUM] Name", a "Full Name:" line, then
CONSTRUCTORS / PROPERTIES / METHODS / Values blocks. A member sits at 4 spaces, its details at 6.

The reference, and the list made from it, are Autodesk's text: they stay out of GitHub.
"""
from __future__ import print_function
import hashlib
import io
import json
import os
import re
import sys

HEAD = re.compile(r"^\[(ABSTRACT CLASS|CLASS|ENUM|INTERFACE|STRUCT)\] (.+?)\s*$")
BLOCK = re.compile(r"^  (CONSTRUCTORS|PROPERTIES|METHODS|EVENTS|Values):\s*$")
VALUE = re.compile(r"^    - (\S+) = (-?\d+)\s*$")
THROWS = re.compile(r"^      Throws (\w+): ?(.*)$")
INDEX_ROW = re.compile(r"^\| (\S+) \| (\w+) \| \[([\w.-]+\.md)\]")


def split_args(text):
    """split "IDictionary<string, int> a, out UV b" on the commas outside < >."""
    out, depth, cur = [], 0, ""
    for ch in text:
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur)
    return [a.strip() for a in out]


def one_arg(text):
    mod = ""
    for word in ("out ", "ref ", "params "):
        if text.startswith(word):
            mod, text = word.strip(), text[len(word):]
    text = text.split(" = ")[0]
    kind, name = text.rsplit(" ", 1)
    return [kind, name, mod] if mod else [kind, name]


def signature(line):
    """"static void Foo(View v)" -> (is static, "void", "Foo", [["View", "v"]])"""
    line = line.strip()
    static = line.startswith("static ")
    if static:
        line = line[7:]
    head, args = line.split("(", 1)
    args = args.rsplit(")", 1)[0]
    ret, name = head.rsplit(" ", 1)
    return static, ret, name, [one_arg(a) for a in split_args(args)]


def read_file(path, label, types, problems):
    cur = block = member = None
    with io.open(path, encoding="utf-8-sig") as f:
        for number, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            m = HEAD.match(line)
            if m:
                cur = {"kind": m.group(1).split()[-1].lower(), "name": m.group(2), "file": label, "base": "",
                       "ctors": [], "props": {}, "methods": {}, "values": {}}
                if m.group(1).startswith("ABSTRACT"):
                    cur["abstract"] = True
                block = member = None
                continue
            if cur is None:
                continue
            if line.startswith("Full Name: "):
                types[line[11:].strip()] = cur
                continue
            if line.startswith("Inherits: "):
                cur["base"] = line[10:].strip()
                continue
            if line.startswith("Implements: "):
                cur["implements"] = split_args(line[12:].strip())
                continue
            m = BLOCK.match(line)
            if m:
                block, member = m.group(1), None
                continue
            m = VALUE.match(line)
            if m and block == "Values":
                cur["values"][m.group(1)] = int(m.group(2))
                continue
            m = THROWS.match(line)
            if m and member is not None:
                member.setdefault("throws", []).append([m.group(1), m.group(2)])
                continue
            if not line.startswith("    ") or line.startswith("     ") or block in (None, "Values", "EVENTS"):
                continue
            try:
                if block == "PROPERTIES":
                    head, access = line.strip().split("{", 1)
                    static = head.startswith("static ")
                    kind, name = (head[7:] if static else head).strip().rsplit(" ", 1)
                    member = {"type": kind, "get": "get;" in access, "set": "set;" in access}
                    if static:
                        member["static"] = True
                    cur["props"].setdefault(name, []).append(member)
                else:
                    static, ret, name, args = signature(line)
                    member = {"args": args}
                    if block == "CONSTRUCTORS":
                        cur["ctors"].append(member)
                    else:
                        member["returns"] = ret
                        if static:
                            member["static"] = True
                        cur["methods"].setdefault(name, []).append(member)
            except ValueError:
                member = None
                problems.append("%s line %d not understood: %s" % (label, number, line.strip()[:100]))


def make(folder):
    types, problems, files, names_only = {}, [], {}, {}
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".md") or name in ("SKILL.md", "INDEX-UI.md"):
            continue
        path = os.path.join(folder, name)
        with open(path, "rb") as f:
            files[name] = hashlib.sha256(f.read()).hexdigest()[:12]
        if name == "INDEX.md":
            with io.open(path, encoding="utf-8-sig") as f:
                for line in f:
                    m = INDEX_ROW.match(line)
                    if m:
                        names_only.setdefault(m.group(1), m.group(3))
            continue
        read_file(path, name, types, problems)
    have = set(t["name"] for t in types.values())
    return {"about": "Calls in the Revit 2025 API, made from the revit-api-2025 reference by make_call_list.py",
            "files": files, "types": types, "problems": problems,
            "names_only": dict((n, f) for n, f in names_only.items() if n not in have)}


if __name__ == "__main__":
    data = make(sys.argv[1])
    text = json.dumps(data, sort_keys=True, separators=(",", ":"))
    with io.open(sys.argv[2], "w", encoding="utf-8") as out:
        out.write(u"" + text)
    calls = sum(len(v) for t in data["types"].values() for v in t["methods"].values())
    print("%d types, %d methods, %d fixed lists, %d type names without details, %d lines not understood" % (
        len(data["types"]), calls, sum(1 for t in data["types"].values() if t["kind"] == "enum"),
        len(data["names_only"]), len(data["problems"])))
    for p in data["problems"][:20]:
        print("  " + p)
