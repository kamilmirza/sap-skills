---
name: sap-dynpro-builder
description: Use when someone wants a classic SAP GUI screen (dynpro) created, changed, copied, repaired or explained - module pool, CALL SCREEN, popup or dialog box, table control, tabstrip, subscreen, screen exit or customer subscreen in a standard transaction (CMOD), splitter, step loop, ALV grid or tree inside a screen, GUI status or PF-STATUS without SE41, a Screen Painter (SE51) upload or download file - also when they only say "add a popup to my report" or "build a transaction like ME21N", or when a dynpro loses input, jumps with the cursor, turns text into capitals or shows an empty control. Not for Fiori, Web Dynpro, or plain selection screens (PARAMETERS / SELECT-OPTIONS), which ABAP generates itself.
---

# SAP dynpro builder

A dynpro is data: a header, one row per element, flow logic lines. `scripts/screen_file.py` writes those rows with the
exact bytes SAP uses, so you describe the screen in Python and never draw it. Tested on SAP_BASIS 758 (S/4HANA 2023) and 755 (S/4HANA 2020),
in SAP GUI for Windows and the Web GUI. "(seen)" means tested live in SAP GUI for Windows; a fact seen only in the Web GUI, or one that
differs there, says so.

You need Python 3 where you work (build, check, preview, installer). On the SAP side a user who may create programs is enough. Tools that
reach SAP (ARC-1, vsp, SAP GUI scripting, a browser on the Web GUI) are optional: use what this user has, and where none fits, give the
user the files and the steps. Table reads written as `SELECT ...` work with any SQL tool you have, otherwise in SE16.

## Hard rules
1. **Development systems and `$TMP` only**, unless the user names another package and a transport.
2. **What exists stays** until the user agrees to replace it: look before you write. How: `references/special-cases.md`, "Something with the same name exists".
3. **A clean check, a preview or an activation is a candidate, not a result.** Say "works" only for what was seen on the running
   screen. Name everything else as not tested.
4. **ABAP style is yours** (Clean ABAP, the user's rules). This skill holds only what is special about dynpros.

## Which case?
Read `references/special-cases.md` first when the program exists already, when the user wants to upload the screens by hand, or when they want as few
screens as possible. The workflow below is for a new program and stays the frame for all of them; a manual upload replaces step 6.

## Workflow
Work in one folder per program. Copy `assets/example/`: a complete program, every function tested on SAP_BASIS 758 and 755, with header fields, tabstrip, table control, ALV grid,
dialog box, GUI status and cursor modules.

1. **Plan.** List every screen (number, type normal / subscreen `I` / dialog box `M`, size), and for every input field its data element,
   for every function its code. Choose the GUI status with `references/gui-status.md`: SAP's standard one unless the table says otherwise. One normal screen plus subscreens beats many full screens.
   Numbers in your own program: main screens 0100, 0200 ...; the subscreens of 0100 are 0110, 0120 ... (inner ones 0111); dialog boxes from 0900. Not
   0000 (leaves the screen) and not 1000-1010 (selection screen, table maintenance). [checked] In a program that exists, its own numbering comes first; in an
   SAP standard program use 9001-9999. [checked]
   Write the plan into your reply (a table is enough) before any code, so the user can correct it.
   *Done when the plan is in your reply and each requested function has a screen, an element and a function code.*
2. **Write `build.py`** with `Screen` and `Gui` objects; as in the example it writes to `out/` and copies the `.abap` there. `<folder>` below is that `out/`. Read `references/elements.md` first.
   *Done when it runs and writes one file per planned screen.*
3. **Write `<program>.abap`.** Read `references/flow-logic.md` first, and `references/controls.md` for ALV, tree, editor or splitter.
   *Done when every MODULE of the flow logic exists.*
4. **Check:** `python scripts/check.py <folder>`. *Done at 0 errors, with a reason for each WARN that stays* (an unhandled function code is
   fine for the Continue or Cancel of a dialog box that its module treats as "anything else").
5. **Look:** `python scripts/preview.py <folder>`, open each PNG (made when Chrome or Edge is installed; otherwise the SVG). *Done when nothing is cut, crowded or out of line; install only after this.*
6. **Install.** Read `references/deploy.md`. Activate the program, run `python scripts/installer.py <folder>` (it runs check.py first and writes nothing while there are errors), put `<program>_ins.abap` into SAP and
   run it. *Done when each line of its list starts with OK, or is a `WARN` you can explain.* `EXISTS` means: not touched, ask the user. `LOCKED`: open in change mode by the user named, not touched. To change a screen that you installed
   yourself in this conversation, edit `build.py` and use `installer.py <folder> --replace <number>`.
7. **Test on the running screen** with the list below. Drive it yourself only if you have a working route: SAP GUI scripting (on
   in the user's SAP GUI options and allowed by the server parameter `sapgui/user_scripting`) or a browser on the Web GUI. Many
   systems have neither: then give the user the list with the steps, and report each line as the user's answer or as not tested.
   *Done when your reply holds the test list for this program, each line marked as seen, as the user's answer, or as not tested.*
8. **Transaction code,** when the user wants one: in SE93 create a report transaction for the program (seen: `/n<code>` started it). A dialog
   transaction (program + screen 0100) also works, for a module pool (type M, set in SE38 attributes: ARC-1 creates type 1) and
   for a report (seen). It runs no report events (`INITIALIZATION`, `START-OF-SELECTION`): initialize in `LOAD-OF-PROGRAM`,
   `DATA ... VALUE` or PBO. *Done when `/n<code>` starts the program, or it is reported as not tested.*
9. **Clean up:** delete the installer report (ARC-1 `SAPWrite` delete PROG `<program>_INS`, or SE38). *Done when no object is inactive
   (`SELECT obj_name FROM dwinactiv WHERE uname = ...` lists screens too) and ST22 (or table `SNAP`) shows no new short dump.* ARC-1
   `SAPDiagnose` dumps missed dumps several times: check ST22 or `SNAP` as well.

### Test list
- [ ] Each program and each subscreen opens, tab titles included
- [ ] Every function does its work on the right row
- [ ] Typed values stay after Enter, a button and a tab change, in every open tab
- [ ] The cursor stays on its field after Enter and a tab change, returns to it after a button, and Enter does not press the button again
- [ ] Text keeps lower case where the data element does, keys turn into capitals
- [ ] Wrong input: message, the field stays open, Back still leaves
- [ ] F4 on each field that offers it
- [ ] Empty table, locked row, nothing marked
- [ ] The main areas are fully visible on a normal window (29 lines, see the layout guide)

To change or copy an existing screen that you did not build here, download it in SE51 (Utilities > Download), then:
```python
s = Screen.load("ZOLD_0100.txt", program="ZNEW")          # program / number only to copy it
s.find("ORDER-DATE")[0][COLUMNS["GRP1"]] = "MOD"          # change one attribute of one element
s.field("ORDER-NOTE", 12, 20, "C", "CHAR", 40)            # add an element as usual
s.write(OUT)
```
The meaning of every column is in `references/file-format.md`; `preview.py` draws the downloaded file.

## Rules
Each of these failed in a real system. `check.py` finds those marked [checked].

**Fields**
- **Type every field with a data element** (`matnr18`, `maktx`, `ekgrp`), with the length of the element on the screen. The installer reads its
  domain and sets upper or lower case from it; for `TYPE c` nobody knows the rule. [checked] Check that each one exists on the target
  system (`SELECT rollname FROM dd04l`): `psk_hours` exists on 758 but not on 755, and the program did not activate there (seen).
- **Dates `TYPE sy-datum`, times `TYPE sy-uzeit`:** the built-in `d` and `t` get no F4 calendar. [checked]
- **Screen fields are global** and named like the element. For `ITEM-TEXT` declare a structure `item` with a component `text`: a component with
  another name leaves the field empty without a message. [checked] A `dictionary_field` also needs `TABLES <table>.` [checked]
- **Numbers that can be negative need `sign=True`** with `digits` and `decimals`, or the first negative value dumps.
- **Screen texts hold no underscore:** SAP shows it as a blank, so `screen_file.py` refuses `_`.

**Cursor**
- `write()` adds the modules `cursor_window`, `cursor_input` and `cursor_output` to the flow logic; copy them, `FORM remember_cursor` and their data from
  the example. The cursor then stays on the field the user left, and returns to it after a pushbutton (seen). Group 4 of a pushbutton is taken (`BTN`).
- To move the cursor yourself (scan fields, new line), write the target into the memory: `cursors = VALUE #( ( dynnr = '0110' field = 'ITEM-QUANTITY'
  line = 3 ) ).` A `SET CURSOR` in the main screen does not reach a field in a subscreen. `OFFSET` places the caret only in an empty
  field (SAP's `DEMO_DYNPRO_SET_CURSOR`); in a filled field SAP GUI for Windows put it at the text end (seen on 755 and 758).

**Flow**
- **Back, Exit and Cancel have function type `E`** and a `MODULE ... AT EXIT-COMMAND`, or the user is locked in by a wrong value. SAP's
  standard statuses have no type `E`: `references/gui-status.md`.
- **Copy `ok_code` and clear it** at the start of user_command, or the next Enter repeats the function.
- **Every subscreen area needs `CALL SUBSCREEN` twice:** with INCLUDING in PBO, without in PAI. [checked] For a tabstrip in an area, include its host
  screen, not the tab's content.
- **Subscreens have no OK code and no AT EXIT-COMMAND.** Their buttons arrive in the main screen's user_command. What depends on the cursor
  (`GET CURSOR LINE`, `AT CURSOR-SELECTION`) works only on the screen that holds the element. In a subscreen's modules
  `SET PF-STATUS`, `SET TITLEBAR`, `SET SCREEN`, `LEAVE TO SCREEN` and `LEAVE SCREEN` give an E message and the program ends; `CALL SUBSCREEN`
  inside `LOOP` or `CHAIN` does not install (`check.py` reports it). Subscreens shown together share one variable per element name:
  the last PAI wins, so keep names unique (seen).
- **Every `LOOP` in PBO needs one in PAI.** [checked for table controls] Write back with `INDEX control-current_line` in a table control and `INDEX cursor_variable`
  in a step loop with `CURSOR` (the runtime moves it).
- **One row, one writer.** A detail block writes only its own fields of the row (`MODIFY items FROM detail INDEX n TRANSPORTING text`); fields that the
  table shows too go in a `CHAIN ... ON CHAIN-REQUEST`. The table loop in turn names its columns: the work area still holds another row's values for
  components that are not on the screen. Fill the detail from the row again in PBO.
- **Data declared inside a MODULE is global**, inline `DATA(...)` too: the same inline `DATA(x)` in two modules fails activation with `"X" was already declared`.

**Controls**
- **`LOOP AT itab WITH CONTROL`** scrolls through all rows by itself; set `control-lines` in PBO only for `LOOP WITH CONTROL` without an itab (seen).
- **Create containers and grids once** (`IF grid IS NOT BOUND`). Refresh a grid only after its first display: an earlier refresh ends the program.
- **Tabs at the top:** SAP GUI for Windows draws no titles at the bottom. [checked]
- **Check dialog box input in a `CHAIN`:** details in `references/flow-logic.md`, "Checks".

## Layout guide

A maximized SAP GUI for Windows on 1920x1080 shows 29 full lines (`sy-srows` 29) and 210 columns, wider than a fixed 27 x 120 screen. The designed size of a resizable element is its
**maximum**: it shrinks to the window, it never grows beyond the design. So draw the main area big (screen `size=(60, 200)`,
tabstrip to the bottom right) and pass `resize=True` to the tabstrip, subscreen area, table control or custom control and to
the area inside it. Subscreens that should grow need the big `size` too. Put buttons above or beside such an area, not below:
on a normal window the lower part is cut off. Stacked blocks (header, items, details) need fixed heights that
add up to 29 lines, and no `resize=True` on a block that has another block below it: SAP would shrink the lowest block to one line. Dialog boxes and plain forms stay fixed.

Screen positions are characters: line 1-based, column 1-based. Labels at column 2-3,
fields at a common column (20 or so), second column of fields from 60. Labels with `label=True`. Frames are drawn around
elements: leave one line and one column free inside. Two elements in one line need a free column between them. A dialog box is as small as its content. Put the most used functions
on the application toolbar, the rest into menus.

## References

| Read | When |
|---|---|
| `references/elements.md` | writing `build.py`: every element call, with sizes and the matching ABAP |
| `references/flow-logic.md` | PBO, PAI, checks, F1 / F4, table control, step loop, lists, dynamic screens |
| `references/controls.md` | ALV grid, tree, text editor, HTML, splitter and docking containers, events |
| `references/gui-status.md` | choosing the status: SAP standard, copy with own buttons, own |
| `references/special-cases.md` | existing program, something exists already, manual upload, fewest screens |
| `references/deploy.md` | getting program and screens into SAP, transports, SE51 by hand, problems |
| `references/file-format.md` | reading or repairing a raw Screen Painter file byte by byte |
