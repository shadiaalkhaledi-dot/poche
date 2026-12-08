# Poché for AutoCAD

The AutoCAD half of Poché, packaged as its own add-in (`Poche.bundle`), the same way as an
Autodesk App Store plug-in. It works with Poché in Revit. An optional Claude connector sits on top.

```
cad/
  Poche.bundle/                  the add-in (loads with AutoCAD, adds a "Poché" ribbon tab)
    PackageContents.xml
    Contents/Poche.lsp           commands + the functions everything else calls
    Contents/Poche.cuix          the ribbon tab: Help · Rooms
    Contents/POCHE_*.png         icons
  connector/                     optional AI layer: Claude <-> your AutoCAD (read only)
    poche_acad_mcp.py
    install_poche_connector.ps1
```

## Install (everyone, no admin)
Close AutoCAD, double-click **install\Add-Poche-to-AutoCAD.bat** in the shared Poché folder.
Start AutoCAD: a **Poché** tab appears (no tab? right-click the ribbon > Show Tabs > Poché).
Run the .bat again to update.

## Commands
| Ribbon | Command | What it does | Changes the drawing |
|---|---|---|---|
| Rooms › Rooms to Revit | `POCHEROOMS` | Pick one room number (and optionally one room name); Poché finds every room number like it, inside blocks too; click two grid intersections and type their names (as in Revit, e.g. `A/86`); saves `<drawing>_poche_rooms.csv`. Then Revit: Poché › Rooms from CAD › **Place Rooms**. | No |
| Help › Help | `POCHEHELP` | Lists the commands. | No |

## The Claude connector (optional)
For people who use Claude: it lets Claude read your open drawing and do the POCHEROOMS steps with you.
It calls the same Poché functions as the ribbon, it is **read only** (never changes or saves a drawing),
and the only file it writes is a `*_poche_rooms.csv`.

Install once (no admin):
```
powershell -ExecutionPolicy Bypass -File "<Poché folder>\cad\connector\install_poche_connector.ps1"
```
Then quit and restart Claude, open AutoCAD with a drawing, and ask: *Check the poche-autocad status.*

Tools: `status`, `drawings`, `text_layers` (which layer holds the room numbers), `pick_point`
(you click, e.g. a grid intersection), `export_rooms`, `read_rooms_file`.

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
