# -*- coding: utf-8 -*-
"""Spelling of keynotes, in capitals too. Nothing leaves the computer.

    speller = open_speller(own_file)    our words, the building words, and the ones this person added
    speller.check(text)                 [(word as written, what it may be, or None)]
    speller.know(word)                  from now on this word is right

Canadian spelling: COLOUR, CENTRE and FIBRE, but ALUMINUM and GALVANIZED.
The word list comes from SCOWL, see poche_words/canadian-licence.txt.
"""
from __future__ import unicode_literals

import io
import os
import re

ABC = u"ABCDEFGHIJKLMNOPQRSTUVWXYZ"
# words that need no guess: other spellings, and slips seen in real notes
PAIRS = dict(x.split(u">") for x in (
    u"COLOR>COLOUR COLORS>COLOURS COLORED>COLOURED CENTER>CENTRE CENTERS>CENTRES CENTERED>CENTRED CENTERLINE>CENTRELINE "
    u"FIBER>FIBRE FIBERS>FIBRES FIBERGLASS>FIBREGLASS GRAY>GREY MOLD>MOULD MOLDING>MOULDING MOLDINGS>MOULDINGS "
    u"LABELED>LABELLED VAPOR>VAPOUR LOUVER>LOUVRE LOUVERS>LOUVRES ALUMINIUM>ALUMINUM GALVANISED>GALVANIZED ANODISED>ANODIZED "
    u"EMERENCY>EMERGENCY REFVER>REFER EXISITNG>EXISTING EXSITING>EXISTING RECIEVE>RECEIVE SEPERATE>SEPARATE "
    u"MEMBRAIN>MEMBRANE INSULTATION>INSULATION CONTINOUS>CONTINUOUS GYPSYM>GYPSUM TEH>THE ADN>AND WTIH>WITH FO>OF").split())


def _read(path):
    try:
        with io.open(path, encoding="utf-8") as f:
            return f.read().upper().split()
    except (IOError, OSError, ValueError):
        return []


def open_speller(own_file=None):
    """None when the word list isn't there, so notes are never all marked wrong."""
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "poche_words")
    words = _read(os.path.join(folder, "canadian.txt"))
    return Speller(words, _read(os.path.join(folder, "building.txt")), own_file) if words else None


def one_slip(word):
    """what this word can become with one letter less, more, swapped or changed. The likeliest slips come first."""
    cuts = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    out = [a + b[1] + b[0] + b[2:] for a, b in cuts if len(b) > 1]
    out += [a + b[1:] for a, b in cuts if b]
    out += [a + c + b for a, b in cuts for c in ABC]
    return out + [a + c + b[1:] for a, b in cuts if b for c in ABC]


class Speller(object):
    def __init__(self, words, building=(), own_file=None):
        self.words, self.near, self.own_file = set(words), set(building), own_file
        self.own = set(_read(own_file)) if own_file else set()
        self.used, self._checked, self._guessed = {}, {}, {}

    def learn(self, texts):
        """the notes of this project: a word they use often is the likelier guess."""
        for t in texts:
            for w in re.findall(u"[A-Z]{4,}", t.upper()):
                self.used[w] = self.used.get(w, 0) + 1

    def right(self, word):
        return (word in self.words or word in self.near or word in self.own) and word not in PAIRS or word in self.own

    def check(self, text):
        if text not in self._checked:
            found, seen = [], set()
            plain = re.sub(u"[^\\s,;:()/\\[\\]\"-]*[0-9][^\\s,;:()/\\[\\]\"-]*", u" ", text)    # GL3, 19MM and TL-4 are no words
            plain = re.sub(u"\\b(?:[A-Za-z]\\.)+[A-Za-z]?\\b", u" ", plain)                   # O.C. and U.N.O.
            plain = re.sub(u"(?i)['\\u2019]S\\b", u"", plain)
            for w in re.findall(u"[A-Za-z]+(?:['\\u2019][A-Za-z]+)?", plain):
                up = w.upper()
                if up in seen:
                    continue
                seen.add(up)
                if not self._fine(up):
                    guess = self.guess(up)
                    if len(up) > 4 or guess and re.search(u"[AEIOUY]", up):          # four letters may be a short form: say so only with a guess
                        found.append((w, guess if w == up or not guess else guess.lower() if w.islower() else guess.capitalize()))
            self._checked[text] = found
        return self._checked[text]

    def _fine(self, word):
        if self.right(word) or u"'" in word or u"\u2019" in word:
            return True
        return len(word) < 4 and word not in PAIRS                                   # ACM, HSS and other short forms

    def guess(self, word):
        """the word this most likely should be, or None."""
        if word in PAIRS:
            return PAIRS[word]
        if word not in self._guessed:
            best = {}
            for i, w in enumerate(one_slip(word)):
                if len(w) > 2 and w not in best and self.right(w):
                    best[w] = (-min(self.used.get(w, 0), 9), w not in self.near, w[0] != word[0], i)
            if not best and len(word) > 5:                                           # two slips, among the words of the trade
                pool = self.near.union(w for w in self.used if self.right(w))
                for w in pool:
                    if abs(len(w) - len(word)) < 3 and w[0] == word[0] and _slips(w, word) == 2:
                        best[w] = (-min(self.used.get(w, 0), 9), 0, 0, w)
            if best:
                self._guessed[word] = min(best, key=lambda w: best[w])
            else:
                two = [word[:i] + u" " + word[i:] for i in range(4, len(word) - 3)
                       if self.right(word[:i]) and self.right(word[i:])]
                self._guessed[word] = two[0] if two else None
        return self._guessed[word]

    def know(self, word):
        """keeps the word, in a small file on this computer."""
        self.own.add(word.upper())
        self._checked, self._guessed = {}, {}
        if self.own_file:
            if not os.path.isdir(os.path.dirname(self.own_file)):
                os.makedirs(os.path.dirname(self.own_file))
            with io.open(self.own_file, "w", encoding="utf-8") as f:
                f.write(u"\n".join(sorted(self.own)) + u"\n")


def _slips(a, b):
    """how many letters apart, a swap counted as one."""
    rows = [list(range(len(b) + 1))]
    for i in range(1, len(a) + 1):
        now = [i]
        for j in range(1, len(b) + 1):
            n = min(rows[-1][j] + 1, now[j - 1] + 1, rows[-1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                n = min(n, rows[-2][j - 2] + 1)
            now.append(n)
        rows.append(now)
    return rows[-1][-1]
