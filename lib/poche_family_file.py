# -*- coding: utf-8 -*-
"""Reads a saved family file (.rfa) without opening it in Revit: its preview picture, its types, and their values.

A Revit file is a compound file, the container that old Word files use too. Two streams in it are plain: RevitPreview4.0
holds a PNG, and PartAtom holds the types with their values as XML. Only those two are read, nothing is ever written, and
no Revit call is made, so it can't load a family.

    read(path) -> {"picture": bytes or None, "title", "category", "updated", "types": [{"name", "values": {parameter: text}}]}
                  or None when it isn't a family file

What is left out of the XML by Revit: parameters without a value and materials. The names are written as XML names, so
"Fin Width" comes back as "Fin_Width": look a value up with value().
"""
import io
import re
import struct
import xml.etree.ElementTree as ET

MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
PNG, PNG_END = b"\x89PNG\r\n\x1a\n", b"IEND\xaeB`\x82"
PICTURE, ATOM = u"RevitPreview4.0", u"PartAtom"
LAST = 0xFFFFFFFA                                    # sector numbers from here up are marks, not places
BIGGEST = 20000000                                   # bytes of one stream. A preview is far smaller


class Compound(object):
    """the streams of a compound file, by name. f = the file, open for reading bytes."""
    def __init__(self, f):
        self.f = f
        head = f.read(512)
        if len(head) < 512 or head[:8] != MAGIC:
            raise ValueError("not a compound file")
        self.size, self.small = [2 ** n for n in struct.unpack("<HH", head[30:34])]
        if self.size not in (512, 4096) or self.small != 64:
            raise ValueError("not a compound file we know")
        first, _, self.cutoff, small_fat, _, more = struct.unpack("<IIIIII", head[48:72])
        table, seen = list(struct.unpack("<109I", head[76:512])), set()
        while more < LAST:                           # a big file lists the rest of its table in sectors of their own
            if more in seen:
                raise ValueError("the table goes round")
            seen.add(more)
            block = self.numbers(self.sector(more))
            table, more = table + block[:-1], block[-1]
        self.fat = []
        for n in table:
            if n < LAST:
                self.fat += self.numbers(self.sector(n))
        entries, self.at, root = self.chain(first), {}, None
        for i in range(0, len(entries) - 127, 128):
            e = entries[i:i + 128]
            length, kind = struct.unpack("<HB", e[64:67])
            start, size = struct.unpack("<II", e[116:124])
            if kind == 5:
                root = (start, size)
            elif kind == 2:
                self.at.setdefault(e[:max(length - 2, 0)].decode("utf-16-le"), (start, size))
        if root is None:
            raise ValueError("no root")
        self.root, self.small_fat = root, self.numbers(self.chain(small_fat)) if small_fat < LAST else []

    def numbers(self, block):
        return list(struct.unpack("<%dI" % (len(block) // 4), block[:len(block) // 4 * 4]))

    def sector(self, n):
        self.f.seek((n + 1) * self.size)
        block = self.f.read(self.size)
        if not block:
            raise ValueError("the file ends too soon")
        return block + b"\0" * (self.size - len(block))      # the last one of a file may be short

    def chain(self, n, enough=None):
        """the sectors that follow each other from n, up to the size that is wanted."""
        out, got, seen = [], 0, set()
        while n < LAST and (enough is None or got < enough):
            if n in seen or n >= len(self.fat):
                raise ValueError("the chain is broken")
            seen.add(n)
            out.append(self.sector(n))
            got, n = got + len(out[-1]), self.fat[n]
        return b"".join(out)

    def stream(self, name):
        """the bytes of a stream, or None."""
        if name not in self.at:
            return None
        n, size = self.at[name]
        if size > BIGGEST:
            return None
        if size >= self.cutoff:
            return self.chain(n, size)[:size]
        box, out, seen = self.chain(self.root[0], self.root[1]), [], set()      # short streams share one
        while n < LAST:
            if n in seen or n >= len(self.small_fat):
                raise ValueError("the chain is broken")
            seen.add(n)
            out.append(box[n * self.small:(n + 1) * self.small])
            n = self.small_fat[n]
        return b"".join(out)[:size]


def picture_in(block):
    """the PNG in the preview stream, which has a few bytes of Revit's own in front."""
    start = block.find(PNG) if block else -1
    end = block.find(PNG_END, start) if start >= 0 else -1
    return block[start:end + len(PNG_END)] if end >= 0 else None


def plain(tag):
    return tag.split("}")[-1]


def atom_in(block):
    """the title, category, date and types in the PartAtom stream."""
    out = {"title": None, "category": None, "updated": None, "types": []}
    if not block:
        return out
    start, end = block.find(b"<entry"), block.rfind(b"</entry>")
    if start < 0 or end < 0:
        return out
    try:                                             # as bytes, so Python 2 and 3 read the accents the same way
        top = ET.fromstring(b'<?xml version="1.0" encoding="UTF-8"?>' + block[start:end + 8])
    except Exception:                                # IronPython raises a .NET error here, not ParseError
        return out
    for e in top:
        name = plain(e.tag)
        if name in ("title", "updated"):
            out[name] = e.text
        elif name == "category":
            both = dict((plain(x.tag), x.text) for x in e)
            if both.get("scheme") == "adsk:revit:grouping":
                out["category"] = both.get("term")
        elif name == "family":
            for part in [x for x in e if plain(x.tag) == "part"]:
                kept = {"name": None, "values": {}}
                for x in part:
                    if plain(x.tag) == "title":
                        kept["name"] = x.text
                    elif x.text and x.text.strip():
                        kept["values"][x.get("displayName") or plain(x.tag)] = x.text.strip()
                out["types"].append(kept)
    return out


def bare(name):
    return re.sub(r"[^a-z0-9]", u"", name.lower())


def value(family, name):
    """what the first type that has this parameter says for it, or None."""
    for t in family["types"]:
        for k in t["values"]:
            if bare(k) == bare(name):
                return t["values"][k]
    return None


def read(path):
    try:
        with io.open(path, "rb") as f:
            c = Compound(f)
            picture, atom = c.stream(PICTURE), c.stream(ATOM)
    except (EnvironmentError, ValueError, struct.error):
        return None
    if picture is None and atom is None:
        return None
    return dict(atom_in(atom), picture=picture_in(picture))
