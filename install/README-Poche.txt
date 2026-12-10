POCHE - small Revit and AutoCAD tools
=====================================

Setup (once, no admin rights needed)
  1. This folder is shared with you in OneDrive. In OneDrive on the web,
     click "Add shortcut to My files" so it syncs to your computer.
  2. Revit: open the synced Poche folder and double-click  Add-Poche-to-Revit.bat
     then in Revit: pyRevit tab > Reload (or start Revit). The Poche tab appears.
     (Needs pyRevit. No pyRevit tab in Revit? Ask DT.)
  3. AutoCAD comes with it: Add-Poche-to-Revit.bat installs Poche for AutoCAD too,
     and every Revit start keeps it current. Start AutoCAD: a Poche tab appears.
  4. Claude (optional): double-click  Add-Claude-to-Poche.bat  to connect the
     Claude desktop app to Poche for AutoCAD (read only). Then restart Claude.
     Poche works fine without it.

Updates
  Revit: nothing to do. When this folder syncs, click pyRevit > Reload.
  AutoCAD: nothing to do either; Revit updates it when it starts.

Keep this folder where it is: pyRevit loads Poche from here.

Your snapshots, plans and rooms files are saved in  C:\Users\<you>\Poche\exchange
(never in this shared folder).

Tools (hover any button in Revit for what it does and what it changes)
  Help > About ................... where each tool's knowledge came from
  Help > Update .................. how this copy gets updates
  Print Sets > Survey ............ every print set, sheet, revision and sheet collection; exports Excel
  Print Sets > Organize .......... rename, prefix, find & replace or delete print sets; preview, one undo
  Print Sets > Create from Revision  a print set from a revision's sheets, named by the project system
  Print Sets > Naming System ..... the project's codes and kinds (Excel or a key schedule)
  Rename Views .................. views on sheets get a prefix per sheet collection; sheet titles kept
  Revisions > Combine Revisions .. several revisions into one: clouds, tags and sheet lists follow
  Sheet Clash ................... read-only check of sheets across the model and its links; keeps every run
  Rooms from CAD > Place Rooms .... rooms placed where the CAD has room numbers; preview, one undo
  Rooms from CAD > Tag Rooms ...... tags untagged rooms in the plan view
  Rooms from CAD > Check Rooms .... rooms not enclosed or not placed, and why
  Rooms from CAD > Delete Unplaced  deletes rooms that are not placed, project-wide; list first, one undo
  AutoCAD: Poche > Rooms to Revit  (POCHEROOMS) writes the rooms file for Rooms from CAD
