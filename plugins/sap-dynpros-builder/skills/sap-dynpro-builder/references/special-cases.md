# Special cases

## The program exists already
1. **Look before you design.** Read the source with its includes, and list what is there:
   `SELECT dnum FROM d020s WHERE prog = 'ZPROG'` (screens) and
   `SELECT DISTINCT obj_code FROM rsmptexts WHERE progname = 'ZPROG' AND obj_type = 'C'` (statuses). Take free numbers and new names.
   In an SAP standard program (screen exit, enhancement) use the range in SKILL.md step 1: SAP Note 16466 reserves it for customers, lower numbers can be overwritten by an upgrade.
2. **Folder:** save the source as `<program>.abap` and each include beside it under its own name (unchanged, the checker reads all `.abap` files).
   Put your part in one more file, `<program>_additions.abap`: declarations, modules, forms. `build.py` copies all of them to `out/`.
   Name what the program has already: `check.py <folder> --existing 0100,MAIN,T01` (screens, statuses, titles), and the same `--existing` for `installer.py`.
3. **Fit in:** use the program's OK code field (`s.okcode("GV_OKCODE")`), its naming and its way of ending. A module with the same name must not
   exist twice. If the program has no cursor modules, `assets/cursor_modules.abap` belongs to the additions.
4. **The user's source is theirs.** Hand over the additions and say where each part goes. Change the program yourself only when the user says so, and
   show the change first.
5. **A new button on their screen** needs a status that holds it. Theirs stays; copy it under a new name:
   `gui.copy_standard("MAIN_NEW", [("DETAIL", "Details", "ICON_DETAIL")], program="ZPROG", status="MAIN")`. The user then changes their
   `SET PF-STATUS` to the new name and adds a WHEN for the code. A pushbutton on the screen, or the cursor modules, would change their screen: ask first.
6. If a report `<program>_INS` exists, it is not yours: pass `--name` with a free name that ends in `_INS`.
7. Activate the program with the additions, then run the installer with the right `--package` and `--request`.

## A screen in an SAP standard program
The customer exits have a place for it: function group `X...`, program `SAPLX...`, already calls the empty customer includes. No SAP code changes.
1. Find the group: `SELECT area FROM enlfdir WHERE funcname = 'EXIT_...'`. Look what is there before you add anything: screens (`d020s`), includes
   `ZX<group without X>...` (`trdir`) and projects (`modact`). Another project's code in them is not yours: ask.
2. Screen `Screen("SAPLXWWG", "9001", ...)`. The ABAP goes to `ZX..TOP` (data), `ZX..U01` (the exit's code, with the CALL SCREEN) and `ZX..ZZZ` (modules and
   forms). Create them in this order: with ARC-1, `node scripts/sapgui/arc1_put.mjs <container> ZXWWGTOP out/zxwwgtop.abap "<text>" --include`;
   without it, the user creates them in SE38 or SE80 and pastes the files.
3. Install as usual. The installer registers the customer part of the group (`FUGX`) in your package when it is the first object there.
4. Test through the SAP code path (the transaction, or the SAP form that holds `CALL CUSTOMER-FUNCTION`): it runs the exit only while
   its CMOD project is active (seen). A direct `CALL FUNCTION 'EXIT_...'` runs the include even with the project inactive, so it proves
   nothing about the switch (seen).
5. A syntax error in one include stops the whole exit group: an error in the include of exit 002 made exit 001 dump `SYNTAX_ERROR` in
   `SAPLX...` (seen). Activating the include alone did not report the error (ADT): syntax-check the function group right after.
A program without such an exit needs a modification or an enhancement: tell the user, do not do it on your own.

## Screens in a function group (external subscreen)
`Screen("SAPL<GROUP>", "0100", ...)`, then `installer.py` with a `sapl<group>.abap` in the folder that holds the modules of its screens (the code for its includes), upload
and run `ZSAPL<GROUP>_INS`; not `deploy.sh`. Write the TOP include with ARC-1 `SAPWrite` (type INCL, group; `arc1_put.mjs` refuses it) or in SE80.
The caller passes data through function modules: one before `CALL SUBSCREEN area INCLUDING 'SAPL<GROUP>' '0100'` in PBO, one after
`CALL SUBSCREEN area` in PAI (seen).

## Something with the same name exists
The installer reports `EXISTS screen 0100`, `EXISTS status MAIN` and leaves it as it is. **Then ask the user**, in one question that names each object:
keep it and use a new name (recommended), or replace it. Only after a clear yes: `installer.py <folder> --replace 0100,MAIN`, with exactly the names the
user agreed to. A replaced screen or status is gone: offer to download the old screen in SE51 first. `--replace ALL` is for a program that you
created yourself in this conversation. The same question comes before you overwrite an existing program or a file of the user. What you created yourself in this conversation needs no question.

## The user uploads the screens by hand
1. Status: the standard one by reference, see `references/gui-status.md`; then nothing needs SE41.
2. `python scripts/upload_files.py <folder>` lists the data elements whose case rule must be in the file. Read the rule from the system with the query it prints (the domain's
   lower-case flag, `DD01L`); without access, ask the user to run it. Never guess the rule.
3. `python scripts/upload_files.py <folder> --lower TEXT40,MAKTX` writes `upload/` with one file per screen and `STEPS.md` for the user.
4. Give the user the `.abap`, the files and the steps. The program must be active before a screen is.

## As few screens as possible
Count first and tell the user the number. In this order:
- **Popups:** confirm with `POPUP_TO_CONFIRM`, show a table with `CL_SALV_TABLE` and `set_screen_popup`, messages the same way (both seen working from PAI). No own dialog screen.
- **Lists:** full-screen ALV needs no screen. ALV beside fields: `CL_GUI_DOCKING_CONTAINER`, no element needed.
- **Everything on one screen:** header on top, table control or custom control below, blocks under each other within 29 lines.
- **Fields for one case only:** same screen, switched by `LOOP AT SCREEN` and screen groups. With compression a whole line hidden with `active = 0` disappears and the lines below move up; a line with something still visible
  stays; nothing shifts sideways.
- **Tabs cost one screen each,** collapsible blocks one per combination. Leave both out unless the user asks for them; then say what they add.
- **A detail of the marked row** goes below the table on the same screen.
