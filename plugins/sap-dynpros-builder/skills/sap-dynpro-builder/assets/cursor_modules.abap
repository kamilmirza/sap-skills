" Declarations go to the global data of the program, the rest to its modules and forms.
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
    " field and line hold; in a filled field SAP GUI for Windows puts the caret at the text end (seen 755 + 758)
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
