# -*- coding: utf-8 -*-
"""Poché naming system: pure Python, testable without Revit.

A project's system (stored in the model by poche_store) looks like:
{
  "poche_system": 1,
  "pattern": "{CODE} {KIND} - {ITEM}",
  "pad": 3,
  "stage_parameter": "Stage",
  "codes": [ {"code": "CPBS", "name": "Centralized PBS",
              "stages": ["CENTRALIZED PBS"], "keywords": ["CENTRALIZED", "CPBS"]}, ... ],
  "fallback_code": "CPBS",
  "kinds": [ {"kind": "PCN", "match": "PCN"}, {"kind": "SI", "match": "SI"} ],
  "default_kind": "ISS"
}
suggest_name(system, revision_description, stage_counts) -> (name, notes)
"""
import re
import json

DEFAULT_KINDS = [
    {u"kind": u"PCN", u"match": u"PCN"},
    {u"kind": u"SI", u"match": u"SI"},
    {u"kind": u"IFT", u"match": u"IFT|ISSUED FOR TENDER|TENDER", u"numbered": False},
    {u"kind": u"BID", u"match": u"BID", u"numbered": False},
    {u"kind": u"IFC", u"match": u"IFC|CONFORMANCE", u"numbered": False},
    {u"kind": u"RECORD", u"match": u"RECORD", u"numbered": False},
]
ACRONYMS = set(u"IFC PCN SI CD BP AV FP ER PBS NPS CATSA FIDS GIDS ACM HVAC MEP ACC DD SD CA RFI ASI WT".split())


def _u(t):
    if t is None:
        return u""
    try:
        return unicode(t)  # noqa: F821
    except NameError:
        return str(t)


def tidy(text):
    """Collapse spaces/underscores, Title Case words written in CAPS, keep acronyms and codes."""
    text = _u(text).replace(u"_", u" ")
    text = re.sub(r"\s+", u" ", text).strip(u" -")
    text = re.sub(r"\s+-\s*|\s*-\s+", u" - ", text)   # spaced dashes only; AV-5 stays AV-5
    words = []
    for w in text.split(u" "):
        core = re.sub(r"[^A-Za-z]", u"", w)
        if (w.isupper() and core and core.upper() not in ACRONYMS
                and not re.search(r"\d", w) and len(core) > 2):
            w = w[0] + w[1:].lower() if w[0].isalpha() else w[0] + w[1:2].upper() + w[2:].lower()
        words.append(w)
    return u" ".join(words)


def _kw_regex(kw):
    return re.compile(r"(?<![A-Za-z0-9])" + kw + r"(?![A-Za-z0-9])", re.I)


def resolve_code(system, description, stage_counts):
    """Keyword in the description wins; otherwise the most common sheet Stage."""
    for c in system.get("codes", []):
        for kw in c.get("keywords", []):
            if _kw_regex(kw).search(description or u""):
                return c, u"keyword '%s'" % kw
    for stage, _n in sorted(stage_counts.items(), key=lambda kv: -kv[1]):
        st = _u(stage).strip().upper()
        for c in system.get("codes", []):
            for pat in c.get("stages", []):
                pat = pat.strip().upper()
                if st == pat or (pat.endswith(u"*") and st.startswith(pat[:-1])):
                    return c, u"sheets' %s '%s'" % (system.get("stage_parameter", u"Stage"), stage)
    fb = system.get("fallback_code")
    for c in system.get("codes", []):
        if c.get("code") == fb:
            return c, u"fallback"
    return None, u"no code"


def suggest_parts(system, description, stage_counts=None):
    """(prefix, item, notes): prefix is "CODE KIND" (empty with no system)."""
    name, notes = suggest_name(system, description, stage_counts)
    if not system:
        return u"", name, notes
    if u" - " in name:
        pre, item = name.split(u" - ", 1)
        return pre.strip(), item.strip(), notes
    return name, u"", notes


def join_name(prefix, item, description=u""):
    """The final set name from the three fields in Create from Revision."""
    parts = [x.strip() for x in (prefix, item) if x and x.strip()]
    name = u" - ".join(parts)
    if description and description.strip():
        name = (name + u" " + description.strip()) if name else description.strip()
    return re.sub(r"\s+", u" ", name).strip()


def suggest_name(system, description, stage_counts=None):
    stage_counts = stage_counts or {}
    desc = _u(description).strip()
    notes = []
    if not system:
        return re.sub(r"\s+", u" ", desc).strip(), [u"no naming system for this project: plain description"]
    code, why = resolve_code(system, desc, stage_counts)
    notes.append(u"code %s (%s)" % (code["code"] if code else u"-", why))

    item = desc
    # strip the code's own keywords out of the item text
    if code and not code.get("keep_keywords"):
        for kw in code.get("keywords", []):
            item = _kw_regex(kw).sub(u" ", item)
    kind = system.get("default_kind", u"ISS")
    pad = int(system.get("pad", 3))
    for k in system.get("kinds", []):
        if not k.get("numbered", True):
            # a word kind (BID, IFC, REC): the word decides the kind, the rest is the item
            rx = re.compile(r"(?<![A-Za-z0-9])(?:" + k["match"] + r")(?![A-Za-z0-9])", re.I)
            m = rx.search(item)
            if m:
                kind = k["kind"]
                rest = re.sub(r"\(\s*\)", u" ", rx.sub(u" ", item))
                meaningful = [w for w in re.findall(r"[A-Za-z0-9]+", rest)
                              if w.lower() not in (u"issued", u"for", u"the", u"and", u"of", u"to")]
                item = tidy(rest) if meaningful else tidy(item)
                notes.append(u"kind %s from '%s'" % (kind, m.group(0).strip()))
                break
            continue
        m = re.search(r"(?<![A-Za-z0-9])" + k["match"] + r"[\s_\-#]*(\d+(?:\.\d+)?)", item, re.I)
        if m:
            kind = k["kind"]
            num = m.group(1)
            if u"." in num:
                whole, frac = num.split(u".", 1)
                num = (whole.zfill(pad) if len(whole) < pad and whole.isdigit() and pad and int(whole) >= 10 else whole) + u"." + frac
            else:
                num = num.zfill(pad)
            rest = (item[:m.start()] + u" " + item[m.end():])
            rest = tidy(rest)
            item = (num + u" " + rest).strip() if rest else num
            notes.append(u"kind %s from '%s'" % (kind, m.group(0).strip()))
            break
    else:
        item = tidy(item)
        notes.append(u"kind %s (default)" % kind)

    name = system.get("pattern", u"{CODE} {KIND} - {ITEM}").format(
        CODE=code["code"] if code else u"", KIND=kind, ITEM=item).strip()
    name = re.sub(r"\s+", u" ", name).strip(u" -")
    return name, notes


# ---- suggest a system from a model's Stage values -------------------------------
def _abbrev(text):
    text = _u(text).strip()
    last = re.split(r"\s+-\s+", text)[-1]
    words = re.findall(r"[A-Za-z0-9]+", last)
    if not words:
        return u"GEN"
    if len(words) == 1:
        return words[0][:5].upper()
    parts = []
    for w in words:
        if w.isdigit():
            parts.append(w.lstrip(u"0") or w)
        elif len(w) <= 4 and w.isupper():
            parts.append(w)          # an acronym already: PBS, NPS, AV
        else:
            parts.append(w[0].upper())
    return u"".join(parts)[:6] or u"GEN"


def suggest_system(stage_counts, stage_parameter=u"Stage"):
    codes, used = [], set()
    for stage, _n in sorted(stage_counts.items(), key=lambda kv: -kv[1]):
        if not stage or stage.strip().upper() in (u"NOT USED", u"<NONE>", u"NONE"):
            continue
        ab = _abbrev(stage)
        base, i = ab, 2
        while ab in used:
            ab = u"%s%d" % (base, i)
            i += 1
        used.add(ab)
        codes.append({u"code": ab, u"name": tidy(stage), u"stages": [stage], u"keywords": []})
    return {
        u"poche_system": 1, u"pattern": u"{CODE} {KIND} - {ITEM}", u"pad": 3,
        u"stage_parameter": stage_parameter, u"codes": codes,
        u"fallback_code": codes[0][u"code"] if codes else u"",
        u"kinds": DEFAULT_KINDS,
        u"default_kind": u"ISS",
    }


def dumps(system):
    return json.dumps(system, indent=1, ensure_ascii=False, sort_keys=False)


def loads(text):
    s = json.loads(text)
    if not isinstance(s, dict) or u"codes" not in s:
        raise ValueError(u"not a Poché naming system")
    return s


# ---- system <-> Excel: codes and kinds in one table ------------------------------
SYSTEM_HEADERS = [u"type", u"label", u"name", u"matches (; separated)", u"keywords (; separated)", u"numbered"]
TYPE_CHOICES = [u"code", u"kind", u"default kind"]


def system_rows(system):
    rows = []
    for c in system.get(u"codes", []):
        rows.append([u"code", c.get(u"code", u""), c.get(u"name", u""), u"; ".join(c.get(u"stages", [])),
                     u"; ".join(c.get(u"keywords", [])), u""])
    for k in system.get(u"kinds", []):
        rows.append([u"kind", k.get(u"kind", u""), u"", u"; ".join(k.get(u"match", u"").split(u"|")), u"",
                     u"yes" if k.get(u"numbered", True) else u"no"])
    rows.append([u"default kind", system.get(u"default_kind", u"ISS"), u"used when no kind matches", u"", u"", u""])
    return rows


def system_from_rows(rows, base=None):
    system = dict(base or suggest_system({}))
    split = lambda t: [x.strip() for x in _u(t).split(u";") if x.strip()]
    codes, kinds = [], []
    old_codes = dict((c.get(u"code"), c) for c in (base or {}).get(u"codes", []))
    for r in rows:
        r = [(_u(x)) for x in (list(r) + [u""] * 6)]
        typ, label = r[0].strip().lower(), r[1].strip().upper()
        if not label:
            continue
        if typ == u"code":
            c = {u"code": label, u"name": r[2].strip(), u"stages": split(r[3]), u"keywords": split(r[4])}
            if old_codes.get(label, {}).get(u"keep_keywords"):
                c[u"keep_keywords"] = True
            codes.append(c)
        elif typ == u"kind":
            kinds.append({u"kind": label, u"match": u"|".join(split(r[3])) or label,
                          u"numbered": r[5].strip().lower() not in (u"no", u"n", u"false", u"0")})
        elif typ.startswith(u"default"):
            system[u"default_kind"] = label
    if codes:
        system[u"codes"] = codes
    if kinds:
        system[u"kinds"] = kinds
    if system.get(u"codes") and system.get(u"fallback_code") not in [c[u"code"] for c in system[u"codes"]]:
        system[u"fallback_code"] = system[u"codes"][0][u"code"]
    return system


# ---- learn a system from organized names (after Organize applies a plan) --------
_NAME_RX = re.compile(r"^\s*([A-Z0-9]{1,8})\s+([A-Z]{2,10})\s+-\s+\S")


def learn_system(names_with_stages, base=None, stage_parameter=u"Stage"):
    """names_with_stages: [(final set name, {stage: sheet count})].
    Codes and kinds are read from names shaped like  CODE KIND - ITEM ;
    each code gets the Stage values its sets' sheets mostly carry.
    Known kinds keep their matching rules; new kinds match their own label.
    Returns (system, learned_count)."""
    system = dict(base or suggest_system({}, stage_parameter))
    codes = dict((c[u"code"], dict(c)) for c in system.get(u"codes", []))
    kinds = [dict(k) for k in (system.get(u"kinds") or DEFAULT_KINDS)]
    known_kinds = set(k[u"kind"] for k in kinds)
    stage_votes = {}
    learned = 0
    for name, stages in names_with_stages:
        m = _NAME_RX.match(_u(name))
        if not m:
            continue
        code, kind = m.group(1), m.group(2)
        learned += 1
        votes = stage_votes.setdefault(code, {})
        for st, n in (stages or {}).items():
            if st and st.strip().upper() not in (u"NOT USED", u"<NONE>"):
                votes[st] = votes.get(st, 0) + n
        if kind not in known_kinds and kind != system.get(u"default_kind", u"ISS"):
            kinds.append({u"kind": kind, u"match": kind, u"numbered": False})
            known_kinds.add(kind)
    for code, votes in stage_votes.items():
        c = codes.get(code) or {u"code": code, u"name": code, u"stages": [], u"keywords": []}
        firsts = set(re.split(r"\s+-\s+", st)[0].strip().upper() for st in votes)
        if not c.get(u"stages") and len(votes) >= 3 and len(firsts) == 1:
            # many stages sharing a first part (ZONE - WT10A, ZONE - WT16C...): learn a wildcard
            c[u"stages"] = [list(firsts)[0] + u" - *"]
        elif not c.get(u"stages") and votes:
            top = max(votes.values())
            # stages carrying at least a quarter of the top stage's sheets
            c[u"stages"] = [st for st, n in sorted(votes.items(), key=lambda kv: -kv[1]) if n * 4 >= top]
        codes[code] = c
    # a stage claimed by two codes stays with the code that has more sheets on it
    owner = {}
    for code, votes in stage_votes.items():
        for st, n in votes.items():
            if st not in owner or n > owner[st][1]:
                owner[st] = (code, n)
    for c in codes.values():
        c[u"stages"] = [st for st in c.get(u"stages", [])
                        if st.endswith(u"*") or owner.get(st, (c[u"code"],))[0] == c[u"code"]]
    system[u"codes"] = sorted(codes.values(), key=lambda c: -sum(stage_votes.get(c[u"code"], {}).values()))
    system[u"kinds"] = kinds
    if system[u"codes"] and system.get(u"fallback_code") not in [c[u"code"] for c in system[u"codes"]]:
        system[u"fallback_code"] = system[u"codes"][0][u"code"]
    return system, learned
