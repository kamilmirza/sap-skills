* Entry routine for an Adobe form printed from document output (tested live, S/4HANA 2023).
* NACE: TNAPR medium 1 -> this program, routine ENTRY, form in TNAPR-SFORM, form type 2.
* Output Management (APOC_C_FORM form type 2): the same routine, with the two changes marked
* "OUTPUT MANAGEMENT" below. The example prints a sales order (header VBAK, items VBAP into a
* form whose interface has parameters HEADER and ITEMS): replace the reads and the FM call
* parameters with your form's interface.
REPORT <zreport>.

TABLES: nast, tnapr.

CLASS nace_output DEFINITION FINAL.
  PUBLIC SECTION.
    CLASS-METHODS run
      IMPORTING preview        TYPE abap_bool
      RETURNING VALUE(success) TYPE abap_bool.

  PRIVATE SECTION.
    CLASS-METHODS log
      IMPORTING preview TYPE abap_bool.
ENDCLASS.


CLASS nace_output IMPLEMENTATION.

  METHOD run.
    DATA items TYPE cvp_sd_tt_vbap.
    DATA fm_name TYPE rs38l_fnam.
    DATA output_params TYPE sfpoutputparams.
    DATA doc_params TYPE sfpdocparams.

    " shortcut: print only; email/fax need getpdf plus an own send step
    IF nast-nacha <> '1'.
      MESSAGE e398(00) WITH 'Only medium 1 (print) is supported' INTO DATA(dummy).
      log( preview ).
      RETURN.
    ENDIF.

    " NAST-OBJKY is the document key (sales order or billing document: the first 10 characters)
    DATA(document_id) = nast-objky(10).
    SELECT SINGLE * FROM vbak WHERE vbeln = @document_id INTO @DATA(header).
    IF sy-subrc <> 0.
      MESSAGE e398(00) WITH 'Document not found:' document_id INTO dummy.
      log( preview ).
      RETURN.
    ENDIF.
    SELECT * FROM vbap WHERE vbeln = @document_id ORDER BY posnr
      INTO CORRESPONDING FIELDS OF TABLE @items.

    TRY.
        CALL FUNCTION 'FP_FUNCTION_MODULE_NAME'
          EXPORTING
            i_name     = tnapr-sform
          IMPORTING
            e_funcname = fm_name.
      CATCH cx_fp_api.
        MESSAGE e398(00) WITH 'Form not usable:' tnapr-sform INTO dummy.
        log( preview ).
        RETURN.
    ENDTRY.

    doc_params-langu = nast-spras.     " the output's language, not the user's

    output_params = VALUE #( preview  = preview
                             nodialog = abap_true
                             dest     = nast-ldest
                             copies   = nast-anzal
                             reqimm   = nast-dimme
                             reqdel   = nast-delet ).
    " OUTPUT MANAGEMENT: always print to a new spool request titled with the output item key,
    " also for the preview (Output Control builds the PDF from it):
    " output_params = VALUE #( nodialog = abap_true  reqnew = abap_true
    "                          dest = nast-ldest  covtitle = nast-tdcovtitle ).
    CALL FUNCTION 'FP_JOB_OPEN'
      CHANGING
        ie_outputparams = output_params
      EXCEPTIONS
        cancel          = 1
        usage_error     = 2
        system_error    = 3
        internal_error  = 4
        OTHERS          = 5.
    IF sy-subrc <> 0.
      log( preview ).
      RETURN.
    ENDIF.

    CALL FUNCTION fm_name
      EXPORTING
        /1bcdwb/docparams = doc_params
        header            = header
        items             = items
      EXCEPTIONS
        usage_error       = 1
        system_error      = 2
        internal_error    = 3
        OTHERS            = 4.
    success = xsdbool( sy-subrc = 0 ).
    IF success = abap_false.
      log( preview ).
    ENDIF.

    CALL FUNCTION 'FP_JOB_CLOSE'
      EXCEPTIONS
        usage_error    = 1
        system_error   = 2
        internal_error = 3
        OTHERS         = 4.
    IF sy-subrc <> 0.
      success = abap_false.
      log( preview ).
    ENDIF.
  ENDMETHOD.

  METHOD log.
    " a preview has no processing log, so only real processing writes one
    " OUTPUT MANAGEMENT: leave this method empty; Output Control ignores messages and the
    " return code, a missing spool request is its error signal
    CHECK preview = abap_false.
    CALL FUNCTION 'NAST_PROTOCOL_UPDATE'
      EXPORTING
        msg_arbgb = sy-msgid
        msg_nr    = sy-msgno
        msg_ty    = sy-msgty
        msg_v1    = sy-msgv1
        msg_v2    = sy-msgv2
        msg_v3    = sy-msgv3
        msg_v4    = sy-msgv4
      EXCEPTIONS
        OTHERS    = 0.
  ENDMETHOD.

ENDCLASS.


* The caller presets return_code = 999: always set it. 0 = output status 1 (processed),
* 4 = status 2 (error). us_screen = 'X' is the print preview from the output screen.
FORM entry USING return_code TYPE sysubrc
                 us_screen   TYPE c.
  return_code = COND #( WHEN nace_output=>run( xsdbool( us_screen = 'X' ) ) THEN 0 ELSE 4 ).
ENDFORM.
