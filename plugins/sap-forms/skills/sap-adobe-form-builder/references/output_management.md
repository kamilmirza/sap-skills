# Output through S/4HANA Output Management (Output Control, BRF+)

Use when the form must print from a document's output items in S/4HANA Output Control. Tested
live on S/4HANA 2023 on-premise for application object SALES_DOCUMENT, output type
ORDER_CONFIRMATION.

## Which forms fit

Output Management is active for an application object when table `APOC_C_OBJ_ACT` has
`ACTIVATION_CODE` 1 for it (2 = inactive: use `nace.md`). The form template assignment (SM30
view `APOC_C_FORMV`, table `APOC_C_FORM`; key: application object type, output type, form type,
form template) has a form type:

| Form type | Meaning | This skill |
|---|---|---|
| 1 | Adobe form with a gateway (XML schema) interface and a form data provider | No: this skill builds ABAP Dictionary interfaces only |
| 2 | Adobe form with an ABAP Dictionary interface | Yes |
| 3, 4 | Smart Form, SAPscript | No |

The form template is the SFP form name. Form type 2 runs through the legacy NAST bridge, so it
exists only for application objects whose legacy output framework is NAST (read in the code:
sales documents, billing documents, purchase orders, supplier invoices; not outbound
deliveries). For form type 2 the row needs a program and a routine; the system refuses it
without them.

## The routine

Output Control fills NAST and TNAPR (`NAST-OBJKY` = the document key, `TNAPR-SFORM` = the form
template, `NAST-LDEST` = the print queue, `NAST-TDCOVTITLE` = the output item key) and performs
`ENTRY` with the NACE signature. Take `output_entry.abap` and apply its two changes marked
"OUTPUT MANAGEMENT":

- Always print to a new spool request, also for the preview:
  `VALUE sfpoutputparams( nodialog = abap_true reqnew = abap_true dest = nast-ldest
  covtitle = nast-tdcovtitle )`, no `preview`, `reqimm` or `reqdel`. Output Control builds the
  PDF from the newest spool request of the user whose title is the item key, then deletes that
  spool request. Without it the item fails with "Spool request could not be found."
- Write no messages: Output Control ignores the return code and the messages; the missing spool
  request is the error signal.

## Customizing and test

Ask the user for the customizing request and for a test document first: a sent output item
cannot be deleted.

1. Create the form with the skill and render it (`--data`, `--pdf`).
2. Add the `APOC_C_FORMV` row (application object, output type, form type 2, form template,
   program, routine `ENTRY`).
3. Open the test document's output items (for a sales order: VA02, header, "Display output
   request", Add Output) and add one: output type, role, receiver, channel print, language, form
   template, print queue (not defaulted on manual items; without it: "No output device has been
   set"). Preview: your form with the document's data.
4. Dispatch time "Immediately", save: status Completed. Negative: a routine that writes no
   spool request gives status Error with "Spool request could not be found".

A routine change takes effect in a new transaction call (`/n…`), not in the running one.

Choosing the template automatically is the "Form Template" step of the BRF+ output parameter
determination (transaction OPD, a Web Dynpro application). That step was not tested: list it as
open in your answer and do not report it as verified.
