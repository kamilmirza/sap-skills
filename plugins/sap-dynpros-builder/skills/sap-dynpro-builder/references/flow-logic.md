# Flow logic and the modules behind it

```
PROCESS BEFORE OUTPUT.
  MODULE status_0100.
PROCESS AFTER INPUT.
  MODULE exit_command AT EXIT-COMMAND.
  FIELD order-date MODULE check_date ON REQUEST.
  MODULE user_command_0100.
PROCESS ON HELP-REQUEST.
  FIELD order-date MODULE help_date.
PROCESS ON VALUE-REQUEST.
  FIELD order-type MODULE f4_order_type.
```
Order in PAI: exit command, CALL SUBSCREEN, checks, user_command last. Values reach the program before the first module,
except fields named in FIELD statements: those arrive at that statement.

## Checks
- An error message (type E or W) in a module of a FIELD or CHAIN reopens only the fields of that FIELD or CHAIN; every
  other field, table cells included, stays locked until the input is right. Group fields that the user
  must correct together: `CHAIN. FIELD a. FIELD b. MODULE check ON CHAIN-REQUEST. ENDCHAIN.`
- `ON INPUT` runs when the field is not initial, `ON REQUEST` when it was changed, `ON CHAIN-INPUT` / `ON CHAIN-REQUEST` for
  any field of the chain. An E or W message in a module outside FIELD / CHAIN locks every field.
- Check without ABAP: `FIELD x VALUES ('A', BETWEEN 'C' AND 'F').`
- After a W message, Enter goes on after the `MESSAGE` statement; earlier modules do not run again. After the user corrects a
  field, PAI restarts at that field's FIELD or CHAIN. On the error screen only the chain's fields show values the program changed;
  other fields get them only after PAI has run through (seen).
- Message types in a module outside FIELD / CHAIN (seen):
  - `I`: popup, then processing goes on. `S`: status bar message, processing goes on.
  - `W`: every field is locked; Enter accepts the warning and processing goes on after the `MESSAGE`.
  - `E`: every field is locked; the user can only leave with a function of type `E` (Back, Exit, Cancel).
  - `A`: popup, then the transaction ends. `X`: short dump `MESSAGE_TYPE_X`.
- Dialog box (`CALL SCREEN ... STARTING AT`): check its input in a `CHAIN`. An E message there opens a separate popup titled
  `<system> Error` with the full text (Web GUI: `Error`). With the message in a module outside any `CHAIN`, all the dialog's
  fields were locked afterwards and only Cancel (type `E`) helped (seen); in a `CHAIN` only the chain's fields reopen (seen on
  a normal screen).
- SAP's own checks come first: required fields, then format and check table field by field in screen order (seen).
- `MODULE m SWITCH sw.` runs only while Switch Framework switch `sw` is on; an unknown switch is skipped without a message; it is
  not allowed after `FIELD` (seen).

## Function codes
```abap
MODULE user_command_0100 INPUT.
  DATA(command) = ok_code.
  CLEAR ok_code.
  CASE command.
    WHEN 'SAVE'. save( ).
  ENDCASE.
ENDMODULE.
```
Read `ok_code`, not `sy-ucomm`: with SAP's standard ALV status, Enter leaves `ok_code` empty while `sy-ucomm` still holds the
previous function.
Double-click / F2: function `CS` with type `S` on key 02, then `MODULE m AT CURSOR-SELECTION`; `GET CURSOR FIELD name LINE line`
says where (`name` and `line` declared before). The OK code then holds `'/CS'`. Or give key 02 a normal code such as PICK and ask GET CURSOR in user_command.

## Leaving
`LEAVE TO SCREEN 0` goes back to the caller of CALL SCREEN, `LEAVE PROGRAM` ends. `SET SCREEN n. LEAVE SCREEN.` replaces the
current screen. A dialog box is `CALL SCREEN 900 STARTING AT 10 5 ENDING AT 80 15.`

## Table control
```
PROCESS BEFORE OUTPUT.
  MODULE items_output.                       " LOOP AT itab sets the scroll range itself: no -lines needed
  LOOP AT items INTO item WITH CONTROL item_control.
    MODULE item_row_output.                  " optional: LOOP AT SCREEN per row
  ENDLOOP.
PROCESS AFTER INPUT.
  LOOP AT items.
    CHAIN.
      FIELD item-quantity.
      FIELD item-mark.
      MODULE item_input ON CHAIN-REQUEST.
    ENDCHAIN.
  ENDLOOP.
```
```abap
MODULE item_input INPUT.
  IF item_control-current_line > lines( items ).
    APPEND item TO items.                    " a row typed below the data
  ELSE.
    MODIFY items FROM item INDEX item_control-current_line TRANSPORTING quantity mark.
  ENDIF.
ENDMODULE.
```
- With `item_control-lines = 0` (empty table) every visible row is open for input, but the row does not exist in the itab: a
  plain `MODIFY ... INDEX` drops what was typed without a message. `APPEND` it, as above (set key fields first). `ON
  CHAIN-REQUEST` keeps untouched blank rows out. Once the table has data, the lines below it are no longer open (seen on 755):
  offer new lines with an Add button (the example) or append empty rows to the table in PBO (seen in a test program).
- `TRANSPORTING` names the columns typed on the screen. Without it the other columns of the line are overwritten by whatever
  the work area holds.
- `LOOP AT itab WITH CONTROL` scrolls through all rows of the itab even when `-lines` is not set; only `LOOP WITH CONTROL`
  without an itab needs `-lines`.
Paging: `item_control-top_line` (from 1). Column properties: `LOOP AT item_control-cols ASSIGNING ...` with
`-screen-name`, `-invisible`, `-index`, `-selected`. `REFRESH CONTROL 'ITEM_CONTROL' FROM SCREEN '0110'` restores the layout.
Marked rows come back in the selection field. Sort: the marked column is the row of `item_control-cols` with `selected = 'X'`; its `screen-name` gives the field. Placing the cursor: see the cursor rules in SKILL.md.

### Which row is meant
For a double-click or a context menu function, ask on the screen that **holds** the table control. Put a module after its
loop in PAI and keep the result for user_command:
```abap
MODULE items_cursor INPUT.
  CLEAR cursor_line.
  GET CURSOR LINE cursor_line.              " row = cursor_line + item_control-top_line - 1
ENDMODULE.
```
In the user_command of the main screen the same statement returns 0 for a table in a subscreen.

A button outside the table that acts on "the row" takes the marked rows only (seen in the example in the Web GUI with a real
mouse: row 2 marked, cursor on row 4, row 2 deleted). Never use the cursor row for it: after a button GET CURSOR LINE in the
subscreen still returns the last cell the cursor was in, even when that row is gone or the table is empty (seen there). Nothing marked: say so
(`MESSAGE 'Mark a line first' TYPE 'S' DISPLAY LIKE 'W'.`).

To lock a row, switch off its input fields by name in the row module. `screen-input = '0'` for all elements also kills the row's button and
selection column.

## Step loop
Fixed: `LOOP. MODULE x. ENDLOOP.` with `sy-stepl` = block, `sy-loopc` = blocks. Variable and scrolled:
`LOOP AT rows INTO row CURSOR top FROM first TO last.` in PBO (`first` and `last` are variables: a literal such as `FROM 1`,
`TO 5` or `FROM 1 TO 5` ends in runtime error DYNPRO_ITAB_ERROR), `LOOP AT rows. MODULE row_input. ENDLOOP.` in PAI with
`MODIFY rows FROM row INDEX top.` You page by changing `top`; keep your own copy of the first row for that.

## Dynamic screens
In a PBO module, after the status:
```abap
LOOP AT SCREEN.
  IF screen-group1 = 'MOD'.
    screen-input = COND #( WHEN locked = abap_true THEN '0' ELSE '1' ).
    MODIFY SCREEN.
  ENDIF.
ENDLOOP.
```
Also `screen-active` (0 hides; `-invisible = 1` alone shows an input field's content as asterisks, the password mode; an output-only field disappears), `-required` (2 = shows the mark without forcing input), `-invisible`, `-intensified`. An element made invisible in the screen attributes needs `-invisible = 0`; `-active = 1` does not show it (seen). It lasts until the next PBO. For a subscreen, call it in
the subscreen's PBO.

## Blocks that open and close (ME21N)
A dynpro cannot move elements. Generate one body subscreen per combination of open blocks in a Python loop (3 blocks = 8 screens,
number `200 + mask`), each placing the same inner subscreen areas further up, and calculate the body number from the flags in PBO.

## Unsaved changes
`MODULE ... AT EXIT-COMMAND` (function type E) runs before the fields are transported: the variables keep their old values, so
a check for unsaved changes does not see the last typing. Use a normal function for Back if that matters. `sy-datar = 'X'`
when the user changed input in this round trip, also in AT EXIT-COMMAND, but only for the last one: set your own changed flag
whenever it is 'X' and ask on Back from that flag (seen).

## Own F4 and F1
```abap
MODULE f4_order_type INPUT.
  " Headings of your own: without field_tab the popup takes them from each column's data element (char10 showed a label
  " of another application). One text per column, in column order:
  DATA(headings) = VALUE string_table( ( `Type` ) ( `Description` ) ).
  DATA(columns) = CAST cl_abap_structdescr( cl_abap_typedescr=>describe_by_data( VALUE order_type_line( ) ) )->components.
  DATA(fields) = VALUE ddfields( ).
  DATA(offset) = 0.
  LOOP AT columns INTO DATA(column).                  " character columns only
    DATA(heading) = CONV dfies-reptext( headings[ sy-tabix ] ).
    APPEND VALUE #( tabname = 'ORDER_TYPE_LINE' fieldname = column-name position = sy-tabix offset = offset
                    datatype = 'CHAR' inttype = 'C' intlen = column-length
                    leng = column-length / cl_abap_char_utilities=>charsize outputlen = column-length / cl_abap_char_utilities=>charsize
                    reptext = heading scrtext_s = heading scrtext_m = heading scrtext_l = heading ) TO fields.
    offset += column-length.
  ENDLOOP.
  CALL FUNCTION 'F4IF_INT_TABLE_VALUE_REQUEST'
    EXPORTING  retfield    = 'TYPE'          " column of the table, upper case
               dynpprog    = sy-repid
               dynpnr      = sy-dynnr
               dynprofield = 'ORDER-TYPE'
               value_org   = 'S'
    TABLES     value_tab   = order_types
               field_tab   = fields
    EXCEPTIONS parameter_error = 1 no_values_found = 2 OTHERS = 3.
ENDMODULE.
```
Give the F4 popup its headings with `field_tab` as above: the popup showed exactly these texts, and the picked value came back (seen).
Columns of `order_types` (line type `order_type_line`) are character types such as `char10`, `text40`; no conversion exit. In a table control this F4 also showed the info message "Control (amodal)
search help could not be initialized" each time; the popup worked (seen).
Other screen fields are not in the program yet: read them with `DYNP_VALUES_READ`, write with `DYNP_VALUES_UPDATE`. Filling another column
of the same table control row (seen):
```abap
GET CURSOR LINE line.
fields = VALUE #( stepl = line ( fieldname = 'PART-PARTNO' fieldvalue = chosen )
                               ( fieldname = 'PART-DESCR'  fieldvalue = description ) ).
CALL FUNCTION 'DYNP_VALUES_UPDATE'
  EXPORTING dyname = CONV d020s-prog( sy-repid ) dynumb = sy-dynnr
  TABLES    dynpfields = fields
  EXCEPTIONS OTHERS = 1.
```
In a table control or step loop fill `stepl` of `DYNP_VALUES_READ` from `GET CURSOR LINE`. That is the visible line, not the
table row: the row is `top_line + stepl - 1` (line 4 with `top_line` 21 is row 24). F1: `HELP_OBJECT_SHOW_FOR_FIELD` or your own popup.

## Dropdown
`VRM_SET_VALUES` with `id` = element name in upper case and `values` of type `vrm_values` (key, text), in PBO.

## Context menu
Element option `ctmenu="ITEM"` or screen option `ctmenu="SCREEN"` calls
`FORM on_ctmenu_item USING menu TYPE REF TO cl_ctmenu.` with `menu->add_function( fcode = 'X' text = 'Do it' ).` or
`menu->load_gui_status( program = sy-repid status = 'CTX' menu = menu ).` In the FORM, `menu->hide_functions( )` and
`menu->add_separator( )` work; `disable_functions( )` keeps the entry, greying was not visible (seen).

A `ctmenu` on a table control (`table_control(..., ctmenu=...)`) or a frame is inherited by the fields inside that have none; a
column's own `ctmenu` covers only that column (seen). Without the option nobody calls the FORM; `check.py` reports
a menu without FORM and a FORM without menu.

## List on a screen
In PBO of a carrier screen: `SUPPRESS DIALOG. LEAVE TO LIST-PROCESSING AND RETURN TO SCREEN 0.`, then `WRITE`. Set a status
first, or `SET PF-STATUS space` for the standard list status.
