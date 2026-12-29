# Poché build rules

Read this before writing or changing any Poché tool. Each rule exists because something broke.
The rules marked **tested** are enforced by `tests/test_scripts.py`: a tool that breaks them fails the tests.

## 1. IronPython traps (pyRevit runs Poché in IronPython 2.7)

| Rule | Why | Enforced |
|---|---|---|
| Read element names with `name_of(el)` from `lib/poche_names.py`, never `el.Name`. Setting a name (`view.Name = ...`) and `param.Definition.Name` are fine. | IronPython raises `AttributeError: Name` on some elements, element types above all (RevitLinkType broke Sheet Clash, 10 Dec 2026). | **tested** |
| A tool that calls `name_of()` imports it at the top of the file (`from poche_names import name_of`), after the docstring, never inside it. | An import pasted into a docstring is just text: `NameError: name_of` (Rename Views, 10 Dec 2026). | **tested** |
| Never `DB.Element.Name.GetValue(...)`. | `'getset_descriptor' object has no attribute 'GetValue'` (Check Rooms, Dec 2026). | **tested** |
| Read `PrintManager.ViewSheetSetting` only after `PrintRange = PrintRange.Select`. | Revit throws "only available when user choose Select of Print Range" (Create from Revision). | **tested** |
| No f-strings, no `print(..., end=)`, no `nonlocal`, no type hints. Use `u"..."` for text and `%` formatting. | IronPython 2.7 is Python 2. | review |
| `T` is protected in AutoLISP; in Python avoid shadowing `id`, `type`, `str`. | Past bugs. | review |
| Element ids as text: `el.Id.ToString()`, not `IntegerValue`. | `IntegerValue` is deprecated in Revit 2024+. | review |
| An `ElementId` from saved data: `doc.GetElement(unique_id).Id`, not `ElementId(int(text))`. | The whole-number constructor is the old one; without it IronPython can't choose between the others. | review |
| Writing files: `io.open(path, "w", encoding="utf-8")` and write `u""` text (wrap `json.dumps` in `u"" + ...`). | Python 2 str/unicode mix-ups. | review |
| `json.dumps(..., ensure_ascii=False)`, always. | The default (ASCII) form stops with a UnicodeDecodeError in IronPython on a name with an accent (found in Survey Types, 29 Dec 2026). | review |
| A room at a door: `door.get_ToRoom(phase)`, never `door.ToRoom[phase]`. | `ToRoom` alone is a property too, so IronPython indexes the last phase's room (same shape tried in real IronPython). | review |

## 2. Revit API

- Check every API call against `sources\` (dll2llm Revit API 25.5) and list them in the script header with the file each was checked in.
- Changes to the model: a preview first, then **one** transaction, one undo step. Roll back on any error and say "Nothing was changed".
- Never call `script.exit()` after a commit: pyRevit then answers Revit with Cancelled, and Revit takes back everything the click did, also what was committed. Let the script run to its end (the plan swing, 29 Dec 2026).
- Read-only tools never open a transaction (Sheet Clash Quick Check, Survey, Check Rooms).
- Link documents are read-only. Key anything from a link by model identity + `UniqueId`.
- Name models after their central file, never the local copy (its title ends in the user's name).

## 3. Poché UI

- Dialogs only from `lib/poche_dialogs.py` (`choose`, `pick`, `ask_text`, `fill_in`, `confirm`, `notice`). Never TaskDialog, SelectFromList, CommandSwitchWindow or `forms.ask_for_string`.
- Results in the Poché output window via `lib/poche_ui.py`.
- Every button's `__doc__` has three parts: what it does, "Use when:", "Changes in the model:".
- Style: `claude/Poche_Style_Guide.md` (line, not fill; one material colour per section).
- Knowledge, not people: no client names, user names or credentials in tools, files written, samples or screenshots.

## 4. Before shipping

```
python3 tests/test_scripts.py      # the rules above
for t in tests/test_*.py; do python3 "$t"; done
node tests/test_engines.js         # Sheet Clash page engines
```
Then commit, bundle, and update the copy in `C:\Users\<you>\...\Poche.extension`.
New trap found? Add a row here, add a check to `tests/test_scripts.py`, and add it to the About page.
