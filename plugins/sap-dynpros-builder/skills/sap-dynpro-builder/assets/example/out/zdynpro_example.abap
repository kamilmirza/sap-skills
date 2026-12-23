REPORT zdynpro_example.
" Worked example of the skill sap-dynpro-builder. Nothing is saved to the database.
TABLES scarr. " Dictionary fields on a screen need the TABLES work area

TYPES: BEGIN OF header_line,
         number        TYPE char10,
         delivery_date TYPE sy-datum,
         priority      TYPE c LENGTH 20,
         urgent        TYPE abap_bool,
       END OF header_line.
TYPES: BEGIN OF item_line,
         mark        TYPE abap_bool,
         position    TYPE n LENGTH 4,
         description TYPE text40,
         quantity    TYPE i,
         done        TYPE abap_bool,
       END OF item_line.
TYPES item_lines TYPE STANDARD TABLE OF item_line WITH EMPTY KEY.

DATA order_header TYPE header_line.
DATA items TYPE item_lines.
DATA item TYPE item_line.
DATA carrier_name TYPE s_carrname.
DATA state_icon TYPE c LENGTH 40.
DATA release_note TYPE text50.
DATA released TYPE abap_bool.
DATA ok_code TYPE sy-ucomm.
TYPES: BEGIN OF cursor_position,
         window TYPE sy-dynnr,
         dynnr  TYPE sy-dynnr,
         field  TYPE d021s-fnam,
         line   TYPE i,
         offset TYPE i,
       END OF cursor_position.
DATA cursor TYPE cursor_position.
DATA cursor_window TYPE sy-dynnr.
DATA cursor_restored TYPE abap_bool. " last PBO: X = a position was set, - = none was
DATA cursor_hidden TYPE abap_bool.
DATA cursors TYPE SORTED TABLE OF cursor_position WITH UNIQUE KEY dynnr
                  WITH NON-UNIQUE SORTED KEY by_window COMPONENTS window.
DATA tab_screen TYPE sy-dynnr VALUE '0110'.
CONTROLS tabs TYPE TABSTRIP.
CONTROLS item_control TYPE TABLEVIEW USING SCREEN '0110'.
DATA grid TYPE REF TO cl_salv_table.
DATA grid_items TYPE item_lines.

START-OF-SELECTION.
  order_header = VALUE #( number = '4711' delivery_date = sy-datum + 7 priority = 'NORMAL' ).
  items = VALUE #( FOR i = 1 UNTIL i > 5
                   ( position = i * 10 description = |Item { i }| quantity = i * 2 ) ).
  tabs-activetab = 'TAB_ITEMS'.
  CALL SCREEN 100.

MODULE status_0100 OUTPUT.
  DATA excluded TYPE STANDARD TABLE OF sy-ucomm WITH EMPTY KEY.
  excluded = COND #( WHEN released = abap_true THEN VALUE #( ( 'RELEASE' ) ) ).
  SET PF-STATUS 'MAIN' EXCLUDING excluded.
  SET TITLEBAR 'MAIN' WITH order_header-number.
  DATA(priorities) = VALUE vrm_values( ( key = 'LOW' text = 'Low' ) ( key = 'NORMAL' text = 'Normal' ) ( key = 'HIGH' text = 'High' ) ).
  CALL FUNCTION 'VRM_SET_VALUES'
    EXPORTING  id     = 'ORDER_HEADER-PRIORITY'
               values = priorities
    EXCEPTIONS OTHERS = 1.
  ASSERT sy-subrc = 0.
  CALL FUNCTION 'ICON_CREATE'
    EXPORTING  name   = COND icon-name( WHEN released = abap_true THEN 'ICON_GREEN_LIGHT' ELSE 'ICON_YELLOW_LIGHT' )
               text   = COND text20( WHEN released = abap_true THEN 'Released' ELSE 'Open' )
               info   = 'Status'
    IMPORTING  result = state_icon
    EXCEPTIONS OTHERS = 1.
  IF sy-subrc <> 0.
    CLEAR state_icon.
  ENDIF.
ENDMODULE.

" Functions of type E arrive here before any check, so the user can always leave
MODULE exit_command INPUT.
  CLEAR ok_code.
  LEAVE TO SCREEN 0.
ENDMODULE.

MODULE check_header INPUT.
  SELECT SINGLE carrname FROM scarr WHERE carrid = @scarr-carrid INTO @carrier_name.
  IF sy-subrc <> 0.
    MESSAGE 'Enter a valid airline' TYPE 'E'.
  ENDIF.
  IF order_header-delivery_date < sy-datum.
    MESSAGE 'The delivery date is in the past' TYPE 'E'.
  ENDIF.
ENDMODULE.

MODULE user_command_0100 INPUT.
  DATA(command) = ok_code.
  CLEAR ok_code.
  CASE command.
    WHEN 'TAB_ITEMS'.
      tabs-activetab = command.
      tab_screen = '0110'.
    WHEN 'TAB_GRID'.
      tabs-activetab = command.
      tab_screen = '0120'.
    WHEN 'ITEM_ADD'.
      APPEND VALUE #( position = ( lines( items ) + 1 ) * 10 ) TO items.
    WHEN 'ITEM_DELETE'.
      " A button acts on the marked rows; with none marked it says so instead of doing nothing
      IF line_exists( items[ mark = abap_true ] ).
        DELETE items WHERE mark = abap_true.
      ELSE.
        MESSAGE 'Mark a line first' TYPE 'S' DISPLAY LIKE 'W'.
      ENDIF.
    WHEN 'RELEASE'.
      CALL SCREEN 900 STARTING AT 10 5.
    WHEN 'SAVE'.
      MESSAGE 'Example only: nothing is saved' TYPE 'S'.
  ENDCASE.
ENDMODULE.

MODULE items_output OUTPUT.
  item_control-lines = lines( items ).
ENDMODULE.

MODULE item_input INPUT.
  " An empty table shows open rows that do not exist in the itab: typing in one adds a line
  IF item_control-current_line > lines( items ).
    item-position = ( lines( items ) + 1 ) * 10.
    APPEND item TO items.
  ELSE.
    " Only the columns typed on the screen: the work area does not hold the others
    MODIFY items FROM item INDEX item_control-current_line TRANSPORTING mark description quantity done.
  ENDIF.
ENDMODULE.

" The control is created once; later PBOs only refresh it
MODULE grid_output OUTPUT.
  grid_items = items.
  TRY.
      IF grid IS NOT BOUND.
        cl_salv_table=>factory( EXPORTING r_container    = NEW cl_gui_custom_container( container_name = 'GRID_AREA' )
                                          container_name = 'GRID_AREA'
                                IMPORTING r_salv_table   = grid
                                CHANGING  t_table        = grid_items ).
        DATA(columns) = grid->get_columns( ).
        columns->set_optimize( ).
        " Columns of own types have no Dictionary label: without these texts the headings stay empty
        columns->get_column( 'MARK' )->set_visible( abap_false ).
        columns->get_column( 'POSITION' )->set_medium_text( 'Item' ).
        columns->get_column( 'DESCRIPTION' )->set_medium_text( 'Description' ).
        columns->get_column( 'QUANTITY' )->set_medium_text( 'Quantity' ).
        columns->get_column( 'DONE' )->set_medium_text( 'Done' ).
        grid->display( ).
      ELSE.
        grid->refresh( ).
      ENDIF.
    CATCH cx_salv_msg cx_salv_not_found INTO DATA(error).
      MESSAGE error TYPE 'S' DISPLAY LIKE 'E'.
  ENDTRY.
ENDMODULE.

MODULE status_0900 OUTPUT.
  SET PF-STATUS 'POPUP'.
  SET TITLEBAR 'POPUP'.
ENDMODULE.

MODULE user_command_0900 INPUT.
  CLEAR ok_code.
  released = abap_true.
  LEAVE TO SCREEN 0.
ENDMODULE.

" The cursor stays on the field the user left; after a pushbutton it returns to the last field, so Enter does not press it again.
" To place it yourself, from anywhere: cursors = VALUE #( ( dynnr = '0110' field = 'ITEM-QUANTITY' line = 3 ) ).
MODULE cursor_window INPUT.
  cursor_window = sy-dynnr.
  cursor_hidden = xsdbool( cursor_restored = abap_undefined ).
  CLEAR cursor_restored.
ENDMODULE.

MODULE cursor_input INPUT.
  PERFORM remember_cursor.
ENDMODULE.

MODULE cursor_output OUTPUT.
  cursor = VALUE #( cursors[ dynnr = sy-dynnr ] OPTIONAL ).
  IF cursor-field IS NOT INITIAL.
    SET CURSOR FIELD cursor-field LINE cursor-line OFFSET cursor-offset.
    cursor_restored = abap_true.
  ELSEIF cursor_restored IS INITIAL.
    cursor_restored = abap_undefined.
  ENDIF.
ENDMODULE.

FORM remember_cursor.
  DATA(found) = VALUE cursor_position( window = cursor_window dynnr = sy-dynnr ).
  GET CURSOR FIELD found-field LINE found-line OFFSET found-offset.
  IF found-field IS INITIAL.
    RETURN.
  ENDIF.
  DATA(on_button) = abap_false.
  DATA(first_field) = VALUE cursor_position-field( ).
  LOOP AT SCREEN INTO DATA(element).
    IF element-group4 = 'BTN'. " set by the skill for every pushbutton
      on_button = xsdbool( on_button = abap_true OR element-name = found-field ).
    ELSEIF first_field IS INITIAL AND element-input = '1'.
      first_field = element-name.
    ENDIF.
  ENDLOOP.
  " The remembered field sits on a hidden tab, so SAP put the cursor on the first field itself: keep the memory
  IF cursor_hidden = abap_true AND sy-dynnr = cursor_window AND found-field = first_field AND found-offset = 0
      AND line_exists( cursors[ KEY by_window window = cursor_window ] ).
    RETURN.
  ENDIF.
  IF on_button = abap_true.
    IF first_field IS INITIAL OR line_exists( cursors[ KEY by_window window = cursor_window ] ).
      RETURN.
    ENDIF.
    found-field = first_field.
    found-offset = 0.
  ENDIF.
  DELETE cursors USING KEY by_window WHERE window = cursor_window.
  DELETE cursors WHERE dynnr = sy-dynnr.
  INSERT found INTO TABLE cursors.
ENDFORM.
