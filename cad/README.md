# Poché for AutoCAD

The AutoCAD half of Poché. It works with Poché in Revit; it is not part of any other toolkit.

| Command | What it does | Then in Revit |
|---|---|---|
| `POCHEROOMS` | Pick one room number (and optionally one room name) as an example; Poché finds every room number like it, inside blocks too, asks for two grid intersections, and saves a rooms file (.csv). Nothing in the drawing changes. | Poché > Rooms > **Rooms from CAD** |

## Load it
- **Once, this session:** `APPLOAD` → pick `Poche.lsp` → Load.
- **Every time AutoCAD starts:** `APPLOAD` → *Startup Suite* → **Contents…** → Add `Poche.lsp`.
  No administrator rights needed.

Use `Poche.lsp` from the shared Poché folder, so updates arrive by themselves.

## POCHEROOMS, step by step
1. **Pick ONE room number** (e.g. `M74C01`). It may sit inside a block or an xref.
   Poché learns its layer and pattern (letter, 2 digits, letter, 2 digits).
   `Both` matches layer **and** pattern (default); `Layer` or `Pattern` loosen it.
2. **Pick ONE room name**, or press Enter if the drawing has none. Each number gets the nearest name.
3. **Two grid intersections** (Intersection snap), far apart, and their grid names, e.g. `A/86` and `K/74`.
   Revit finds the same intersections by name, so use names exactly as they are in Revit.
4. **Level** (optional): the Revit level name, or Enter to choose in Revit.
5. **Save** the rooms file. Put it in the Poché exchange folder, or pick it in Revit.

## The rooms file
```
#poche-rooms,1
#source,<drawing>.dwg
#units,4            (AutoCAD INSUNITS: 4 = millimetres)
#level,<level>
#ref,A/86,<x>,<y>
#ref,K/74,<x>,<y>
number,name,x,y,layer
M74C01,MECH,-242788.1,-47744.2,A-FLOR-RMNM
```
