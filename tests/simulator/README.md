# Revit simulator

Runs a family script outside Revit and says what would break, so Revit is only opened for a build that is clean here.

    python tests/simulator/simulate.py --out reports Part.py Host.py

Each finished family is loaded into the next script, the way you load it by hand. Add `--2d` for a Detail Item template and `--pyrevit` to run the script the way Poché does (IronPython 2.7) instead of Dynamo.

## Building a recipe

    python tests/simulator/build_family.py <recipe.json> --out reports
    python tests/simulator/in_ironpython.py <recipe.json>
    python tests/simulator/compare.py <report.json> <other.json> --family "<name>"

The first builds every family of a recipe with the engine the Poché button uses (`lib/poche_family_engine.py`), nested ones first. The second does the same in real IronPython 2.7.12, the Python Poché has inside Revit (needs the .NET 8 SDK). The third lays two runs side by side: a report against the family page's prediction, or a Revit report against the simulator's.

The engine builds 3D families, and 2D detail families made of lines, arcs, circles, fills and nested details. A fill may be hollow, slanted or have round corners, and its hatch is made from the standards. It draws its own outline, on one line style or with single sides on another or none. Where Revit takes out locks as doubles when it keeps a family, every size is tested once more. A template with its own wall and opening works too: the recipe takes over the planes at the sides of the opening. Whole circles as fills, arrays and parts that turn are refused before anything is made.

## What it never does
- It never says PASS. At best it says "no difference expected". Only a run in Revit can say PASS.
- It never guesses silently. A call without a rule stops the run and says so. A rule nobody has seen in Revit is listed under "not known yet", with what would settle it.

## Files

| File | What it does |
|---|---|
| `calls.py` | Looks up a call in the list of Revit 2025 calls and checks its inputs. |
| `standin.py` | Makes classes that look like Revit's from that list. |
| `behaviours.py` | What each call does. One rule per call, each labelled `reference`, `revit`, `seen` or `assumed`. |
| `model.py` | The family itself: planes, dimensions, locks, solids, nested parts, arrays. |
| `formula.py`, `formula_cases.py` | Revit formulas. The family page has the same in JavaScript, and both run the same cases. |
| `hosts.py` | Runs a script the way Dynamo or pyRevit would, with the traps each one has. |
| `simulate.py` | The command above. |
| `build_family.py`, `launch_engine.py` | Build a recipe with the engine. |
| `in_ironpython.py`, `ironpython/` | The same in real IronPython. |
| `compare.py` | Two runs side by side, with a score. |
| `sample_recipe.py` | A made-up recipe for the tests. |
| `failures.py` | The list of everything that broke, and the two counts. |
| `broken/` | One small broken script per past mistake. `# EXPECT:` says how it must stop: status, step, kind of fault, part of the error. |
| `make_call_list.py`, `make_templates.py` | Make the two data files below. |
| `../../lib/poche_family_report.py` | The break report, shared with the Poché button. |

## Data that is not in GitHub
Autodesk's reference and the office templates stay out of the repository, and so does everything made from them. Put these in `sources/simulator/`, or set `POCHE_SIM_DATA` to their folder:

- `revit-2025-calls.json`: `python make_call_list.py <folder with the reference .md files> <out.json>`
- `templates.json`: `python make_templates.py <out.json> <template report> ...`
- `old scripts.json` (optional): old scripts the tests run

`python tests/test_simulator.py` tests the simulator and `python tests/test_family_engine.py` the engine, which is also broken on purpose to see that each mistake is noticed. Without the data they say SKIPPED.

## When something breaks in Revit
1. Add it to the failure list: `python failures.py add <list.json> <report.json> --family "..."`.
2. Write the smallest script that breaks the same way in `broken/`, without real names or sizes.
3. Change the rule in `behaviours.py` until the script stops for the same reason, and change its label to `revit`.

## The two ways into Revit

Both start from one file that the family page makes, a build file (`dlg-build/1`: the recipe and the standards it was
checked with), and both run the same engine and save the same report.

- **The button:** `Poche.tab/Families.panel/Family Builder.pulldown/Build Family.pushbutton`. It asks, then calls `lib/poche_family_run.py`.
- **The Dynamo graph:** `python make_dynamo.py family.template.dyn` writes it. Its one Python node (`dynamo_node.py`)
  carries the files of `lib/` word for word, so there is no second copy to look after. Write it again after every
  change in `lib/`.

`tests/test_build_family.py` clicks through the button and runs the graph in the simulator, and checks that both give the
same steps and numbers.

- `lib/poche_family_settle.py` asks Revit a few formula questions first, and tries a small hollow tube when the family
  has no nested parts. Both are undone before the real build, and the answers are in the report.
- `lib/poche_family_swap.py` asks whether a nested part can be swapped for another loaded family of the same category and
  keep its locks and links. It only runs when such a second family is loaded, and is undone before the build.
- `lib/poche_family_shared.py` makes the office's shared parameters from the name, kind and id in the recipe, through an
  empty shared parameter file that is there only for a moment. The ids are never in this repository.
- When Revit refuses a dimension, lock, link or nested part, the build carries on to the end, lists every refusal and
  undoes everything. So one run in Revit shows all of them.
- `lib/poche_family_listen.py` writes Revit's own messages into the report (button only). A test can make the simulated
  Revit refuse a call or complain: `sim.deny`, `sim.posted` and `sim.window` in `standin.py`.
- `versions.code` in a report is the same for the button and the graph when both run the same files.
