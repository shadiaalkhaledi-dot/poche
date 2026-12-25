# -*- coding: utf-8 -*-
"""Write the Dynamo version of the Build Family button: one graph with one Python node.

    python make_dynamo.py <family.template.dyn> [<build file.json> <family name>]

There is no second copy of the engine to look after. The node carries the files of lib/ word for word, so the
button and the graph can't drift apart: change lib/, then write the template again. Without a build file it
writes the template that the family page fills in, at @@RECIPE_JSON_BASE64@@ and @@FAMILY_NAME@@."""
import base64
import io
import json
import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "..", "lib")
FILES = ("poche_names", "poche_family_recipe", "poche_family_report", "poche_family_engine", "poche_family_settle",
         "poche_family_run")
RECIPE, FAMILY = "@@RECIPE_JSON_BASE64@@", "@@FAMILY_NAME@@"


def read(path):
    with io.open(path, encoding="utf-8") as f:
        return f.read()


def code():
    """the text of the Python node."""
    parts = []
    for name in FILES:
        text = read(os.path.join(LIB, name + ".py"))
        if "'''" in text or text.endswith(("'", "\\")) or "@@" in text:
            raise ValueError("%s.py can't be put inside the node as it is" % name)
        parts.append("FILES[%r] = r'''%s'''\n" % (name, text))
    node = read(os.path.join(HERE, "dynamo_node.py"))
    assert node.count("#@@FILES@@\n") == 1
    return node.replace("#@@FILES@@\n", "\n".join(parts))


def fill(text, build_file, family):
    """what the family page does to the template."""
    pack = lambda s: base64.b64encode(s.encode("utf-8")).decode("ascii")
    for mark, value in ((RECIPE, json.dumps(build_file, ensure_ascii=False)), (FAMILY, family)):
        assert text.count(mark) == 1, mark
        text = text.replace(mark, pack(value))
    return text


def graph(node_code, name="Poche Family Builder"):
    """a Dynamo 3 graph: the Python node and a Watch node, set to run by hand."""
    key = lambda what: uuid.uuid5(uuid.NAMESPACE_URL, "poche-family-builder/" + what).hex
    port = lambda what, label, about: {"Id": key(what), "Name": label, "Description": about, "UsingDefaultValue": False,
                                       "Level": 2, "UseLevels": False, "KeepListStructure": False}
    view = lambda what, label, x: {"Id": key(what), "Name": label, "IsSetAsInput": False, "IsSetAsOutput": False,
                                   "Excluded": False, "ShowGeometry": True, "X": x, "Y": 100.0}
    return {
        "Uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, "poche-family-builder")), "IsCustomNode": False,
        "Description": "Builds one Revit family from its recipe, tests every size and saves a report.", "Name": name,
        "ElementResolver": {"ResolutionMap": {}}, "Inputs": [], "Outputs": [],
        "Nodes": [
            {"ConcreteType": "PythonNodeModels.PythonNode, PythonNodeModels", "Code": node_code, "Engine": "CPython3",
             "VariableInputPorts": True, "Id": key("python"), "NodeType": "PythonScriptNode", "Inputs": [],
             "Outputs": [port("out", "OUT", "Result of the python script")], "Replication": "Disabled",
             "Description": "Runs an embedded Python script."},
            {"ConcreteType": "CoreNodeModels.Watch, CoreNodeModels", "NodeType": "ExtensionNode", "Id": key("watch"),
             "Inputs": [port("in", "", "Node to show output from")], "Outputs": [port("shown", "", "Node output")],
             "Replication": "Disabled", "Description": "Visualizes a node's output"}],
        "Connectors": [{"Start": key("out"), "End": key("in"), "Id": key("wire"), "IsHidden": "False"}],
        "Dependencies": [], "NodeLibraryDependencies": [], "Bindings": [],
        "View": {"Dynamo": {"ScaleFactor": 1.0, "HasRunWithoutCrash": False, "IsVisibleInDynamoLibrary": True,
                            "Version": "3.0.0.0", "RunType": "Manual", "RunPeriod": "1000"},
                 "Camera": {"Name": "Background Preview", "EyeX": -17.0, "EyeY": 24.0, "EyeZ": 50.0, "LookX": 12.0,
                            "LookY": -13.0, "LookZ": -58.0, "UpX": 0.0, "UpY": 1.0, "UpZ": 0.0},
                 "ConnectorPins": [], "NodeViews": [view("python", "Build the family", 100.0), view("watch", "Watch", 480.0)],
                 "Annotations": [], "X": 0.0, "Y": 0.0, "Zoom": 1.0}}


def text_of(node_code):
    return json.dumps(graph(node_code), indent=2)


def main(args):
    if len(args) not in (1, 3):
        return __doc__
    text = text_of(code())
    if len(args) == 3:
        text = fill(text, json.loads(read(args[1])), args[2])
    with io.open(args[0], "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("Saved: %s (%d KB)" % (args[0], len(text) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
