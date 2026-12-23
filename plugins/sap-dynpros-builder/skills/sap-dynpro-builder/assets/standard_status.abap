" SAP's own ALV status on a normal screen without input fields: nothing to create in SE41. Call the module in PBO.
" Not for input fields: key F4 is the ALV function &F4 here, so F4 opens no value help (seen).
" It sends &F03 Back, &F15 Exit, &F12 Cancel, &DATA_SAVE Save, &IC1 double-click / F2. In a dialog box take
" STDPOPUP_FULLSCREEN: &ONT Continue / Enter, &F12 or &AC1 Cancel. All of them are normal functions, none is an exit command.
DATA alv_functions TYPE STANDARD TABLE OF sy-ucomm WITH EMPTY KEY.

MODULE standard_status OUTPUT.
  " Add ( '&DATA_SAVE' ) when the screen saves nothing: it switches the Save button off
  alv_functions = VALUE #( ( '&ETA' ) ( '&EB9' ) ( '&REFRESH' ) ( '&ALL' ) ( '&SAL' ) ( '&OUP' ) ( '&ODN' ) ( '&ILT' ) ( '&ILD' )
    ( '&UMC' ) ( '&SUM' ) ( '&RNT_PREV' ) ( '&VEXCEL' ) ( '&AQW' ) ( '%PC' ) ( '%SL' ) ( '&ABC' ) ( '&GRAPH' ) ( '&OL0' ) ( '&OAD' )
    ( '&AVE' ) ( '&INFO' ) ( '&RNT' ) ( '%SC' ) ( '%SC+' ) ( '&ELP' ) ( '&VGRID' ) ( '&VCRYSTAL' ) ( '&XML' ) ( '&F4' ) ).
  SET PF-STATUS 'STANDARD_FULLSCREEN' OF PROGRAM 'SAPLSLVC_FULLSCREEN' EXCLUDING alv_functions.
  SET TITLEBAR '003' OF PROGRAM 'SAPLKKBL' WITH 'My title'. " a title that is only a placeholder
ENDMODULE.
