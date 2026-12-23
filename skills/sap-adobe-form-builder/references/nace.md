# Output through NACE (classic message control)

Use when the form must print from a document's output (NAST) instead of a report. Tested live on
S/4HANA 2023 on-premise with application V1 (sales orders); other applications (V3 billing, EF
purchasing, ...) use the same routine contract, with their own document key in `NAST-OBJKY`.

## Before you change anything

- Find the application of an output type: table T685, `KSCHL` = the output type, `KAPPL` = the
  application (V1 sales, V2 shipping, V3 billing, EF purchasing).
- Check that the document type still uses NACE: table `APOC_C_OBJ_ACT`, `APPL_OBJ_TYPE` (for
  example SALES_DOCUMENT, BILLING_DOCUMENT, PURCHASE_ORDER), `ACTIVATION_CODE` 1 = S/4HANA Output
  Management is active (use `output_management.md`), 2 = inactive (NACE). With 1 the document's
  output screen shows Output Management, not NACE.
- Ask the user for the customizing request and for the test document. Adding and processing
  output changes and sends a business document; a processed output cannot be undone.

## What NACE needs

One row per output type and medium in the processing routines of the output type (NACE, the
application, Output types, select the type, Processing routines; table TNAPR):

| Field | Value |
|---|---|
| Medium | 1 = print output (others: mail, fax, EDI) |
| Program (PGNAM) | the print program |
| Form routine (RONAM) | `ENTRY` |
| PDF/Smartform Form (SFORM) | the SFP form name |
| Form type (FORMTYPE) | `2` = PDF (Adobe form) |

For a new output type, copy a standard one with "Copy As" and answer the follow-up popup with
"copy only the entry" (not the dependent entries), then add your own processing routine. The
output type also needs an output determination procedure and condition records before SAP
proposes it on a document. Those steps were not tested: list them as open in your answer and do
not report them as done. NAST rows (outputs on documents) are application data and are not
transported.

## The entry routine

`output_entry.abap` is the tested routine: the caller (for example RSNAST00, or "process
immediately") performs `TNAPR-RONAM` in program `TNAPR-PGNAM` with
`USING return_code TYPE sysubrc us_screen TYPE c` and the work areas `TABLES: nast, tnapr`.
Rules it follows:

- The caller presets `return_code = 999`: set it on every path. 0 sets the output to status 1
  (processed), 4 to status 2 (error).
- The form name comes from `TNAPR-SFORM`.
- The form prints in the output's language: `doc_params-langu = nast-spras`.
- `us_screen = 'X'` is the print preview: `preview` and `nodialog`. Otherwise print with
  `dest = nast-ldest`, `copies = nast-anzal`, `reqimm = nast-dimme`, `reqdel = nast-delet`.
- Errors go to the processing log with `NAST_PROTOCOL_UPDATE` (table CMFP, `NAST-CMFPNR`), only
  when not previewing.

The standard sales reference is TNAPR V1/BA00: program `SD_SDOC_PRINT01`, routine `ENTRY`, form
`SD_SDOC_FORM01`; for billing, read the TNAPR row of a standard V3 output type the same way.

## Test it

1. Render the form with the skill first (create or layout mode, `--data`, `--pdf`).
2. On the test document's output screen, add the output (medium 1, a printer), Print Preview:
   the form shows the document's values.
3. Save, then process it (RSNAST00 for that application, object key and output type, or
   "immediately"): NAST status 1 (`VSTAT`), a spool request of type ADSP.
4. Negative: point the test TNAPR row at a form name that does not exist, process the output
   again: status 2 and "Form not usable" in the processing log; then restore the row. (The live
   test used an output on a document key with no data, added by code with
   `RV_MESSAGES_MAINTENANCE` and `RV_MESSAGES_UPDATE`: status 2, "Document not found".)

Test the preview from the document or a report, not from the function module test in SE37: there
it fails with `FPRUNX 101` "Job already started", even for standard output types.
