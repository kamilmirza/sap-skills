# Getting it into SAP

Order: 1. create and activate the program, 2. create, activate and run `<program>_ins` once, 3. run the program, 4. delete `_ins`.
The installer adds; what exists stays (`EXISTS`). Replacing follows `references/special-cases.md`, "Something with the same name exists".
Creating a program: check first that the name is free: vsp `deploy_from_file` overwrites it; `arc1_put.mjs` stops with EXISTS unless `--replace` is given.

| You have | Program and installer | Run it |
|---|---|---|
| ARC-1 (`SAPWrite`, `SAPActivate`) | create PROG in `$TMP`, activate | SA38 through SAP GUI scripting or the Web GUI if you can drive one, otherwise ask the user to press F8 |
| vsp (`deploy_from_file`, `execute_abap`) | `system deploy_from_file` reads the local file | `SUBMIT <program>_ins AND RETURN.` |
| ADT / Eclipse, SE38 | paste | F8 |
| Nothing | give the user both files | user: SE38 create, paste, activate, F8 |

vsp needs no GUI at all: `system` with `{"type": "deploy_from_file", "file_path": ..., "package_name": "$TMP"}` for both files, then
`analyze` with `type: execute_abap` to run the installer and read its list:
```abap
DATA list TYPE STANDARD TABLE OF abaplist.
DATA text TYPE list_string_table.
SUBMIT zmy_program_ins EXPORTING LIST TO MEMORY AND RETURN.
CALL FUNCTION 'LIST_FROM_MEMORY' TABLES listobject = list EXCEPTIONS OTHERS = 1.
CALL FUNCTION 'LIST_TO_ASCI' IMPORTING list_string_ascii = text TABLES listobject = list EXCEPTIONS OTHERS = 1.
RETURN_VALUE( concat_lines_of( table = text sep = ` / ` ) ).
```
This snippet works as written (seen).

Large sources: send them from the file, do not paste them through the conversation.

## Testing in SAP GUI for Windows
Only when SAP GUI scripting works for this user: the client option (Options > Accessibility & Scripting > Scripting) and the
server parameter `sapgui/user_scripting` must both allow it, and many systems switch it off. Without it, skip this section: install
by the table above and test with the user (SKILL.md step 7). The Web GUI is not covered by these scripts.
`scripts/sapgui/` in this skill's folder drives SAP GUI scripting on Windows (needs Node.js with the npm package sap-ui-automation, PowerShell,
and for `deploy.sh` and `arc1_put.mjs` an ARC-1 container in Docker; `deploy.sh` runs in bash). Without Docker or ARC-1, install by the table at the top of this file. Set `SAP_SESSION` to a free session
and `SHOTS` to an absolute folder.
- `bash scripts/sapgui/deploy.sh <build.py> <out folder> <PROGRAM> <arc1 container> [names]`: build (the build script gets the out folder as its first
  argument), check, upload both programs into `$TMP`, run the installer; it stops at the first ERROR. It also stops when the installer report
  already exists: delete it before a re-run. The optional `[names]` (e.g. `0100,MAIN` or `ALL`) goes to the installer as `--replace` and
  also replaces the program itself: only after the user agreed to replace. For a package and request use `installer.py` and `arc1_put.mjs` with their flags instead.
- Namespaced programs (`/ABC/PROG`): file names use `#` for `/` (`#ABC#PROG_0100.txt`, also the `.abap` source; this skill's rule, SE51's
  download proposes no name), the file header keeps the slashes. A prefix namespace must be reserved at SAP, with its license key entered in SE03;
  without one SAP refuses the name. A namespaced SAP screen downloaded from SE51 loaded and saved again unchanged except release and date (seen).
  Creating in a namespace is not proven: `/0CUST/ZDYN...` in `$TMP` was refused with TK103 "This syntax cannot be used for an object name" (seen).
- `lib.mjs` (stops unless `SAP_SESSION` is set; `start` enters `/nSA38`, which drops unsaved input in that session): `start(program)`, `gui('text' | 'vkey' | 'press' | 'tree' | 'shot', {...})`, `prop(id, name)`, `status()`, `menu(...)`, `sap`.
- `gui('shot', { Id: 'wnd[1]', File })` for a dialog box. A floating `cl_gui_dialogbox_container` is a separate top window and is not in
  the window shot (seen). Capture by window id (`wnd[0]`, `wnd[1]`), never by process name (`saplogon`): that picked another session's window.
- Pressing a row button by script does not set the cursor: use a double-click on the row to test it.
- `gui('resize', { Cols, Rows })` shows what a small window does to your screen.

## Transport
Ask before you write outside `$TMP`. For a real package: `installer.py <folder> --package ZMY_PACKAGE --request <request>`;
`arc1_put.mjs` takes them as `--package ZPKG --request <request>`. A new program gets one `R3TR PROG` entry in the request, which covers screens and
status (seen). Screens of an existing program are recorded as `LIMU DYNP`, the GUI status as `LIMU CUAD` (both seen with `--request`).
Check E071 (SE09) for `LIMU DYNP` and `LIMU CUAD`.

Function group screens: the program name is `SAPL<group>`; global data belongs in the TOP include. The installer finds the owner (program, function group,
customer part of an exit group) itself; `--package` is the package of that owner. For a program with an SAP name the report is called `Z<program>_INS`.

## What the installer does
Converts the file rows like SE51 Upload, checks positions, `GENERATE DYNPRO` (syntax check of the flow logic against the active
program), `RPY_DYNPRO_INSERT_NATIVE` (saves screen and short text), `RS_CUA_INTERNAL_WRITE` (GUI status and titles; it stores the complete set, so the present
one is read first and the new part added). The kernel builds
the load of the status when the program sets it, SE41 is not needed.

| Line in the list | Meaning |
|---|---|
| `ERROR ... element` + name | overlap, touching, or outside the screen; `check.py` finds most of them earlier |
| `ERROR ... flow logic line n` | module missing, program not active, wrong statement |
| `ERROR ... not saved` | no change authorization or transport needed |
| `LOCKED ...` | someone (the user named in the line) has that screen or GUI status open in change mode in SE51, SE41 or SE80; nothing changed. Ask them to close it, then run the installer again |
| `EXISTS ...` | it is there already and was not changed: ask the user |
| `WARN function` | the program has this function code with another text or type, and keeps it; use another code |
| `ERROR program ... package` | wrong `--package`, nothing was changed |
| `ERROR GUI` | function in a status that is not defined |

## SE51 by hand
Prepare the files with `scripts/upload_files.py` (`references/special-cases.md`), otherwise text fields turn input into capitals. SE51, program, number, Create (short text, type), Utilities > Upload, choose `<PROGRAM>_<number>.txt`, Save, Activate. A template screen
(`no_execute`) reports "Template dynpros cannot be generated": choose "Activate despite syntax errors".
The graphical Screen Painter opens these screens (display seen). A screen with a splitter falls back to the alphanumeric editor:
"Element SPLIT ... is a splitter control; cannot be processed" (seen).

## Problems at run time
| Symptom | Cause |
|---|---|
| Field stays empty or input is lost | variable not global, name differs, TABLES missing, CALL SUBSCREEN missing in PAI |
| Toolbar empty | status not set in PBO of this screen, or installed for another program |
| F4 calendar does not open | built-in `TYPE d` |
| Table control does not scroll | `LOOP WITH CONTROL` without an itab and `-lines` not set |
| Dump DYNPRO_NOT_FOUND | screen not installed, or wrong program in INCLUDING |
| Dump DYNPRO_FIELD_CONVERSION | element type or length differs from the ABAP type; "Sign lost": `sign=True` missing |
| Control area stays empty | container name differs, or created in a module that does not run |
