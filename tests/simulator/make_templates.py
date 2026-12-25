# -*- coding: utf-8 -*-
"""Turn template reports (MAT_01) into templates.json, what a new family starts with.

    python make_templates.py <out.json> <report.txt> [<report.txt> ...]

The reports hold office template content, so neither they nor the result go into GitHub."""
import io
import json
import sys

BUILTIN = {"Generic Models": "OST_GenericModel", "Detail Items": "OST_DetailComponents"}


def pen(text):
    return int(text) if text.isdigit() else None


def read(path):
    out, part = {"subcategories": [], "line_patterns": [], "fill_patterns": [], "filled_region_types": []}, ""
    with io.open(path, encoding="utf-8-sig") as f:
        for line in f.read().splitlines():
            row = line.split("\t")
            if line.startswith("## "):
                part = line[3:].split("\t")[0]
            elif row[0] == "Family category":
                out["category"] = row[1]
            elif part == "OBJECT STYLES - MODEL" and row[0] == out["category"] and len(row) > 5:
                pens = (pen(row[2]), pen(row[3]))
                if row[1] == "-":
                    out["pens"] = pens
                else:
                    out["subcategories"].append({"name": row[1], "pens": pens, "pattern": row[5],
                                                 "color": [int(c) for c in row[4].split("-")]})
            elif row[0] == "LINE PATTERN":
                out["line_patterns"].append(row[1])
            elif row[0] == "FILL PATTERN":
                out["fill_patterns"].append({"name": row[1], "solid": "solid" in row[2:],
                                             "target": "Model" if "model" in " ".join(row[2:]).lower() else "Drafting"})
            elif part == "FILLED REGION TYPES" and len(row) > 5 and row[0] != "Type":
                out["filled_region_types"].append(row[0])
    out["builtin"] = BUILTIN[out["category"]]
    out["flat"] = out["category"] == "Detail Items"
    return out


if __name__ == "__main__":
    made = dict((t["category"], t) for t in map(read, sys.argv[2:]))
    with io.open(sys.argv[1], "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps(made, indent=1, sort_keys=True))
    for name, t in sorted(made.items()):
        print("%s: %d subcategories, %d line patterns, %d fill patterns, %d filled region types" % (
            name, len(t["subcategories"]), len(t["line_patterns"]), len(t["fill_patterns"]), len(t["filled_region_types"])))
