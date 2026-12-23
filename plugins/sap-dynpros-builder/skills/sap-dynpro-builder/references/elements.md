# Elements: what to call and what the ABAP needs

`s = Screen(program, number, description, kind=" ", size=(27, 120), ...)`; kind `" "` normal, `"I"` subscreen, `"M"` dialog box.
All positions are `line, col`, 1-based. Header options (SE51 tab Attributes), each seen in SAP GUI for Windows and checked against SAP's F1 texts
(data element documentation SCRH*, SCRP*) and the ABAP keyword documentation:

| Option | Default | What it does, and when |
|---|---|---|
| `size=(lines, cols)` | 27 x 120 | Editing size, the largest the screen can be. Bigger than the window: SAP adds scrollbars. "Occupied" is computed |
| `next_screen` | itself | Taken after **every** PAI that sets no other screen, so with 0200 here each Enter leaves 0100. `LEAVE SCREEN` goes there too. Keep the default and use `LEAVE TO SCREEN n` |
| `group` | blank | 4 characters in `sy-dyngr` during PBO and PAI: one module can treat several screens alike (`IF sy-dyngr = 'HEAD'`) |
| `cursor` | first input field | Element that gets the cursor at every display, also after Enter. The cursor modules of this skill win over it once the user has moved the cursor |
| `hold_data` | off | Enables System > User Profile > Hold Data / Set Data / Delete Data: what the user held is filled in again on the next display in this logon, also after restarting the program. Off: the menu entry is disabled. Set Data also makes the held fields read-only. `SET HOLD DATA ON` in PBO does the same as the attribute. Set it on the main screen; Hold and Set act on the screen that has the cursor, so with the cursor in a subscreen only the subscreen's fields are held. For entry screens that are filled the same way often |
| `keep_scroll` | off | A screen larger than the window keeps its scroll position after Enter; without it SAP scrolls back to the top. An error or warning message still scrolls to its field. The position wins over the cursor: after Enter the cursor field can stay out of view, so put the static cursor on a field near the top. For long forms |
| `no_toolbar` | off | Hides the application toolbar even when the status has buttons there, in SAP GUI for Windows only, and the screen moves up into the free space; the Web GUI (Fiori theme) still shows the buttons. The functions stay in the menu and on their F-keys. For screens that put their buttons on the screen |
| `compress=False` | compression on | With compression a line whose elements are all hidden (`screen-active = 0`) disappears and the lines below move up. An input field counts as hidden only with `active = 0`. Off: the empty line stays, the layout never moves |
| `fiori_enlargement=False` | on | Fiori: Zoom-In Off. SAP GUI for Windows with the Horizon theme stretches tabstrips, subscreens and table controls (a table control was 1864 px wide, 370 px with zoom-in off); with the older SAP GUI theme nothing stretched. Web GUI stretches table controls, and with zoom-in off the tabstrip frame stays full width there. Plain fields and columns never stretch |
| `no_execute` | off | Template screen: never generated, never runs. `CALL SCREEN` on it dumps with DYNPRO_SYNTAX_ERROR, so never call it |
| `ctmenu` | blank | Context menu of the screen: `references/flow-logic.md`. Names are upper case: a lower-case name never calls the FORM (`screen_file.py` upper-cases them) |

Not here: type selection screen (ABAP generates it), original language and package (the installer takes those of the program).

## Text and fields
| Element | Call | ABAP side |
|---|---|---|
| Label | `s.text("T_NAME", 2, 3, "Customer", label=True)` | none; name must be unique |
| Heading | `s.text(..., bright=True)` | |
| Text with icon and quick info | `s.text("T_HINT", 2, 60, "Hint", icon="0S", quickinfo="Why")` | |
| Input field | `s.field("ORDER-NUMBER", 2, 20, "C", "CHAR", 10)` | global variable, same name |
| Output only | `output_only=True`, `bright=True`; the case rule applies to output too | |
| Required | `required=True`: blocks every function that is not type `E` | |
| Required for one function only | `recommended=True` (SAP attribute required = 2) shows the mark and gives no message on an empty Enter; check the field in that function | `MESSAGE ... TYPE 'S' DISPLAY LIKE 'E'`, cursor on the field |
| Lower case | nothing: the installer takes it from the data element | `TYPE maktx` keeps it, `TYPE matnr18` does not; `lowercase=True` only for `TYPE c` |
| Long text in a short field | leng 60, `visible=20` (scrolls) | variable with the full length |
| Password | `invisible=True` | |
| Date / time | `"D", "DATS", 10, f4_button=True` / `"T", "TIMS", 8` | `TYPE sy-datum` / `TYPE sy-uzeit` |
| Integer / number string | `"I", "INT4", 11` / `"N", "NUMC", n` | `TYPE i` / `TYPE n LENGTH n` |
| Amount with currency | `"P", "CURR", 18, ref_field="ORDER-CURRENCY"` | packed number; currency in another field. CURR and QUAN need `ref_field`, or the installation fails (`currency field is not specified`). The amount is converted with the currency the program holds when it arrives: put the amount in a `FIELD` statement or place the currency before it on the screen, otherwise 1000 JPY showed as 100,000 (seen) |
| Number, may be negative | `"P", "DEC", 13, digits=9, decimals=2, sign=True` | `TYPE p LENGTH 5 DECIMALS 2` (digits = 2 x length - 1) |
| Quantity with unit | `"P", "QUAN", 15, ref_field="ITEM-UNIT"` | |
| Dropdown | `dropdown="FCODE"` (or `""`), leng 20 or more, `lowercase=True` for mixed-case keys | `VRM_SET_VALUES` in PBO with id = field name |
| Own F4 | `input_help="permanent"` | `PROCESS ON VALUE-REQUEST`, see flow-logic.md |
| Search help | `search_help="H_T001"` + `s.search_help_parameter(field, shlp_field)` | check which column comes back; an own F4 is more predictable |
| Conversion exit | `conversion_exit="ALPHA"` | |
| Screen group (fields, texts, choices, buttons, custom controls) | `groups=("MOD", "", "", "")` | `LOOP AT SCREEN` |
| Dictionary field | `s.dictionary_field("SPFLI-CARRID", 3, 18, "C", "CHAR", 3, flg3="84")` | `TABLES spfli.`; `84` = foreign key check, `80` = none |
| Dictionary label | `s.dictionary_text("SCARR-CARRID", 3, 3, "Airline", 16)` | |
| Status with icon | `s.status_icon("STATE", 2, 60, 40, 20)` | `TYPE c LENGTH 40`: `'@08@ Released'` (08 green, 09 yellow, 0A red) or the result of `ICON_CREATE` |

A foreign key check needs a Dictionary field with a check table, such as `SPFLI-CARRID` (wrong value: `Entry Q9 does not exist in SCARR
(check entry)`). `SCARR-CARRID` has none, and the installation fails (`Field "SCARR-CARRID" is not defined in ABAP Dictionary`).

A `dictionary_field` is ready for input unless `fmb1="30"` is passed. CURR / QUAN from the Dictionary:
`dictionary_field("VBAP-NETWR", 5, 20, "P", "CURR", 20, flg3="88", fmb2="00", aglt=15, adez=2, didx=20, wnam="VBAP-WAERK")`.

## What was seen on the screen
- **Dropdown:** the closed field shows only the field length, so longer text is cut. Without lowercase, a mixed-case key (`Abc`) comes back
  in upper case, matches no entry, and SAP adds an extra entry: set `lowercase=True` for mixed-case keys.
- **`right_justified`:** only values the user types show right-justified; a value set by the program shows left.
- **Seen working:** `right_justified`, `lead_zeros`, `star_entry`, `no_reset`, `invisible`, `input_help` (none, temporary, permanent),
  `f4_button`, set/get parameter, `recommended`, scrollable fields, `dropdown_key`, `conversion_exit`, `search_help`, `ref_field`, `sign`,
  checkbox `button_right`, `dblclick`, icon and quick info, info button.
- Seen in SAP GUI (Blue Crystal and Horizon, English and Arabic logon) and Web GUI:
  - `fixed_font`: monospace text, only on a lower-case field (upper-case-only input fields are fixed font anyway).
  - `dropdown_abap`: the list shows only what `VRM_SET_VALUES` gives; without it the list is empty (the plain dropdown shows the domain values).
  - `no_template`: `!` is kept as a character (without it, `!` at the start clears the field).
  - `label_right`: the text becomes the label of the element on its left (Web GUI shows it greyed like a label).
  - `ltr`: only in an RTL logon (Arabic) SAP GUI wraps the value in U+200E; the program receives the same text and the screen looks the same.
- **Stored, no effect seen** in any of these front ends: `bidi` (control characters came through with and without it), `two_dimensional`
  (all reachable themes draw fields flat), `with_icon` (`@08@` shows as an icon in an output field without it too), `composite`.
- Logon language without screen texts: an Arabic logon shows the original-language (English) texts; menus and SAP texts come in Arabic,
  the layout is not mirrored.

## Buttons and choices
| Element | Call | ABAP side |
|---|---|---|
| Pushbutton | `s.pushbutton("B_ADD", 14, 1, "@17@ Add", "ADD", quickinfo="Add a line")` | function code in user_command |
| Exit button | `function_type="E"` | `MODULE ... AT EXIT-COMMAND` |
| Button with variable text | `s.push_template("BUTTON_TEXT", 14, 1, 30, "TOGGLE", icon=True)` | `TYPE c`, as long as the element: pass `ICON_CREATE` a short `info`, without it the icon's own long quick info is added, the result does not fit and the old text stays |
| Checkbox | `s.checkbox("ORDER-URGENT", 4, 60, "Urgent", fcode="")` | `TYPE abap_bool` |
| Radio buttons | `s.radio_group([("BY_AIR", "Air"), ("BY_SEA", "Sea")], 4, 60)` | one `TYPE abap_bool` each, one of them 'X' |

Icons by name (`ICON_SYSTEM_SAVE`); the code is the two characters between the @ signs (`@2L@`). All icons of the system are in
table `ICON` (`SELECT name, id FROM icon WHERE name LIKE '%SAVE%'`, or SE16), shown with pictures by report `SHOWICON`; the set
differs between releases, so look them up on the target system.

## Areas
| Element | Call | Flow logic and ABAP |
|---|---|---|
| Frame | `s.frame("F_HEAD", 1, 1, 106, 5, "Order")` (width, height) | elements strictly inside |
| Subscreen area | `s.subscreen_area("AREA", 7, 1, 106, 15)` | `CALL SUBSCREEN area INCLUDING sy-repid dynnr.` + PAI call |
| Tabstrip | `s.tabstrip("TABS", 7, 1, 106, 19, "TAB_AREA", [("TAB_A", "First"), ("TAB_B", "Second")])` | `CONTROLS tabs TYPE TABSTRIP.`; set `tabs-activetab` and the subscreen number when the tab's function code (= its name) arrives |
| Tabstrip paged by the GUI | `s.tabstrip_local(name, ..., [(tab, text, area)])` | one area and one CALL SUBSCREEN per tab; no round trip: a tab click runs no PAI, so checks wait for the next Enter, and back on a tab the cursor is on its first field (seen) |
| Table control | `s.table_control("ITEM_CONTROL", 1, 1, 98, 12, "Items", columns, selection="ITEM-MARK")` | `CONTROLS item_control TYPE TABLEVIEW USING SCREEN '0110'.` |
| Step loop | `s.step_loop(3, fields, block_lines=1, repeats=10, variable=False)`; `variable=True` fills the lines down to the next element or the end of the area | `LOOP` in PBO and PAI |
| Custom control | `s.custom_control("GRID_AREA", 1, 1, 98, 14)` | container object, see controls.md |
| Splitter | `s.splitter("SPLIT", 2, 1, 110, 20, ["LEFT", "RIGHT"], sash=30)`; `vertical=True` stacks the panes | `NEW cl_dynpro_splitter( splitter_name = 'SPLIT' )`, `set_sash( )` in PBO, `get_guisash( )` in PAI; one CALL SUBSCREEN per pane |

A subscreen must fit its area: a tabstrip of width w and height h leaves w - 3 columns and h - 3 lines.

Table control columns: `dict(name=, heading=, kind="field" | "checkbox" | "button", ityp=, fmt=, leng=, ...)`; a field column
takes every option of `s.field` (`with_icon`, `f4_button`, `input_help`, `sign`, `ctmenu`, `groups`); for a button `text=` and `fcode=`. Options: `line_selection`, `column_selection` ("single" / "multiple"),
`fixed_columns` (stay when scrolling right), `configurable` (settings button; a user's saved variant loads at start only when
it is the Standard Setting), `selection_table`, `ctmenu` (seen). Splitter option `fcode=`: a sash drag then runs PAI with this code;
without it a drag runs no PAI. Nested splitters (a splitter in a pane's subscreen) work (seen).
Runtime texts for a frame or a button: `s.frame_template(...)` / `s.push_template(...)` and a global `c` field of the same name (seen).
Hide a tab: `screen-active = 0` on its title element in PBO; a GUI-paged tab whose subscreen shows nothing disappears too (seen).

`resize=True` works on tabstrip, subscreen area, table control and custom control: the drawn size is the maximum (see the layout
guide in SKILL.md).

## Always
Leave one free column between two elements in a line and count the full length: label at column 2 with 15 characters, field from 18.
`s.okcode()` on normal screens and dialog boxes (`DATA ok_code TYPE sy-ucomm.`), `s.okcode("")` on subscreens. `s.flow = [...]`
holds the flow logic lines (72 characters each). `s.write(folder)`.

The GUI status is described in the docstring of `scripts/gui_status.py`.
