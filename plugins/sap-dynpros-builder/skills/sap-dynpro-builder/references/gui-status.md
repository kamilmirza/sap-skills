# GUI status: which one

Take the first line that fits. SAP's standard status needs nothing in SE41 and looks familiar to every user.

| Screen | Status |
|---|---|
| Full-screen ALV (`CL_SALV_TABLE`) without own buttons | nothing: SALV sets it. All functions: `functions->set_all( )` |
| Full-screen ALV with own buttons | `gui.copy_standard("MAIN", [("RELEASE", "Release", "ICON_RELEASE")])` = own copy of STANDARD_FULLSCREEN (program SAPLSLVC_FULLSCREEN) plus your buttons |
| Screen without input fields, or dialog box without input checks | SAP's status by reference: `assets/standard_status.abap` |
| Normal screen with input fields | own status (docstring of `scripts/gui_status.py`); on SAP's full-screen status F4 opens no value help |
| Screen that checks input, installed with the report | own status with Back, Exit, Cancel of type `E` (docstring of `scripts/gui_status.py`) |
| Screen that checks input or has input fields, uploaded by hand | own status: the user pastes `<program>_ins.abap` into SE38 and runs it, or creates it in SE41 from the `.gui.json` |

The reason for the last two: Back, Exit and Cancel of the standard statuses are normal functions. While a field holds a wrong value or a
required field is empty, they do not get the user out.

## Full-screen ALV with the copy
```abap
table->set_screen_status( report = sy-repid pfstatus = 'MAIN' set_functions = table->c_functions_all ).
SET HANDLER list=>on_function FOR table->get_event( ).   " event added_function: e_salv_function = 'RELEASE'
```
Own buttons get free keys from F7 on. Classic lists (`REUSE_ALV`, `CL_GUI_ALV_GRID` full screen): copy status `STANDARD` of `SAPLSLVC` or
`STANDARD_FULLSCREEN` of `SAPLKKBL` with the parameters `program` and `status` of `copy_standard`.
Seen with the `SAPLKKBL` copy plus one own button: sort, filter and Back worked, and the own button reached the program.

## Standard status on a normal screen
Copy the module and its data from `assets/standard_status.abap`. It switches the ALV functions off, which a normal screen cannot carry out.
Key F4 of `STANDARD_FULLSCREEN` (in `SAPLSLVC_FULLSCREEN` and `SAPLKKBL`) is the ALV function `&F4`: on an input field it opens no
value help, excluded or not (seen; `STDPOPUP_FULLSCREEN` has no `&F4`). A screen with input fields takes an own status.
Handle `&F03`, `&F15`, `&F12` (and `&DATA_SAVE`, `&IC1` when used) in user_command; `check.py` looks for the first three. Your own functions become buttons on
the screen. Any title without SE41: `SET TITLEBAR '003' OF PROGRAM 'SAPLKKBL' WITH title.`

Seen with the standard status keys: no dump; the program received `&DATA_SAVE`, `&F03`, `&F15`, `&F12`, `&IC1` (F2 and double-click),
`&OLX`, `&OPT`, `&CFI`, `&AUF`; excluded entries cannot be selected; after Enter `ok_code` is empty and `sy-ucomm` keeps the previous code.

## Save button
A Save function on key 11 shows as the disk icon in the standard toolbar, not in the application toolbar, even when it is listed in
`toolbar` (seen).

## Function types and texts
`gui.function(code, text, type=...)`: blank normal, `E` exit command, `S` system, `T` the code is a transaction: pressing it leaves
the program and starts that transaction (seen with SU3). Type `P` and texts set at runtime are not supported: the installer writes
static texts. `icon=` shows the icon, `info=` appears as tooltip. Titles take `&1` ... `&9` from `SET TITLEBAR 'T' WITH a b` (seen).

