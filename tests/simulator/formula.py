# -*- coding: utf-8 -*-
"""Revit family formulas, worked out the way Revit 2025 does it.

What is accepted and refused was read from a real Revit 2025 run (FRM_02, 2026-12-24); the whole
report is a test (tests/test_simulator.py). Anything that run did not cover raises NotKnown
instead of guessing.

Values are in Revit's own units: feet and radians. Each number carries its unit powers
(length, angle), so length * length is an area and length + number is refused.

This is the Python twin of the page's formula module. Both must pass the same cases.
"""
import math

INVALID = u"It is an invalid formula string."
FAILED = u"Formula setting failed."
FUNCTIONS = ("sin", "cos", "tan", "asin", "acos", "atan", "exp", "log", "sqrt", "abs", "if", "or", "and", "not",
             "pi", "round", "roundup", "rounddown", "ln")
# the two lists exactly as Revit 2025 gives them (FRM_02)
REVIT_FUNCTIONS = ["sin", "cos", "tan", "asin", "acos", "atan", "exp", "log", "sqrt", "abs", "if", "or", "and", "not",
                   "text_file_lookup_obsoleted", "pi", "ConduitSize_Lookup_obsoleted", "round", "roundup",
                   "rounddown", "size_lookup", "ln"]
REVIT_OPERATORS = ["+", "-", "*", "/", "^", "=", ">", "<"]
NAME_REFUSED = u"\\:{}[]|;<>?`~"          # Revit won't make a parameter with these in its name
NAME_NEEDS_BRACKETS = u"-/*+^()=,"         # Revit makes it, but a formula reads it only inside [ ]

MM = 1.0 / 304.8
UNITS = (("mm", MM, (1, 0)), ("cm", 10 * MM, (1, 0)), ("m", 1000 * MM, (1, 0)),
         ("rad", 1.0, (0, 1)), (u"\u00b0", math.pi / 180.0, (0, 1)),
         ('"', 25.4 * MM, (1, 0)), ("'", 304.8 * MM, (1, 0)))
UNIT_OF = {"length": (1, 0), "angle": (0, 1), "number": (0, 0), "integer": (0, 0), "area": (2, 0), "volume": (3, 0)}


class FormulaError(Exception):
    """Revit refuses this. str() is Revit's own message, .why is the plain reason."""

    def __init__(self, message, why):
        Exception.__init__(self, message)
        self.why = why


class NotKnown(BaseException):
    """No reference text and no Revit run shows what happens here. It is not an Exception on
    purpose: a script's own "except Exception" must not swallow it and carry on as if Revit
    had refused."""

    def __init__(self, what, settle=""):
        BaseException.__init__(self, what)
        self.what, self.settle = what, settle


def bad(why):
    return FormulaError(INVALID, why)


# ------------------------------------------------------------------ reading a formula
def tokens(text, names):
    """[(kind, value)]. Names are matched first, longest first, capitals exact."""
    usable = sorted((n for n in names if n and not any(c in n for c in NAME_NEEDS_BRACKETS)
                     and n.lower() not in FUNCTIONS), key=len, reverse=True)
    out, i, k_foot = [], 0, False
    while i < len(text):
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if not ch.isdigit() and ch != ".":
            k_foot = False
        if ch == "[":
            end = text.find("]", i)
            if end < 0:
                raise bad("a [ has no matching ]")
            name = text[i + 1:end]
            if name not in names:
                raise bad("no parameter is called '%s'" % name)
            out.append(("name", name))
            i = end + 1
            continue
        hit = None
        for name in usable:
            if text.startswith(name, i):
                after = text[i + len(name):i + len(name) + 1]
                if not (after.isalnum() and name[-1].isalnum()):
                    hit = name
                    break
        if hit:
            out.append(("name", hit))
            i += len(hit)
            continue
        if ch.isdigit() or (ch == "." and text[i + 1:i + 2].isdigit()):
            j = i
            while j < len(text) and (text[j].isdigit() or text[j] == "."):
                j += 1
            try:
                value = float(text[i:j])
            except ValueError:
                raise bad("'%s' is not a number" % text[i:j])
            k = j
            while k < len(text) and text[k] == " ":
                k += 1
            unit = (0, 0)
            for mark, factor, powers in UNITS:
                if text.startswith(mark, k) and not (mark.isalpha() and text[k + len(mark):k + len(mark) + 1].isalnum()):
                    value, unit, j = value * factor, powers, k + len(mark)
                    break
            feet = out[-1] if out and k_foot else None
            if feet and mark == '"' and unit == (1, 0):       # 2' 6" is one size
                out[-1] = ("number", (feet[1][0] + value, unit))
            else:
                out.append(("number", (value, unit)))
            k_foot = unit == (1, 0) and mark == "'"
            i = j
            continue
        if ch == '"':
            end = text.find('"', i + 1)
            if end < 0:
                raise bad("a text has no closing quote")
            out.append(("text", text[i + 1:end]))
            i = end + 1
            continue
        if ch in "+-*/^=<>(),":
            if ch in "<>" and text[i + 1:i + 2] == "=":
                raise bad("Revit has no %s=. Write not(A %s B)" % (ch, ">" if ch == "<" else "<"))
            out.append(("sign", ch))
            i += 1
            continue
        if ch.isalpha() or ch == "_":
            j = i
            while j < len(text) and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word = text[i:j]
            if word.lower() in FUNCTIONS:
                out.append(("function", word.lower()))
                i = j
                continue
            if word in REVIT_FUNCTIONS:
                raise NotKnown("the function " + word)
            raise bad("'%s' is not a parameter or a function" % word)
        raise bad("the sign %s can't be used here" % ch)
    return out


class Reader(object):
    """formula text -> a small tree: ("name", x), ("number", v, unit), ("call", f, [args]), ("+", a, b) ..."""

    def __init__(self, text, names):
        self.t, self.i = tokens(text, names), 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self, sign):
        if self.peek() != ("sign", sign):
            raise bad("a %s is missing" % sign)
        self.i += 1

    def tree(self):
        if not self.t:
            raise bad("the formula is empty")
        out = self.compare()
        if self.i != len(self.t):
            raise bad("'%s' was not expected there" % (self.peek()[1],))
        return out

    def compare(self):
        a = self.sum()
        if self.peek() in (("sign", "="), ("sign", "<"), ("sign", ">")):
            op = self.peek()[1]
            self.i += 1
            a = (op, a, self.sum())
        return a

    def sum(self):
        a = self.product()
        while self.peek() in (("sign", "+"), ("sign", "-")):
            op = self.peek()[1]
            self.i += 1
            a = (op, a, self.product())
        return a

    def product(self):
        a = self.signed()
        while self.peek() in (("sign", "*"), ("sign", "/")):
            op = self.peek()[1]
            self.i += 1
            a = (op, a, self.signed())
        return a

    def signed(self):
        if self.peek() == ("sign", "-"):
            self.i += 1
            a = self.signed()
            if a[0] == "^":
                raise NotKnown("a minus in front of a power, such as -X ^ 2", "Write 0 - (X ^ 2) or (0 - X) ^ 2")
            return ("neg", a)
        return self.power()

    def power(self):
        a = self.single()
        if self.peek() == ("sign", "^"):
            self.i += 1
            a = ("^", a, self.signed())
            if a[2][0] == "^":
                raise NotKnown("two powers in a row, such as X ^ 2 ^ 2", "Put brackets around one of them")
        return a

    def single(self):
        kind, value = self.peek()
        self.i += 1
        if kind == "number":
            return ("number", value[0], value[1])
        if kind in ("name", "text"):
            return (kind, value)
        if (kind, value) == ("sign", "("):
            a = self.compare()
            self.take(")")
            return a
        if kind == "function":
            if self.peek() != ("sign", "("):
                raise bad("%s needs brackets after it" % value)
            self.i += 1
            args = []
            if self.peek() != ("sign", ")"):
                args.append(self.compare())
                while self.peek() == ("sign", ","):
                    self.i += 1
                    args.append(self.compare())
            self.take(")")
            many = value in ("and", "or")
            want = 0 if value == "pi" else 3 if value == "if" else 1
            if (many and len(args) < 2) or (not many and len(args) != want):
                raise bad("%s( ) takes %s, not %d" % (value, "two or more things" if many else want, len(args)))
            return ("call", value, args)
        raise bad("the formula stops too early" if kind is None else "'%s' was not expected there" % value)


def reads(tree):
    """names of every parameter a formula reads."""
    if tree[0] == "name":
        return set([tree[1]])
    out = set()
    for part in (tree[2] if tree[0] == "call" else tree[1:]):
        if isinstance(part, tuple) and part and isinstance(part[0], (str, type(u""))):
            out |= reads(part)
    return out


# ------------------------------------------------------------------ kinds and units, before any value
def kind_of(tree, kinds):
    """"yesno", "text", or the unit powers of the answer. Refuses what Revit refuses."""
    op = tree[0]
    if op == "number":
        return tree[2]
    if op == "text":
        return "text"
    if op == "name":
        k = kinds[tree[1]]
        if k in ("yesno", "text"):
            return k
        if k not in UNIT_OF:
            raise NotKnown("a formula that reads a %s parameter" % k)
        return UNIT_OF[k]
    if op == "neg":
        return number_kind(tree[1], kinds)
    if op in "+-":
        a, b = number_kind(tree[1], kinds), number_kind(tree[2], kinds)
        if a != b:
            unit_guess(tree[1], a, tree[2], b)
            raise bad("%s joins two different kinds of size" % op)
        return a
    if op in "*/":
        a, b = number_kind(tree[1], kinds), number_kind(tree[2], kinds)
        s = 1 if op == "*" else -1
        return (a[0] + s * b[0], a[1] + s * b[1])
    if op == "^":
        a, b = number_kind(tree[1], kinds), number_kind(tree[2], kinds)
        if b != (0, 0):
            raise bad("a power must be a plain number")
        if a == (0, 0):
            return a
        if tree[2][0] != "number":
            raise NotKnown("a size raised to a power that isn't typed as a number")
        n = tree[2][1]
        return (a[0] * n, a[1] * n)
    if op in "=<>":
        a, b = kind_of(tree[1], kinds), kind_of(tree[2], kinds)
        if a == "yesno" or b == "yesno":
            raise bad("two yes/no values can't be compared")
        if a == "text" or b == "text":
            raise NotKnown("comparing text")
        if a != b:
            unit_guess(tree[1], a, tree[2], b)
            raise bad("%s compares two different kinds of size" % op)
        return "yesno"
    f, args = tree[1], tree[2]
    if f == "pi":
        return (0, 0)
    if f in ("and", "or", "not"):
        for a in args:
            if kind_of(a, kinds) != "yesno":
                raise bad("%s( ) takes yes/no tests only" % f)
        return "yesno"
    if f == "if":
        if kind_of(args[0], kinds) != "yesno":
            raise bad("the first part of if( ) must be a yes/no test")
        if any(a[0] == "name" and kinds[a[1]] == "material" for a in args[1:]):
            raise bad("if( ) can't choose a material")      # Autodesk's help
        a, b = kind_of(args[1], kinds), kind_of(args[2], kinds)
        if a != b:
            raise bad("the two answers of if( ) are different kinds")
        return a
    a = number_kind(args[0], kinds)
    if f in ("sin", "cos", "tan"):
        if a == (0, 0):
            raise NotKnown("%s( ) of a plain number instead of an angle" % f)
        if a != (0, 1):
            raise bad("%s( ) takes an angle" % f)
        return (0, 0)
    if f == "abs":
        return a
    if f == "sqrt":
        return (a[0] / 2.0, a[1] / 2.0)
    if a != (0, 0):
        raise bad("%s( ) takes a plain number. Divide by the step first, such as %s(X / 1 mm) * 1 mm" % (f, f))
    return (0, 1) if f in ("asin", "acos", "atan") else (0, 0)


def typed(tree):
    """only typed numbers, no parameter."""
    return not reads(tree)


def unit_guess(one, a, two, b):
    """Autodesk's help says Revit guesses the unit of a bare number. Nobody has seen how."""
    if (a == (0, 0) and typed(one)) or (b == (0, 0) and typed(two)):
        raise NotKnown("a number without a unit next to a size", "Type the unit, such as 100 mm")


def number_kind(tree, kinds):
    k = kind_of(tree, kinds)
    if k in ("yesno", "text"):
        raise bad("a %s can't be used in maths" % ("yes/no" if k == "yesno" else "text"))
    return k


# ------------------------------------------------------------------ working it out
def fail(why):
    return FormulaError(FAILED, why)


def half_up(x):
    """Revit 2025: round(2.5) = 3 and round(-2.5) = -2 (FRM_02)."""
    return float(math.floor(x + 0.5))


def quiet(what, settle=""):
    pass


def value_of(tree, values, note=quiet):
    """note(what, settle) is called for each answer that rests on something assumed."""
    op = tree[0]
    if op in ("number", "text"):
        return tree[1]
    if op == "name":
        v = values[tree[1]]
        if v is None:
            raise NotKnown("reading '%s' before it has a value" % tree[1])
        return v
    if op == "neg":
        return -value_of(tree[1], values, note)
    if op != "call":
        a, b = value_of(tree[1], values, note), value_of(tree[2], values, note)
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            if b == 0:
                raise fail("it divides by zero")
            return float(a) / b
        if op == "^":
            try:
                out = float(a) ** b
                if isinstance(out, complex):
                    raise ValueError
                return out
            except (ValueError, OverflowError, ZeroDivisionError):
                raise fail("that power has no answer")
        if op == "=":
            return abs(a - b) < 1e-9
        return a < b - 1e-9 if op == "<" else a > b + 1e-9
    f, args = tree[1], tree[2]
    if f == "pi":
        return math.pi
    if f == "if":
        test = value_of(args[0], values, note)
        answer = value_of(args[1 if test else 2], values, note)
        try:
            value_of(args[2 if test else 1], values)
        except FormulaError as ex:
            note("whether if( ) skips an unused answer that can't be worked out (%s)" % ex.why,
                 "One line in the first build's report")
        return answer
    if f == "and":
        return all([value_of(a, values, note) for a in args])
    if f == "or":
        return any([value_of(a, values, note) for a in args])
    x = value_of(args[0], values, note)
    if f == "not":
        return not x
    if f == "tan" and abs(math.cos(x)) < 1e-9:
        raise fail("tan has no answer at 90 degrees")
    if f in ("asin", "acos") and abs(x) > 1 + 1e-12:
        raise fail("%s only has an answer between -1 and 1" % f)
    if f in ("log", "ln") and x <= 0 or f == "sqrt" and x < 0:
        raise fail("%s has no answer for that number" % f)
    if f in ("asin", "acos"):
        x = max(-1.0, min(1.0, x))
    if f in ("roundup", "rounddown") and abs(x - half_up(x)) < 1e-9 and not whole(args[0]):
        note("which way %s( ) goes when the value lands exactly on a step" % f, "One line in the first build's report")
    return {"sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos,
            "atan": math.atan, "exp": math.exp, "log": math.log10, "ln": math.log, "sqrt": math.sqrt, "abs": abs,
            "round": half_up, "roundup": lambda v: float(math.ceil(v - 1e-9)), "rounddown": lambda v: float(math.floor(v + 1e-9))}[f](x)


def whole(tree):
    """no division or size in it, so a whole answer is exactly whole."""
    if tree[0] == "number":
        return tree[1] == math.floor(tree[1])
    return tree[0] in ("+", "-", "*", "neg") and all(whole(t) for t in tree[1:])


def check(text, result_kind, kinds, instance=True, instances=()):
    """read a formula for a parameter of result_kind and return its tree.
    kinds = {parameter name: kind}; instance = the answer is an instance parameter;
    instances = names of the instance parameters."""
    tree = Reader(text, kinds).tree()
    got = kind_of(tree, kinds)
    if not instance:
        for name in sorted(reads(tree)):
            if name in instances:
                raise fail("a type parameter can't read the instance parameter '%s'" % name)
    if result_kind in ("yesno", "text"):
        if got != result_kind:
            raise bad("the answer is not %s" % ("a yes/no" if result_kind == "yesno" else "text"))
        return tree
    if result_kind not in UNIT_OF:
        raise NotKnown("a formula on a %s parameter" % result_kind)
    want = UNIT_OF[result_kind]
    if got in ("yesno", "text"):
        raise bad("the answer is %s, not a size" % ("a yes/no" if got == "yesno" else "text"))
    if tuple(got) != want:
        if got == (0, 0):
            raise NotKnown("a plain number as the answer for a %s" % result_kind)
        raise bad("the answer is not a %s" % result_kind)
    return tree


def work_out(tree, result_kind, values, note=quiet):
    v = value_of(tree, values, note)
    if result_kind == "integer":
        return int(half_up(v))          # 3.34 gives 3, 3.71 gives 4 (FRM_02)
    if result_kind == "yesno":
        return 1 if v else 0
    return v


def order(trees):
    """names in the order they must be worked out. Raises with every name in a loop."""
    out, left = [], dict((n, set(r for r in reads(t) if r in trees)) for n, t in trees.items())
    while left:
        ready = sorted(n for n, needs in left.items() if not needs)
        if not ready:
            loop = sorted(n for n in left if n in _reached(n, left))
            raise FormulaError(FAILED, "these formulas go in a circle: " + ", ".join(loop))
        for n in ready:
            del left[n]
            out.append(n)
        for needs in left.values():
            needs.difference_update(ready)
    return out


def _reached(start, left):
    seen, todo = set(), list(left[start])
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            todo += [m for m in left.get(n, ()) if m not in seen]
    return seen
