# -*- coding: utf-8 -*-
"""Runs a script the way Dynamo (CPython3) or Poché (pyRevit, IronPython 2.7) would.

    result = run_script(path, sim)

Traps each host really has are sprung here: Dynamo crashes on System, "import *" and traceback;
IronPython has no f-strings, divides whole numbers to a whole number, and refuses
"{:.1f}".format(3)."""
import ast
import builtins
import io
import os
import string
import sys

import behaviours                                    # noqa: F401  registers the rules
import walls                                         # noqa: F401
from formula import NotKnown
from standin import Crash, NetList, Prop, Sim

SEEN_CRASH = u"Dynamo crashes when a script imports %s (rule S2, the OleDb error)"


class Result(object):
    """how one run ended. status: finished / stopped / not known / crashed."""

    def __init__(self, sim, script, status, out=None, error=None):
        self.sim, self.script, self.status, self.out, self.error = sim, script, status, out, error


class Plain(object):
    """a small object with the given names, for RevitServices and clr."""

    def __init__(self, **names):
        self.__dict__.update(names)


def dynamo_modules(sim):
    def close(*a):
        sim.dynamo_open = None

    def ensure(doc):
        if sim.dynamo_open is None and not sim.open:
            raise NotKnown("Dynamo's own transaction (EnsureInTransaction)", "The rules use Transaction instead")
    manager = Plain(ForceCloseTransaction=close, TransactionTaskDone=close, EnsureInTransaction=ensure)
    return {"RevitServices.Persistence": Plain(DocumentManager=Plain(Instance=Plain(
                CurrentDBDocument=sim.document, CurrentUIDocument=None))),
            "RevitServices.Transactions": Plain(TransactionManager=Plain(Instance=manager)),
            "RevitServices": Plain()}


class NetListMaker(object):
    """System.Collections.Generic.List[ElementId]"""

    def __getitem__(self, kind):
        return lambda items=(): NetList(items)


def pyrevit_modules(sim):
    from_revit = sim.module("Autodesk.Revit")
    return {"System": Plain(), "System.Collections.Generic": Plain(List=NetListMaker()),
            "pyrevit": Plain(DB=from_revit.DB, HOST_APP=Plain(version=2025), revit=Plain(doc=sim.document))}


class References(object):
    """clr.Reference[kind](): the box that a call puts an answer in."""
    def __getitem__(self, kind):
        return lambda value=None: Plain(Value=value, _sim_type=kind._sim_type)


def importer(sim, script, folders, loaded):
    clr = Plain(AddReference=lambda name: None, Reference=References())
    shims = dynamo_modules(sim) if sim.host == "dynamo" else pyrevit_modules(sim)

    def load(name, globals=None, locals=None, fromlist=(), level=0):
        root = name.split(".")[0]
        if "*" in (fromlist or ()):
            if sim.host == "dynamo":
                sim.refused("import *", SEEN_CRASH % u"everything with *", "script fault")
                raise Crash(SEEN_CRASH % u"everything with *")
            if root == "Autodesk":
                raise NotKnown("import * from the Revit API", "Name what you import")
        if sim.host == "dynamo" and root in ("System", "traceback"):
            sim.refused("import " + name, SEEN_CRASH % name, "script fault")
            raise Crash(SEEN_CRASH % name)
        if root == "clr":
            return clr
        if root == "Autodesk":
            if name not in sim.calls.namespaces():
                raise ImportError("No module named '%s'" % name)
            return sim.module(name if fromlist else root)
        if name in loaded:
            return loaded[name]
        if name == "pyrevit" and sim.host == "dynamo" and name in sys.modules:
            return sys.modules[name]                 # the stand-in our own graph brings along
        if root in ("RevitServices", "System", "pyrevit"):
            if name not in shims:
                raise NotKnown("the module " + name)
            return shims[name] if fromlist else shims.get(root)
        for folder in folders:
            path = os.path.join(folder, name + ".py")
            if os.path.isfile(path):
                if name not in loaded:
                    loaded[name] = Plain(__name__=name)
                    run_code(path, sim, folders, loaded, loaded[name].__dict__)
                return loaded[name]
        return builtins.__import__(name, globals, locals, fromlist, level)
    return load


# ------------------------------------------------------------------ IronPython 2.7 differences
class Old(ast.NodeTransformer):
    """makes Python 3 behave like IronPython 2.7 where Poché has been bitten."""

    def __init__(self, true_division):
        self.true_division = true_division

    def visit_JoinedStr(self, node):
        raise SyntaxError("IronPython 2.7 has no f-strings (line %d)" % node.lineno)

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Div) and not self.true_division:
            return ast.copy_location(ast.Call(ast.Name("__old_divide__", ast.Load()), [node.left, node.right], []), node)
        return node

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "format":
            return ast.copy_location(ast.Call(ast.Name("__old_format__", ast.Load()), [node.func.value] + node.args,
                                              node.keywords), node)
        return node


def old_divide(a, b):
    return a // b if isinstance(a, int) and isinstance(b, int) else a / b


def old_format(text, *args, **names):
    if isinstance(text, str):
        maker, auto = string.Formatter(), 0
        for _, field, spec, _ in maker.parse(text):
            if field is None:
                continue
            if field == "" or not (field[0].isalpha() or field[0].isdigit() or field[0] == "_"):
                field, auto = str(auto) + field, auto + 1
            value = maker.get_field(field, args, names)[0]
            if spec and spec[-1] in "feEgG%" and isinstance(value, int) and "{" not in spec:
                raise ValueError("Unknown format code '%s' for object of type 'int'" % spec[-1])
    return text.format(*args, **names)


def run_code(path, sim, folders, loaded, names):
    with io.open(path, encoding="utf-8-sig") as f:
        text = f.read()
    tree = ast.parse(text, path)
    if sim.host == "pyrevit":
        true = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and "division" in [a.name for a in n.names]
                   for n in tree.body)
        tree = ast.fix_missing_locations(Old(true).visit(tree))
    own = dict(builtins.__dict__)
    own["__import__"] = importer(sim, path, folders, loaded)
    own.update(__old_divide__=old_divide, __old_format__=old_format)
    names.update(__builtins__=own, __file__=path)
    names.setdefault("__name__", "__main__")
    exec(compile(tree, path, "exec"), names)


def run_script(path, sim, folders=(), names=None, watch=None, modules=None):
    """run one script against a simulated Revit. Never raises for anything the script does.
    watch = the file whose line numbers the report shows, when that isn't the script itself.
    modules = stand-ins for modules that show windows, {name: object}."""
    names = {} if names is None else names
    sim.script = watch or path
    status, error = "finished", None
    try:
        run_code(path, sim, list(folders), dict(modules or {}), names)
        if sim.breaks:
            status, error = "stopped", sim.breaks[-1]["ex"]
    except NotKnown as ex:
        status, error = "not known", ex
    except Crash as ex:
        status, error = "crashed", ex
        sim.broke(ex)
    except Exception as ex:
        status, error = "stopped", ex
        sim.broke(ex)
    return Result(sim, path, status, names.get("OUT"), error)


def new_sim(call_list, template, host="dynamo", families=()):
    """a simulated Revit with a new family open. families = [(name, state of a finished family)]"""
    state = behaviours.new_state(template)
    for name, nested in families:
        behaviours.load_family(state, name, nested)
    sim = Sim(call_list, state, host)
    sim.document = sim.make("Document", _text="Family1")
    return sim
