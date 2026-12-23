REPORT <zreport>.
" Print program pattern for an Adobe form whose interface has HEADER (a DDIC structure) and
" ITEMS (a DDIC table type). Replace every <...>. Online: print dialog with Print Preview.
" In background: the PDF is rendered (getpdf) and its size is listed.
" Tested shape: activation clean, ATC without errors or warnings, preview and background run.

PARAMETERS key TYPE <key data element> OBLIGATORY.

CLASS document_error DEFINITION INHERITING FROM cx_static_check FINAL.
  PUBLIC SECTION.
    METHODS constructor IMPORTING text TYPE string.
    METHODS if_message~get_text REDEFINITION.
  PRIVATE SECTION.
    DATA text TYPE string.
ENDCLASS.

CLASS document_error IMPLEMENTATION.
  METHOD constructor.
    super->constructor( ).
    me->text = text.
  ENDMETHOD.

  METHOD if_message~get_text.
    result = text.
  ENDMETHOD.
ENDCLASS.

CLASS document DEFINITION FINAL.
  PUBLIC SECTION.
    CONSTANTS form TYPE fpname VALUE '<ZFORM>'.
    METHODS constructor IMPORTING key TYPE <key data element>.
    METHODS read RAISING document_error.
    METHODS print RAISING document_error cx_fp_api.
  PRIVATE SECTION.
    DATA key TYPE <key data element>.
    DATA header TYPE <header structure>.
    DATA items TYPE <items table type>.
ENDCLASS.

CLASS document IMPLEMENTATION.
  METHOD constructor.
    me->key = key.
  ENDMETHOD.

  METHOD read.
    " check the user's authority for the application object first (AUTHORITY-CHECK on its auth object)
    " fill header and items from the application; raise document_error when nothing is found,
    " so the user gets a message instead of an empty form
    SELECT SINGLE * FROM <header table> WHERE <key field> = @key INTO CORRESPONDING FIELDS OF @header.
    IF sy-subrc <> 0.
      RAISE EXCEPTION NEW document_error( |Nothing found for { key }| ).
    ENDIF.
    SELECT * FROM <item table> WHERE <key field> = @key INTO CORRESPONDING FIELDS OF TABLE @items.
    " amounts: also pass the currency decimals (TCURX-CURRDEC, 2 when no row) if the layout
    " switches its picture for 0-decimal currencies
  ENDMETHOD.

  METHOD print.
    DATA function TYPE rs38l_fnam.
    DATA output TYPE fpformoutput.
    " the generated FM name changes per system and per copy: always resolve it
    CALL FUNCTION 'FP_FUNCTION_MODULE_NAME' EXPORTING i_name = form IMPORTING e_funcname = function.
    DATA(job) = VALUE sfpoutputparams( preview = abap_true getpdf = sy-batch nodialog = sy-batch ).
    CALL FUNCTION 'FP_JOB_OPEN'
      CHANGING
        ie_outputparams = job
      EXCEPTIONS
        cancel          = 1
        OTHERS          = 2.
    IF sy-subrc = 1.
      RETURN.
    ELSEIF sy-subrc <> 0.
      RAISE EXCEPTION NEW document_error( |Form output cannot be opened (FP_JOB_OPEN { sy-subrc })| ).
    ENDIF.
    CALL FUNCTION function
      EXPORTING
        /1bcdwb/docparams  = VALUE sfpdocparams( langu = sy-langu )
        header             = header
        items              = items
      IMPORTING
        /1bcdwb/formoutput = output
      EXCEPTIONS
        OTHERS             = 1.
    DATA(render_rc) = sy-subrc.
    DATA ads_error TYPE string.
    IF render_rc <> 0.
      CALL FUNCTION 'FP_GET_LAST_ADS_ERRSTR' IMPORTING e_adserrstr = ads_error.
    ENDIF.
    CALL FUNCTION 'FP_JOB_CLOSE' EXCEPTIONS OTHERS = 1.
    DATA(close_rc) = sy-subrc.
    IF render_rc <> 0.
      RAISE EXCEPTION NEW document_error( |Form cannot be rendered: { ads_error }| ).
    ELSEIF close_rc <> 0.
      RAISE EXCEPTION NEW document_error( |Form output cannot be closed (FP_JOB_CLOSE { close_rc })| ).
    ENDIF.
    IF sy-batch = abap_true.
      WRITE / |{ key }: { xstrlen( output-pdf ) } bytes, { output-pages } page(s)|.
    ENDIF.
  ENDMETHOD.
ENDCLASS.

START-OF-SELECTION.
  DATA(doc) = NEW document( key ).
  TRY.
      doc->read( ).
      doc->print( ).
    CATCH document_error cx_fp_api INTO DATA(error).
      MESSAGE error->get_text( ) TYPE 'S' DISPLAY LIKE 'E'.
  ENDTRY.
