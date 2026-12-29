# -*- coding: utf-8 -*-
"""A made-up recipe and just enough of a standards file, so the engine can be tested without any project files.
A bracket (a plate and an arm) and a panel that holds two of them. It uses every kind of plane rule."""
import json


def size(value, low, high):
    return {"kind": "length", "value": value, "min": low, "max": high, "source": "made up", "assumed": True}


def param(name, kind="length", instance=False, group="Dimensions", **more):
    if not more or list(more) == ["from_host"]:
        if kind == "length":
            more["size"] = name
    return dict(more, name=name, kind=kind, instance=instance, group=group, tooltip=name)


def recipe():
    bracket = {
        "name": "GEN_Sample Bracket", "kind": "3d", "category": "Generic Models", "template": "Metric Generic Model.rft",
        "description": "A made-up bracket", "settings": {"always_vertical": True},
        "parameters": [
            param("Plate Height", instance=True, from_host=True), param("Plate Width"), param("Plate Thickness"),
            param("Arm Length", locked=True, size="Arm Length"),
            param("Centre Formula", instance=True, group="Other", formula="Plate Height / 2"),
            param("Arm Height Formula", instance=True, group="Other", formula="Centre Formula / 2 + 5 mm"),
            param("Arm Visible", "yesno", True, "Other", value=True, from_host=True),
            param("Metal Finish", "material", True, "Materials and Finishes", from_host=True)],
        "planes": [
            {"pair": ["Plate_Left", "Plate_Right"], "axis": "X", "centred_on": "Center (Left/Right)", "size": "Plate Width",
             "is_reference": ["left", "right"]},
            {"name": "Plate_Front", "axis": "Y", "from": "Center (Front/Back)", "direction": -1, "distance": "Plate Thickness"},
            {"name": "Arm_Front", "axis": "Y", "from": "Plate_Front", "direction": -1, "distance": "Arm Length"},
            {"name": "Plate_Top", "axis": "Z", "from": "Ref. Level", "direction": 1, "distance": "Plate Height"},
            {"name": "Bracket_Centre", "axis": "Z", "from": "Ref. Level", "direction": 1, "distance": "Centre Formula",
             "is_reference": "centre_elev"},
            {"pair": ["Arm_Bottom", "Arm_Top"], "axis": "Z", "centred_on": "Bracket_Centre", "size": "Arm Height Formula"}],
        "solids": [
            {"name": "Plate", "kind": "box", "x": ["Plate_Left", "Plate_Right"], "y": ["Plate_Front", "Center (Front/Back)"],
             "z": ["Ref. Level", "Plate_Top"], "subcategory": "Sample Metal", "material": "Metal Finish"},
            {"name": "Arm", "kind": "extrusion", "along": "X", "between": ["Plate_Left", "Center (Left/Right)"],
             "profile": [{"y": "Arm_Front", "z": "Arm_Bottom"}, {"y": "Plate_Front", "z": "Arm_Bottom"},
                         {"y": "Plate_Front", "z": "Arm_Top"}, {"y": "Arm_Front", "z": "Arm_Top"}],
             "subcategory": "Sample Metal", "material": "Metal Finish", "detail": ["medium", "fine"], "visible": "Arm Visible"}],
        "types": [{"name": "Standard", "set": {}}]}
    lock = lambda axis, ref, plane: {"axis": axis, "how": "lock", "ref": ref, "plane": plane}
    place = lambda name, plane: {
        "name": name, "family": "GEN_Sample Bracket", "type": "Standard", "visible": "Show Brackets",
        "holds": [lock("X", "centre_lr", "Center (Left/Right)"), lock("Y", "centre_fb", "Center (Front/Back)"),
                  lock("Z", "centre_elev", plane)],
        "links": [{"host": "Plate Height", "nested": "Plate Height"}, {"host": "Arm Shown Visible", "nested": "Arm Visible"},
                  {"host": "Metal Finish", "nested": "Metal Finish"}]}
    panel = {
        "name": "GEN_Sample Panel", "kind": "3d", "category": "Generic Models", "template": "Metric Generic Model.rft",
        "settings": {"work_plane_based": True},
        "parameters": [
            param("Panel Height"), param("Panel Thickness"), param("First Offset"), param("Plate Height"),
            param("Show Brackets", "yesno", True, "Visibility", value=True),
            param("Show Arms", "yesno", True, "Visibility", value=True),
            param("Arm Shown Visible", "yesno", True, "Other", formula="and(Show Brackets, Show Arms)"),
            param("Panel Finish", "material", False, "Materials and Finishes"),
            param("Metal Finish", "material", False, "Materials and Finishes")],
        "planes": [
            {"pair": ["Panel_Left", "Panel_Right"], "axis": "X", "centred_on": "Center (Left/Right)", "size": "Panel Thickness"},
            {"name": "Panel_Front", "axis": "Y", "from": "Center (Front/Back)", "direction": -1, "distance": "Panel Height"},
            {"name": "Panel_Top", "axis": "Z", "from": "Ref. Level", "direction": 1, "distance": "Panel Height"},
            {"name": "Bracket 1_Centre", "axis": "Z", "from": "Ref. Level", "direction": 1, "distance": "First Offset"},
            {"name": "Bracket 2_Centre", "axis": "Z", "midway_between": ["Bracket 1_Centre", "Panel_Top"]}],
        "solids": [{"name": "Panel", "kind": "box", "x": ["Panel_Left", "Panel_Right"],
                    "y": ["Panel_Front", "Center (Front/Back)"], "z": ["Ref. Level", "Panel_Top"],
                    "subcategory": "Sample Panel", "material": "Panel Finish"}],
        "nested": [place("Bracket 1", "Bracket 1_Centre"), place("Bracket 2", "Bracket 2_Centre")],
        "types": [{"name": "Thick", "set": {}}, {"name": "Thin", "set": {"Panel Thickness": 8}}],
        "tests": [{"name": "Tall", "set": {"Panel Height": 1500}, "expect": {"plane:Bracket 2_Centre": 825}}],
        "skip": [{"case": "all min", "reason": "made up, to test that a skipped case says so"}]}
    return {"format": "dlg-recipe/1", "id": "sample", "detail": "Sample", "version": 1, "standards": 1,
            "main": "GEN_Sample Panel",
            "sizes": {"Plate Height": size(160, 120, 200), "Plate Width": size(80, 60, 100),
                      "Plate Thickness": size(4, 3, 6), "Arm Length": size(50, 40, 70), "Panel Height": size(1000, 900, 1200),
                      "Panel Thickness": size(12, 8, 15), "First Offset": size(150, 120, 200)},
            "families": [bracket, panel], "approval": {"tables_approved": None, "check_stamp": None}}


def slanted():
    """the bracket's arm with one corner cut off, which no known lock can hold."""
    r = recipe()
    bracket = r["families"][0]
    bracket["planes"].append({"name": "Arm_Cut", "axis": "Y", "from": "Arm_Front", "direction": 1, "distance": "Plate Thickness"})
    bracket["solids"][1]["profile"] = [{"y": "Arm_Cut", "z": "Arm_Bottom"}, {"y": "Plate_Front", "z": "Arm_Bottom"},
                                       {"y": "Plate_Front", "z": "Arm_Top"}, {"y": "Arm_Front", "z": "Arm_Top"},
                                       {"y": "Arm_Front", "z": "Bracket_Centre"}]
    bracket["locks"] = [{"id": "Arm/*", "open": True, "reason": "made up"}]
    return r


def tube():
    """the bracket with a hollow tube below it, and a cap with one arc on fixed corners."""
    r = recipe()
    bracket = r["families"][0]
    r["families"] = [bracket]
    r["main"] = bracket["name"]
    r["sizes"].update({"Tube Depth": size(30, 25, 40), "Cap Radius": {"kind": "length", "value": 50, "source": "made up"}})
    bracket["parameters"].append(param("Tube Depth"))
    plane = lambda name, axis, start, way, by: {"name": name, "axis": axis, "from": start, "direction": way, "distance": by}
    bracket["planes"] += [
        plane("Tube_Front", "Y", "Center (Front/Back)", -1, "Tube Depth"),
        plane("Tube Inner_Front", "Y", "Tube_Front", 1, "Plate Thickness"),
        plane("Tube Inner_Back", "Y", "Center (Front/Back)", -1, "Plate Thickness"),
        plane("Tube Inner_Left", "X", "Plate_Left", 1, "Plate Thickness"),
        plane("Tube Inner_Right", "X", "Plate_Right", -1, "Plate Thickness"),
        plane("Tube_Bottom", "Z", "Ref. Level", -1, "Tube Depth")]
    around = lambda x0, x1, y0, y1: [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]
    fixed = lambda x, y, **more: dict(more, x="Center (Left/Right)", y="Center (Front/Back)", offset=[x, y], unlocked=True)
    look = {"subcategory": "Sample Metal", "material": "Metal Finish"}
    bracket["solids"] += [
        dict(look, name="Tube", kind="extrusion", along="Z", between=["Tube_Bottom", "Ref. Level"],
             profile=around("Plate_Left", "Plate_Right", "Tube_Front", "Center (Front/Back)"),
             holes=[around("Tube Inner_Left", "Tube Inner_Right", "Tube Inner_Front", "Tube Inner_Back")]),
        dict(look, name="Cap", kind="extrusion", along="Z", between=["Ref. Level", "Plate_Top"],
             profile=[fixed(-30, 10, arc={"radius": "Cap Radius", "centre": "-Y"}), fixed(30, 10), fixed(30, 0), fixed(-30, 0)])]
    bracket["locks"] = [{"id": "Cap/*", "open": True, "reason": "made up"}]
    return r


def bolted():
    """the bracket with a round bolt through a round hole in its plate. Both move with a plane."""
    r = recipe()
    bracket = r["families"][0]
    r["families"] = [bracket]
    r["main"] = bracket["name"]
    fixed = lambda v: {"kind": "length", "value": v, "source": "made up"}
    r["sizes"].update({"Bolt Edge": size(20, 15, 30), "Hole Radius": fixed(6), "Bolt Radius": fixed(5)})
    bracket["parameters"].append(param("Bolt Edge"))
    bracket["planes"] += [
        {"name": "Bolt_Centre", "axis": "X", "from": "Plate_Right", "direction": -1, "distance": "Bolt Edge"},
        {"name": "Bolt_Level", "axis": "Z", "from": "Ref. Level", "direction": 1, "distance": "Bolt Edge"}]
    round_one = lambda radius: {"centre": {"x": "Bolt_Centre", "z": "Bolt_Level"}, "radius": radius}
    look = {"kind": "extrusion", "along": "Y", "subcategory": "Sample Metal", "material": "Metal Finish"}
    corner = lambda x, z: {"x": x, "z": z}
    bracket["solids"] = [
        dict(look, name="Plate", between=["Plate_Front", "Center (Front/Back)"],
             profile=[corner("Plate_Left", "Ref. Level"), corner("Plate_Right", "Ref. Level"),
                      corner("Plate_Right", "Plate_Top"), corner("Plate_Left", "Plate_Top")],
             holes=[round_one("Hole Radius")]),
        dict(look, name="Bolt", between=["Arm_Front", "Center (Front/Back)"], profile=round_one("Bolt Radius"))]
    bracket["locks"] = [{"id": i, "open": True, "reason": "made up"} for i in ("Plate/*", "Bolt/*")]
    return r


def with_lines():
    """the bracket with symbolic lines: a circle seen from the side, a line in plan, and a slanted one on a plane that moves."""
    r = recipe()
    r["sizes"]["Dot Radius"] = size(4, 4, 4)
    dot = {"name": "Dot", "on": "Center (Left/Right)", "circle": {"centre": {"y": "Plate_Front", "z": "Bracket_Centre"}, "radius": "Dot Radius"},
           "subcategory": "Sample Metal", "detail": ["fine"]}
    across = {"name": "Across", "on": "Ref. Level", "from": {"x": "Plate_Left", "y": "Plate_Front"}, "to": {"x": "Plate_Right", "y": "Plate_Front"},
              "subcategory": "Sample Metal", "detail": ["fine"]}
    brace = {"name": "Brace", "on": "Arm_Front", "from": {"x": "Plate_Left", "z": "Arm_Bottom"}, "to": {"x": "Plate_Right", "z": "Arm_Top"},
             "subcategory": "Sample Metal", "visible": "Arm Visible"}
    r["families"], r["main"] = r["families"][:1], r["families"][0]["name"]
    r["families"][0].update(lines=[dot, across, brace], locks=[{"id": "Dot/*", "open": True, "reason": "a circle"}])
    return r


def with_part():
    """the bracket with a small 2D family placed in it: seen from the side, once held by its middle and once by its own left, and in plan.
    The panel holds two of those brackets."""
    r = recipe()
    spot = lambda x, y: {"x": x, "y": y}
    left, right, middle = "Dot_Left", "Dot_Right", "Center (Front/Back)"
    dot = {"kind": "2d", "category": "Detail Items", "template": "Metric Detail Item.rft", "name": "DET_Sample Dot", "parameters": [param("Dot Width")],
           "types": [{"name": "Small", "set": {}}, {"name": "Large", "set": {"Dot Width": 16}}],
           "planes": [{"pair": [left, right], "axis": "X", "centred_on": "Center (Left/Right)", "size": "Dot Width", "is_reference": ["left", "right"]}],
           "lines": [{"name": "Level", "from": spot(left, middle), "to": spot(right, middle), "subcategory": "Sample Cut"}]}
    hold = lambda axis, ref, plane: {"axis": axis, "how": "lock", "ref": ref, "plane": plane}
    part = lambda name, on, *holds: {"name": name, "family": dot["name"], "type": "Large", "on": on, "holds": list(holds), "detail": ["medium", "fine"]}
    r["sizes"]["Dot Width"] = size(8, 6, 20)
    r["families"] = [dot] + r["families"]
    r["families"][1]["nested"] = [
        part("Upper Dot", "Center (Left/Right)", hold("Y", "centre_lr", "Plate_Front"), hold("Z", "centre_fb", "Bracket_Centre")),
        part("Side Dot", "Center (Left/Right)", hold("Y", "left", "Plate_Front"), hold("Z", "centre_fb", "Plate_Top")),
        part("Plan Dot", "Ref. Level", hold("X", "left", "Plate_Left"), hold("Y", "centre_fb", "Plate_Front"))]
    return r


def swapping():
    """the panel with two kinds of bracket. Its types pick one, and both places swap together."""
    r = recipe()
    bracket, panel = r["families"]
    other = json.loads(json.dumps(bracket).replace(bracket["name"], "GEN_Sample Bracket-Long").replace('"Arm Length"', '"Long Arm Length"'))
    other["parameters"].insert(0, param("Plate Extra", instance=True, size="Plate Width"))      # so the two number theirs differently
    r["sizes"]["Long Arm Length"] = size(90, 80, 110)
    choice = lambda f: {"family": f["name"], "type": "Standard"}
    panel["parameters"].append({"name": "Bracket Type", "kind": "family_type", "instance": False, "group": "Construction",
                                "choices": [choice(bracket), choice(other)], "value": choice(bracket), "tooltip": "Bracket Type"})
    for n in panel["nested"]:
        n["swap"] = "Bracket Type"
    panel["types"].append({"name": "Thick Long", "set": {"Bracket Type": choice(other)}})
    panel["tests"].append({"name": "Long at once", "set": {"Bracket Type": choice(other), "Panel Height": 1100}})
    r["families"] = [bracket, other, panel]
    return r


def drawing():
    """two 2D families: a square, and a section that holds it. It has a sloped line, a line that a tick hides, and parts
    that show only in finer views."""
    corner = lambda x, y: {"x": x, "y": y}
    line = lambda name, a, b, **more: dict({"name": name, "from": a, "to": b, "subcategory": "Sample Cut"}, **more)
    flat = {"kind": "2d", "category": "Detail Items", "template": "Metric Detail Item.rft", "types": [{"name": "Standard", "set": {}}]}
    at = lambda name, axis, start, by, way=1: {"name": name, "axis": axis, "from": start, "direction": way, "distance": by}
    left, right, front, back = "Square_Left", "Square_Right", "Square_Front", "Square_Back"
    square = dict(flat, name="DET_Sample Square", parameters=[param("Square Size", instance=True, from_host=True)], planes=[
        {"pair": [left, right], "axis": "X", "centred_on": "Center (Left/Right)", "size": "Square Size"},
        {"pair": [front, back], "axis": "Y", "centred_on": "Center (Front/Back)", "size": "Square Size"}], lines=[
        line("Front", corner(left, front), corner(right, front)), line("Right", corner(right, front), corner(right, back)),
        line("Back", corner(right, back), corner(left, back)), line("Left", corner(left, back), corner(left, front))])
    zero, face = "Center (Left/Right)", "Center (Front/Back)"
    section = dict(flat, name="DET_Sample Section", parameters=[
        param("Depth"), param("Length", instance=True), param("Tube Size"),
        param("Middle Formula", group="Other", formula="Depth + Tube Size / 2"),
        param("Show Swing", "yesno", True, "Visibility", value=True)], planes=[
        at("Skin_Back", "Y", face, "Depth"), at("Skin_Mitre", "X", zero, "Depth"), at("Skin_Cut", "X", zero, "Length"),
        at("Tube_Middle", "Y", face, "Middle Formula"), at("Tube_Across", "X", zero, "Middle Formula")], lines=[
        line("Face", corner(zero, face), corner("Skin_Cut", face)),
        line("Face Inside", corner("Skin_Mitre", "Skin_Back"), corner("Skin_Cut", "Skin_Back")),
        line("Mitre", corner(zero, face), corner("Skin_Mitre", "Skin_Back")),
        line("Swing", corner("Tube_Across", face), corner("Tube_Across", "Tube_Middle"), subcategory="Sample Swing",
             visible="Show Swing", detail=["medium", "fine"])], nested=[{
                 "name": "Tube", "family": "DET_Sample Square", "type": "Standard", "detail": ["fine"], "holds": [
                     {"axis": "X", "how": "lock", "ref": "centre_lr", "plane": "Tube_Across"},
                     {"axis": "Y", "how": "lock", "ref": "centre_fb", "plane": "Tube_Middle"}],
                 "links": [{"host": "Tube Size", "nested": "Square Size"}]}])
    return dict(recipe(), id="sample-2d", main=section["name"], families=[square, section], sizes={
        "Square Size": size(50, 40, 60), "Tube Size": size(50, 40, 60), "Depth": size(20, 10, 30), "Length": size(400, 300, 500)})


def round_drawing():
    """the same section with a rounded corner, a bump and a pin: two arcs and a circle that move with the sizes."""
    r = drawing()
    section, corner = r["families"][1], lambda x, y: {"x": x, "y": y}
    section["parameters"].insert(3, param("Fillet"))
    r["sizes"]["Fillet"] = {"kind": "length", "value": 10, "source": "made up"}
    r["sizes"]["Bump Radius"] = {"kind": "length", "value": 8, "source": "made up"}
    r["sizes"]["Pin Radius"] = {"kind": "length", "value": 5, "source": "made up"}
    face = "Center (Front/Back)"
    section["planes"] += [
        {"name": "Fillet_Right", "axis": "X", "from": "Skin_Cut", "direction": 1, "distance": "Fillet"},
        {"name": "Fillet_Back", "axis": "Y", "from": face, "direction": 1, "distance": "Fillet"}]
    section["lines"] += [
        {"name": "Fillet", "from": corner("Skin_Cut", face), "to": corner("Fillet_Right", "Fillet_Back"),
         "arc": {"radius": "Fillet", "centre": "+Y"}, "subcategory": "Sample Cut"},
        {"name": "Bump", "from": corner("Skin_Cut", "Skin_Back"), "to": corner("Fillet_Right", "Skin_Back"),
         "arc": {"radius": "Bump Radius", "centre": "-Y"}, "subcategory": "Sample Cut"},
        {"name": "Pin", "circle": {"centre": corner("Tube_Across", "Tube_Middle"), "radius": "Pin Radius"},
         "subcategory": "Sample Swing", "visible": "Show Swing"}]
    return r


def hatched_drawing():
    """the rounded section with fills: a hollow square, a skin with a slanted end, and a clip with a round corner that
    lies in front of the rest. A dashed arc swings round a point, and its radius follows a size."""
    r = round_drawing()
    square, section, corner = r["families"][0], r["families"][1], lambda x, y: {"x": x, "y": y}
    zero, face = "Center (Left/Right)", "Center (Front/Back)"
    square["parameters"] += [param("Square Wall"), param("Inner Formula", instance=True, group="Other", formula="Square Size - 2 * Square Wall")]
    square["planes"] += [{"pair": ["Inner_Left", "Inner_Right"], "axis": "X", "centred_on": zero, "size": "Inner Formula"},
                         {"pair": ["Inner_Front", "Inner_Back"], "axis": "Y", "centred_on": face, "size": "Inner Formula"}]
    ring = lambda a: [corner(a + "_Left", a + "_Front"), corner(a + "_Right", a + "_Front"), corner(a + "_Right", a + "_Back"),
                      corner(a + "_Left", a + "_Back")]
    square["fills"] = [{"name": "Tube Wall", "outline": ring("Square"), "holes": [ring("Inner")], "fill_type": "Sample Hatch"}]
    at = lambda name, axis, start, by: {"name": name, "axis": axis, "from": start, "direction": 1, "distance": by}
    section["parameters"] += [param("Clip Leg"), param("Clip Depth"), param("Swing Formula", instance=True, group="Other", formula="Length / 2")]
    section["planes"] += [at("Clip_Right", "X", "Skin_Cut", "Clip Leg"), at("Clip_Back", "Y", face, "Clip Depth"),
                          at("Swing_Right", "X", "Tube_Across", "Swing Formula"), at("Swing_Back", "Y", face, "Swing Formula")]
    section["fills"] = [
        {"name": "Clip", "front": 1, "fill_type": "Sample Tone", "visible": "Show Swing", "outline": [
            corner("Fillet_Right", face), corner("Clip_Right", face), corner("Clip_Right", "Clip_Back"), corner("Skin_Cut", "Clip_Back"),
            dict(corner("Skin_Cut", "Fillet_Back"), arc={"radius": "Fillet", "centre": "+Y"})]},
        {"name": "Skin", "fill_type": "Sample Hatch", "outline": [
            corner(zero, face), corner("Skin_Cut", face), corner("Skin_Cut", "Skin_Back"), corner("Skin_Mitre", "Skin_Back")]}]
    section["lines"].append({
        "name": "Leaf Swing", "from": corner("Swing_Right", face), "to": corner("Tube_Across", "Swing_Back"),
        "arc": {"about": corner("Tube_Across", face)}, "subcategory": "Sample Swing"})
    r["sizes"].update({"Square Wall": size(6, 3, 10), "Clip Leg": size(40, 30, 60), "Clip Depth": size(35, 25, 45)})
    return r


def outlined_drawing():
    """the same fills, drawing their own outline: no line under a side. The skin is cut off on another line, the clip has no
    line where it touches the skin, and a line is left only where no fill is."""
    r = hatched_drawing()
    square, section = r["families"][0], r["families"][1]
    square["fills"][0]["subcategory"] = square["lines"][0]["subcategory"]
    square["lines"] = []
    for fill in section["fills"]:
        fill["subcategory"] = "Sample Cut"
    section["fills"][1]["outline"][2]["line"] = "Sample Swing"
    section["fills"][0]["outline"][3]["line"] = "none"
    return r


def round_tube():
    """a square tube as one fill, with corners that are round outside and inside. Their radii follow the wall."""
    r = outlined_drawing()
    tube = r["families"][0]
    r.update(id="sample-round-tube", main=tube["name"], families=[tube])
    tube["parameters"].append(param("Corner Formula", group="Other", formula="Square Wall * 2"))
    tube["planes"] += [{"name": "Corner" + end, "axis": axis, "from": "Square" + end, "direction": way, "distance": "Corner Formula"}
                       for end, axis, way in (("_Left", "X", 1), ("_Right", "X", -1), ("_Front", "Y", 1), ("_Back", "Y", -1))]
    spot = lambda x, y: {"x": x, "y": y}
    turn = lambda x, y: {"arc": {"about": spot("Corner" + x, "Corner" + y)}}

    def ring(a):
        return [spot("Corner_Left", a + "_Front"), dict(spot("Corner_Right", a + "_Front"), **turn("_Right", "_Front")),
                spot(a + "_Right", "Corner_Front"), dict(spot(a + "_Right", "Corner_Back"), **turn("_Right", "_Back")),
                spot("Corner_Right", a + "_Back"), dict(spot("Corner_Left", a + "_Back"), **turn("_Left", "_Back")),
                spot(a + "_Left", "Corner_Back"), dict(spot(a + "_Left", "Corner_Front"), **turn("_Left", "_Front"))]
    tube["fills"][0].update(outline=ring("Square"), holes=[ring("Inner")])
    used = ("Square Size", "Square Wall")
    r["sizes"] = dict((k, v) for k, v in r["sizes"].items() if k in used)
    return r


def boards():
    """a 2D board with its thickness and its length, placed twice in a detail. Each has a length of its own: one is typed, and
    the other is worked out."""
    r = outlined_drawing()
    zero, face = "Center (Left/Right)", "Center (Front/Back)"
    flat = dict((k, r["families"][0][k]) for k in ("kind", "category", "template", "types"))
    at = lambda name, axis, start, by: {"name": name, "axis": axis, "from": start, "direction": 1, "distance": by}
    corner = lambda x, y: {"x": x, "y": y}
    board = dict(flat, name="DET_Sample Board", parameters=[param("Board Thickness"), param("Board Length", instance=True, from_host=True)],
                 planes=[at("Board_Back", "X", zero, "Board Thickness"), at("Board_Top", "Y", face, "Board Length")], fills=[
        {"name": "Board", "fill_type": "Sample Tone", "subcategory": "Sample Cut",
         "outline": [corner(zero, face), corner("Board_Back", face), corner("Board_Back", "Board_Top"), corner(zero, "Board_Top")]}])
    place = lambda name, x, y, length: {"name": name, "family": board["name"], "type": "Standard", "holds": [
        {"axis": "X", "how": "lock", "ref": "centre_lr", "plane": x}, {"axis": "Y", "how": "lock", "ref": "centre_fb", "plane": y}],
        "links": [{"host": length, "nested": "Board Length"}]}
    detail = dict(flat, name="DET_Sample Boards", parameters=[
        param("Front Length"), param("Gap"), param("Cavity"), param("Back Length Formula", group="Other", formula="Front Length - 2 * Gap")],
        planes=[at("Back_Face", "X", zero, "Cavity"), at("Back_Bottom", "Y", face, "Gap")],
        nested=[place("Front Board", zero, face, "Front Length"), place("Back Board", "Back_Face", "Back_Bottom", "Back Length Formula")])
    r.update(families=[board, detail], main=detail["name"], sizes={
        "Board Thickness": size(19, 12, 25), "Board Length": size(200, 100, 400), "Front Length": size(300, 250, 400), "Gap": size(60, 40, 80),
        "Cavity": size(90, 60, 120)})
    return r


def door():
    """a leaf in a wall. The template brings the wall, its opening and the planes at the opening's sides."""
    leaf = {"name": "DOR_Sample Leaf", "kind": "3d", "category": "Doors", "template": "Metric Generic Model.rft",
            "parameters": [param("Leaf Width", instance=True, from_host=True), param("Leaf Height", instance=True, from_host=True),
                           param("Leaf Thickness"), param("Leaf Finish", "material", True, "Materials and Finishes")],
            "planes": [{"pair": ["Leaf_Left", "Leaf_Right"], "axis": "X", "centred_on": "Center (Left/Right)", "size": "Leaf Width"},
                       {"name": "Leaf_Back", "axis": "Y", "from": "Center (Front/Back)", "direction": 1, "distance": "Leaf Thickness"},
                       {"name": "Leaf_Top", "axis": "Z", "from": "Ref. Level", "direction": 1, "distance": "Leaf Height",
                        "is_reference": "top"}],
            "solids": [{"name": "Leaf", "kind": "box", "x": ["Leaf_Left", "Leaf_Right"], "y": ["Center (Front/Back)", "Leaf_Back"],
                        "z": ["Ref. Level", "Leaf_Top"], "subcategory": "Panel", "material": "Leaf Finish"}],
            "types": [{"name": "Standard", "set": {}}]}
    lock = lambda axis, ref, plane: {"axis": axis, "how": "lock", "ref": ref, "plane": plane}
    wall = {"name": "DOR_Sample Door", "kind": "3d", "category": "Doors", "template": "Sample Door.rft",
            "parameters": [param("Leaf Width", instance=True), param("Leaf Height", instance=True), param("Side Gap"),
                           param("Recess"),
                           param("Opening Width Formula", instance=True, group="Other", formula="Leaf Width + 2 * Side Gap"),
                           param("Opening Height Formula", instance=True, group="Other", formula="Leaf Height + Side Gap")],
            "planes": [{"pair": ["Opening_Left", "Opening_Right"], "axis": "X", "centred_on": "Center (Left/Right)",
                        "size": "Opening Width Formula", "template_plane": ["left", "right"]},
                       {"name": "Opening_Top", "axis": "Z", "from": "Ref. Level", "direction": 1,
                        "distance": "Opening Height Formula", "template_plane": "top"},
                       {"name": "Leaf_Face", "axis": "Y", "from": "Inside", "direction": 1, "distance": "Recess"},
                       {"name": "Leaf_Top", "axis": "Z", "from": "Ref. Level", "direction": 1, "distance": "Leaf Height"}],
            "solids": [], "nested": [{
                "name": "Leaf", "family": "DOR_Sample Leaf", "type": "Standard", "holds": [
                    lock("X", "centre_lr", "Center (Left/Right)"), lock("Y", "centre_fb", "Leaf_Face"), lock("Z", "top", "Leaf_Top")],
                "links": [{"host": n, "nested": n} for n in ("Leaf Width", "Leaf Height")]}],
            "types": [{"name": "Narrow", "set": {}}, {"name": "Deep", "set": {"Recess": 60}}]}
    return dict(recipe(), id="sample-door", main=wall["name"], families=[leaf, wall], sizes={
        "Leaf Width": size(900, 700, 1200), "Leaf Height": size(2100, 1900, 2400), "Leaf Thickness": size(45, 40, 60),
        "Side Gap": size(5, 3, 10), "Recess": size(20, 10, 80)})


def door_template(plain):
    """a made-up template with a wall. plain = the simulator's template for a 3D family."""
    return dict(plain, category="Doors", builtin="OST_Doors", subcategories=[
        {"name": n, "pattern": "Solid", "pens": [1, 1], "color": [0, 0, 0]} for n in ("Panel", "Sample Swing")], wall={
            "thickness": 200, "planes": {
                "left": ["Left", "X", -400, 0, False], "right": ["Right", "X", 400, 2, False], "top": ["Same Name", "Z", 1900, 8, False],
                "centre_lr": ["Center (Left/Right)", "X", 0, 1, True], "centre_fb": ["Same Name", "Y", 0, 12, True],
                "inside": ["Inside", "Y", -100, 12, False], "outside": ["Outside", "Y", 100, 12, False]},
            "on_the_wall": ["inside", "outside"], "equal": [["left", "centre_lr", "right"]],
            "labelled": [["left", "right", "Width"], ["wall", "top", "Height"]], "opening": ["left", "right", "top"],
            "parameters": [["Trim Width", 60, None], ["Width", 800, "DOOR_WIDTH"], ["Height", 1900, "DOOR_HEIGHT"]],
            "lines": [["Sample Swing", [-400, -100, 0], [400, -100, 950]]]})


IDS = {"Plate_Height": "01234567-89ab-4cde-8f01-23456789abcd", "Metal_Finish": "11234567-89ab-4cde-8f01-23456789abcd"}


def in_a_wall():
    """a family that cuts its own hole in the template's wall, with a bracket on each side of it and one plane on the wall's face."""
    r = recipe()
    bracket, lock = r["families"][0], lambda axis, ref, plane: {"axis": axis, "how": "lock", "ref": ref, "plane": plane}
    beside = lambda name, plane: {"name": name, "family": bracket["name"], "type": "Standard", "links": [{"host": "Plate Height", "nested": "Plate Height"}, {
        "host": "Metal Finish", "nested": "Metal Finish"}], "holds": [lock("X", "centre_lr", plane), lock("Y", "centre_fb", "Trim_Front"), lock("Z", "centre_elev", "Hole_Top")]}
    wall = {"name": "DOR_Sample Hole", "kind": "3d", "category": "Doors", "template": "Sample Wall.rft", "settings": {"always_vertical": True, "work_plane_based": False},
            "parameters": [param("Hole Width"), param("Hole Height", instance=True), param("Trim Depth"), param("Plate Height"),
                           param("Metal Finish", "material", False, "Materials and Finishes")],
            "planes": [{"pair": ["Hole_Left", "Hole_Right"], "axis": "X", "centred_on": "Center (Left/Right)", "size": "Hole Width"},
                       {"name": "Hole_Top", "axis": "Z", "from": "Ref. Level", "direction": 1, "distance": "Hole Height"},
                       {"name": "Wall_Face", "axis": "Y", "template_face": "interior"},
                       {"name": "Trim_Front", "axis": "Y", "from": "Wall_Face", "direction": -1, "distance": "Trim Depth"}],
            "opening": {"left": "Hole_Left", "right": "Hole_Right", "bottom": "Ref. Level", "top": "Hole_Top"}, "flip": "single_vertical",
            "locks": [{"id": "Opening/*", "open": True, "reason": "made up"}, {"id": "Wall_Face/face", "open": True, "reason": "made up"}],
            "solids": [], "nested": [beside("Left Bracket", "Hole_Left"), beside("Right Bracket", "Hole_Right")],
            "types": [{"name": "Standard", "set": {}}, {"name": "Wide", "set": {"Hole Width": 1100}}]}
    r["sizes"].update({"Hole Width": size(900, 700, 1200), "Hole Height": size(2000, 1800, 2200), "Trim Depth": size(20, 10, 30)})
    return dict(r, families=[bracket, wall], main=wall["name"])


def with_shared():
    """the two families with two sizes as shared parameters. The names and the ids are made up."""
    text = json.dumps(recipe()).replace("Plate Height", "Plate_Height").replace("Metal Finish", "Metal_Finish")
    r = json.loads(text)
    for f in r["families"]:
        for p in f["parameters"]:
            if p["name"] in IDS:
                p.update(shared=True, guid=IDS[p["name"]])
    return r


def standards():
    style = lambda seen, cut: {"seen": seen, "cut": cut, "pattern": "Solid", "colour": [0, 0, 0]}
    kinds = {"length": "SpecTypeId.Length", "yesno": "SpecTypeId.Boolean.YesNo", "material": "SpecTypeId.Reference.Material"}
    groups = {"Dimensions": "GroupTypeId.Geometry", "Other": "ForgeTypeId()", "Visibility": "GroupTypeId.Visibility",
              "Construction": "GroupTypeId.Construction",
              "Materials and Finishes": "GroupTypeId.Materials"}
    return {"version": 1,
            "templates": {"Sample Door.rft": {
                "category": "Doors", "origin_planes": {"X": "Center (Left/Right)", "Y": "Center (Front/Back)", "Z": "Ref. Level"},
                "origin_planes_in_template": {"Y": {"name": "Same Name"}}, "views": {"plan": "Ref. Level", "front": "Exterior"},
                "planes_given": ["left", "right", "top"],
                "planes_fixed": {"Inside": {"axis": "Y", "at": -100}, "Outside": {"axis": "Y", "at": 100}},
                "drops": {"parameters": ["Trim Width"], "lines": ["Sample Swing"]}, "zero": ["Width", "Height"]},
                "Sample Wall.rft": {
                "category": "Generic Models", "category_by_hand": ["Doors"], "host": "Wall", "views": {"plan": "Ref. Level", "front": "Back"},
                "origin_planes": {"X": "Center (Left/Right)", "Y": "Center (Front/Back)", "Z": "Ref. Level"},
                "origin_planes_in_template": {"X": {"name": "Center (Left/Right)", "is_reference_number": 1, "at_in_revit": 40},
                                              "Y": {"name": "Middle", "is_reference_number": 12, "at_in_revit": 0}},
                "other_planes": {"Behind": {"at": 75, "is_reference_number": 12}}, "planes_given": [], "preset": {"Default Elevation": 0}, "zero": ["Width", "Height"],
                "host_wall": {"box": {"x": [-1460, 1540], "z": [0, 3000]}, "faces": {"exterior": 75, "interior": -75}}},
                "Metric Generic Model.rft": {
                "category": "Generic Models", "category_by_hand": ["Doors"],
                "origin_planes": {"X": "Center (Left/Right)", "Y": "Center (Front/Back)", "Z": "Ref. Level"},
                "views": {"plan": "Ref. Level", "front": "Front"}}, "Metric Detail Item.rft": {
                "origin_planes": {"X": "Center (Left/Right)", "Y": "Center (Front/Back)"}, "views": {"plan": "Ref. Level"}}},
            "parameters": {"kinds": dict((k, {"revit": v}) for k, v in kinds.items()),
                           "groups": dict((k, {"revit": v}) for k, v in groups.items())},
            "object_styles": {"reference_planes": {"types": dict((k, {"subcategory": "Sample " + k.capitalize(), "colour": c, "pattern": "Dash", "seen": 1})
                                                                for k, c in (("pinned", [120, 0, 160]), ("size", [0, 150, 0]), ("part", [0, 90, 220]),
                                                                             ("cut", [230, 120, 0]), ("curve", [180, 180, 180])))},
                              "categories": {"Doors": {"subcategories": {"Panel": style(2, 3)}}, "Detail Items": {"subcategories": {
                "Sample Cut": style(6, None), "Sample Swing": dict(style(1, None), pattern="Dash")}, "fill_types": {
                    "Sample Hatch": {"colour": [90, 90, 90], "grids": [
                        {"angle": 45, "spacing": 3}, {"angle": 45, "spacing": 3, "across": 0.8}]},
                    "Sample Tone": {"colour": [230, 230, 230], "background": [230, 230, 230]}}}, "Generic Models": {"subcategories": {
                "Sample Metal": style(5, 5), "Sample Panel": style(1, 5)}}}}}
