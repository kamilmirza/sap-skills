---
name: sap-adobe-form-builder
description: 'Use when an SAP Adobe form (SFP interface, form or XDP layout) must be built, changed, uploaded or tested without the SFP screens: load a Designer layout into a form, create a new form with its interface and print program, fix a field that prints empty or stale ADS output, wire a form to NACE or S/4HANA Output Management, or render one in ABAP Cloud. Also when the user only says "upload this xdp", "build a payslip form" or "the table in my Adobe form prints empty". Not for designing the layout in Designer, FormCalc or JavaScript form scripts, Smart Forms or SAPscript.'
---

# Loading an XDP layout into an SFP form by API

Activation does not validate XFA, and ADS can render invalid XFA without an error. The only
evidence that a layout works is an ADS render of the layout you just stored, compared with a
blank control. Everything below serves that one check.

Write only on development or sandbox systems; on quality and production systems, read only.

## Where objects go

1. **Test in `$TMP` under throwaway names** (`ZTMP_…`): layout mode, or create mode without
   `--package`. Get the blank control there too, then delete everything the test made.
2. **Create the real objects once, directly in the package and workbench request the user
   names**: create mode with `--package <PKG> --transport <REQUEST>`. Nothing moves from `$TMP`;
   the real names never exist in `$TMP` (an object in another package is refused). Its render
   step is the acceptance check of the real form.
3. **Change a real object later**: first back up the whole form, even when the user gives a new
   XDP: `--backup --scratch <FORM>` writes `backup.abap`; run it, keep its output, then
   `--save-backup <output.txt> <FORM>.xml` (it checks length and SHA1). To undo a change,
   `--restore <FORM>.xml --scratch <FORM>` (plus `--package`/`--transport`) writes `restore.abap`,
   which recreates and activates the form from that XML; render it afterwards. Order: DDIC
   change and create mode again (only when a parameter or DDIC type changed), a `$TMP` copy test with layout mode
   (`--source` = that form, `--negative`), then the new layout with layout mode `--in-place`
   (plus `--package`/`--transport` for a package form), which generates only the check, load
   and render steps.

Never pick the package or request yourself. Put the DDIC types and the print program in the same
package and request. The steps check that the request is a modifiable workbench request
(top-level, not a task) owned by the user who runs the step; a background job runs as the job
user, so run it under the request owner.

## Pick the route by the tools you have

| You have | Route |
|---|---|
| A tool that runs ABAP code, one ABAP session per call (an `execute_abap`-style tool) | Run the generated steps one call each. |
| A tool that deploys a local `.prog.abap` file and runs a report as a background job | `--report`: deploy the report to `$TMP`, run it once per step. Each job is a fresh session. |
| An ADT tool that writes programs, plus a tool that runs a report as a background job (for example over RFC) | `--report`: create the report in `$TMP` with the ADT tool, run it once per step as a job. |
| Only an ADT tool that writes programs, plus SAP GUI automation | `--report`: create the report in `$TMP` with the ADT tool, run each step in SA38. |
| An ADT tool that lists `SFPF` with a `layout` include | Call its SFPF read once first. It is discovery-gated and may be refused ("does not advertise ADT support"). Even when it works it does not splice, change the uuid, activate or render: still follow the steps below. |

The script embeds the layout in the ABAP source (raw deflate + base64, SHA1-checked), so no
route needs a file upload. Code runners and file deployers often share one ADT connection: when
it fails (for example "no CSRF token"), both stop, while an RFC job runner may still work. Then
switch to the ADT-writer + job route instead of retrying. Pass the generated report whole and
unchanged; retyping its payload lines by hand is how copies break.

Two modes. **Layout mode** loads a layout into a `$TMP` copy of an existing form, checks it and
deletes the copy. **Create mode** (`--interface`) creates a new interface and form, or adds what
an existing interface or form lacks. Layout mode `--in-place` changes the layout of an existing
form (`--scratch` = that form, no `--source`). Given a field list, a schema or sample data with
the layout, read "From a specification package" below before creating anything.

Before the first create or load on a system, prove that ADS works: layout mode with `--source` =
any active form and your candidate as `--xdp`, run only `1_copy`, `3_render` and `4_delete`
(`--report` steps 1, 4, 5). An
ADS error in that render is a system setup problem for the basis team, not a layout problem. A full
layout-mode run proves it on the way. When that render fails, run SAP's own checks before you
touch the layout (SAP Note 944221 has the full list; run them in SA38 or as background jobs):
`FP_PDF_TEST_00` tests the RFC destination `ADS` (SM59, type G) and passes when it prints
"Version information: …" (Note 3364978 if it prints "No version information available");
`FP_CHECK_DESTINATION_SERVICE` passes when it reports "… bytes passed". Give a failing check to
the basis team, quoting Note 944221. The load and create-form steps ask ADS for its version
first and change nothing when it does not answer.

## Steps (layout mode)

```bash
python scripts/sfp_steps.py --source <FORM> --scratch <ZTMP_NAME> --xdp <candidate.xdp> --negative [--data <fill.abap>] [--pdf] [--report <ZTMP_REPORT>] --out <folder>
```

- `--source`: an active form whose **interface** the layout was generated for, usually the
  real form. The copy reuses its interface and its Designer packets.
- `--scratch`: a new `Z`/`Y` name in `$TMP`. The steps refuse to write or delete anything
  outside `$TMP` unless `--package` is given (see Where objects go).
- `--xdp`: a full XDP or a bare `<template>` block. The script checks that the xfa-template
  namespace is declared on `<template>` and that the block is well-formed XML. It never
  re-serializes the XML.
- `--data`: an ABAP snippet that fills the render parameters with real rows, so the check shows
  real data instead of empty fields. Each required parameter is a data reference in `bindings`:

  ```abap
  FIELD-SYMBOLS <items> TYPE STANDARD TABLE.
  ASSIGN bindings[ name = 'ITEMS' ]-value->* TO <items>.
  SELECT * FROM <table> WHERE <key> = '<value>' INTO TABLE @<items> UP TO 20 ROWS.
  RETURN_VALUE( |items { lines( <items> ) }| ).
  ```

  Keep every `RETURN_VALUE( ... ).` on one line: `--report` turns only one-line calls into
  `WRITE`, and the script stops on any other.
- `--pdf`: the render also prints the PDF as base64 lines (`PDF:`) and a closing
  `PDF_END:<bytes>`. Code runners often cut long output: save the tool's whole output to a
  file (when the harness shortens a result, use its own export of the full result, never retyped
  lines), then `python scripts/sfp_steps.py --save-pdf <output.txt> <file.pdf>`. It takes the
  lines up to the first `PDF_END`, checks the length, and refuses an incomplete output. Open
  the PDF and look at it.
Run in this order, each in its **own** ABAP session (separate call or job). With `--report`
the step numbers are 0, 1, 4, 2, 4, 3, 4, 5.

| # | File (`--report` step) | What it does | Pass when |
|---|---|---|---|
| 0 | `0_interface.abap` (0) | Read-only: lists the source form's interface (import, table, global data), checks the candidate's top-level bindings (`$.X`, `$record.X`) against it, and checks every name its fields bind to against the form context | every binding "in interface", "context: N of N bound names active"; fix "NOT IN INTERFACE" and "INACTIVE IN CONTEXT" first |
| 1 | `1_copy.abap` (1) | `cl_fp_wb_form=>copy` into `$TMP`, then `activate` | "copied … and activated it" |
| 2 | `3_render.abap` (4) | Baseline: render the unchanged copy | note bytes and uuid |
| 3 | `2_load.abap` (2) | Splices the candidate `<template>` into the copy's XDP, sets a new xdp `uuid` and `timeStamp`, `set_layout_data`, `save`, `activate`, reads back | "uuid … stored", element counts sent = stored. On failure it prints the phase and the whole exception chain |
| 4 | `3_render.abap` (4) | `FP_JOB_OPEN` (getpdf, nodialog), generated FM, `FP_JOB_CLOSE` | no error, pages as expected, DocumentID uuid = the uuid step 3 printed, size differs from step 2 |
| 5 | `2_load_negative.abap` (3) | Same load with a blank control: the candidate's page set, no content | activates |
| 6 | `3_render.abap` (4) | Render the blank control | clearly fewer bytes than step 4 |
| 7 | `4_delete.abap` (5) | `cl_fp_wb_form=>delete` | "deleted" |

Then delete the report if you made one, and query TADIR (`OBJ_NAME LIKE '<scratch prefix>%'`):
it must return 0 rows. Also look in `$TMP` for temporary programs a failed code-runner call left
behind. Such a program can stay locked by your own user for a while (delete returns 409 / EU 510):
delete it once the lock clears, and report it if it is still there.

The layout passes only if step 4 renders without an ADS error, its PDF DocumentID carries the
uuid that step 3 printed ("current layout" alone only means "matches what is stored", which is
the old layout if the load failed), and it is clearly bigger than the blank control in step 6.
Clearly means at least about 10 % or several hundred bytes (a one-page blank is about 4.5 KB;
small real layouts were 5.3 to 5.9 KB). Closer than that, open the PDF. Do not compare PDF
hashes: two renders of the same layout differ (creation timestamps). With `--data` the sizes
grow with the rows; the uuid and blank-control checks stay the same. Whenever the layout is
for real use, run with `--data` and `--pdf` and look at the PDF: empty columns and wrong
formats show only there.

## Create mode: new interface, new form, or what an existing one lacks

```bash
python scripts/sfp_steps.py --interface <ZINTERFACE> --param HEADER=<DDIC structure> --param ITEMS=<DDIC table type> --scratch <ZFORM> --source <BASE_FORM> --xdp <layout.xdp> [--data <fill.abap>] [--pdf] [--report <ZTMP_REPORT>] --out <folder>
```

- `--param NAME=TYPE`: an import parameter, `TYPE` a DDIC structure, table type or data
  element (create the DDIC types first, for example with an ADT tool). Leave `--param` out to
  use an existing interface as it is.
- `--source`: any active form with a working layout (TADIR object `SFPF`; SAP's own `FP_TEST_*`
  forms where installed). The new form takes its Designer packets (`config`, `localeSet`, …) and
  its layout type; only `<template>` comes from `--xdp`. On a form that exists already, step 1
  keeps its layout and only syncs the context, so `--source` is not read: pass the form itself.
- `--with-delete`: also writes `8_delete`/`9_delete_interface`, for a new `$TMP` test form only;
  never on a form that existed before. Refused with `--package`.
- `--package`, `--transport`: both, or neither for `$TMP`. Every writing step first checks the
  package and the request and otherwise changes nothing; after activation it prints
  "SFPI/SFPF <name>: recorded in <request or task>" or "NOT IN REQUEST". No delete steps are
  generated with them.

| `--report` step | File | What it does | Pass when |
|---|---|---|---|
| 0 | `0_create_interface.abap` | Creates the interface (ABAP Dictionary type) in `$TMP` or `--package`, or replaces the import parameters of an existing one there; save, activate, read back | the parameters listed, "created/updated and activated", with `--package` "recorded in" |
| 1 | `1_create_form.abap` | New form: interface name, layout from `--source` with the candidate `<template>` (new uuid), a context node per parameter (structure, loop for a table, data for an element), create, activate. Existing form on that interface: adds missing nodes and missing fields (a field added to the DDIC type later) | "context node/field … added" as expected, every node state `A`, with `--package` "recorded in" |
| 2 | `2_check.abap` | Step 0 of layout mode, run on the new form | "context: N of N bound names active" |
| 3 | `3_render.abap` | Render through ADS (`--data`, `--pdf` as in layout mode) | no ADS error, pages as expected, "PDF DocumentID: current layout"; open the PDF |
| 8, 9 | `8_delete.abap`, `9_delete_interface.abap` | Delete the form, then the interface (only with `--with-delete`) | "deleted" |

Run 0, 1, 2, 3, each in its own session. For the blank control of a `$TMP` test form, run layout
mode with `--source <test form> --scratch <another ZTMP name> --negative`. Give every run its own
`--out` folder and report name: runs write the same file names.

Layout mode `--in-place` (step 3 of Where objects go; implied by `--package` without
`--interface`) generates `0_interface` (on that form), `2_load` and `3_render` only, `--report`
order 0, 2, 4; `--negative` is refused. Pass
lines: as create steps 2 and 3, and the load prints "uuid … stored" with element counts equal. Keep test
objects out of a transportable package: a deleted object there keeps its TADIR row and its request
entry until the request is released or cleaned in SE03/SE10.

After a change to a DDIC type the form uses, run create steps 1 and 2 again (leave `--param`
out: it would replace the import parameters; no `--with-delete`): SAP does not add
the new field to an existing context node by itself, so a field bound to it gets no data until
step 1 adds it. Then test the layout that shows the new field on a `$TMP` copy (layout mode,
`--source` = the form, `--negative`), and load it with `--in-place` and render it.

Then write the print program. `references/print_program.abap` is the pattern: selection
screen, read the data into the interface types, `FP_FUNCTION_MODULE_NAME`, `FP_JOB_OPEN`
(preview online, `getpdf` in background), a typed call of the generated FM, `FP_JOB_CLOSE`
with both return codes checked. Fixed texts of a specification (titles, labels, revision lines)
belong in the layout as static text, not in the interface. When the selection finds no data, the
program gives a message and calls no form; it never sends placeholder rows. Ask the user for its name; put it in the same package and request as the form.
Test it with real data, online with Print Preview and as a
background job, and a negative case. Pass: the preview shows the expected values, the job
lists bytes and at least one page, and data that does not exist gives a message, not a form (in a
background run the message is in the job log). The job prints no PDF: for the PDF, render with
the skill (`--data` with the program's reads, `--pdf`) and compare its size and pages with the
job's line; the same data and layout give the same size.

## From a specification package, and proving the output

When the user gives a layout with a field list and sample data (for example an XDP, an XSD or a
CSV field mapping, and sample XML), and for any form meant for real use:

1. Name the interface after the spec: each header group and each item list becomes a `--param`
   (a DDIC structure, a table type), and each DDIC component is named like its XSD leaf or CSV
   name in upper case. A name that cannot match (too long, reserved) is renamed in the DDIC type,
   the XDP bindings and the spec alike.
2. Rewrite the XDP's outside roots by plain string replacement, never through an XML library:
   `$record.Header.` becomes `$record.<HEADER PARAM>.`, `$record.Items.Item[*]` becomes
   `$.<ITEMS PARAM>.DATA[*]`, relative `ref="Name"` becomes the upper-case name.
3. `--spec <mapping.csv | schema.xsd>` (with or without the other flags; without `--scratch` it
   only checks): every spec name must be bound in the candidate, or the script stops before
   writing anything. CSV: the column whose header mentions "binding", else the first; XSD: the
   leaf elements; each reduced to its last name segment. Step 0 then checks the roots and names
   against the interface and context.
4. `--data`: write the sample rows as ABAP (`APPEND VALUE #( ... ) TO <items>.` into the
   parameters, as in the `--data` example), or select real rows with the same content.
5. `--expect VALUE` (repeatable) or `--expect-file <file>` (one value per line), with `--save-pdf`
   or with `--check-pdf <file.pdf>` for a PDF you already have: every value must appear in the
   PDF's text, so the check is more than "a PDF came out". Take distinctive values from the data
   (the check matches substrings), formatted as the layout prints them (`1,234.50`, not
   `1234.5`). A value that wraps over two lines can report MISSING: check those in the PDF. A PDF
   whose fonts are hex-encoded has no readable text: the check says so; then look at the PDF.

## The interface and the context

Binding paths in SFP start at the interface parameters: a structure parameter's field is
`$record.<PARAM>.<FIELD>` (or `$.<FIELD>` inside a subform bound to `$.<PARAM>`), and a table
parameter's rows are under the node `DATA`: bind the repeating row subform to
`$.<PARAM>.DATA[*]`. Names are upper case. A layout written for an outside schema
(`$record.Header.X`, `$record.Items.Item[*]`) must have these roots rewritten to the interface
parameters before the load (step 2 of the specification section). The script refuses a data
path with a lower-case segment (XFA names are case-sensitive, SFP data names are upper case);
`--spec` compares names only, and step 0 reports an unrewritten root as "NOT IN INTERFACE".

In layout mode the copy in step 1 keeps the source form's interface and context, so the
candidate must be generated for them. Data reaches ADS only through
**active** context nodes: a field deactivated in the SFP context is not in the data and its
column prints empty, even when the interface has it. Step 0 reads the context tree and reports
such a name as "INACTIVE IN CONTEXT". The check compares names, not full paths: a name active
anywhere in the context counts as found. "NOT IN CONTEXT" also covers fields meant to stay
empty (user entry, set by script).

Without `--data` the render passes every required parameter as an initial value, so bound
fields print empty: it proves that the layout loads and renders, not that data fills it.

## When a step misbehaves, or you call the SFP API yourself

- A load, activation or render goes wrong (blank or old PDF, empty column, error on save or
  activation, wrong amounts, refused deploy): read `references/symptoms.md`, each symptom seen
  live with its cause and the fix.
- You change the generated ABAP, write the print program, or call the SFP API directly: read
  `references/api.md`, the calls, their parameters and the exceptions.

## When the form prints from document output, or the system is a public cloud

- SAP S/4HANA Cloud Public Edition or BTP ABAP environment (no SFP, the scripts do not run):
  read `references/public_cloud.md` instead of the steps above.
- Output type in NACE (NAST, TNAPR, entry routine `ENTRY`): read `references/nace.md`.
- S/4HANA Output Management (output items, form template assignment, BRF+): read
  `references/output_management.md`. Only form type 2 (ABAP Dictionary interface) fits this skill.

For NACE and Output Management, a new or changed form goes through the steps above first; an
existing form that already renders needs only the output setup. `references/output_entry.abap`
is the tested entry routine for both.

## Common mistakes

- Uploading a template-only XDP into a new empty form. Take the packets of a working form: copy
  it (layout mode) or name it as `--source` (create mode).
- Changing a DDIC type and not re-running create step 1: the existing context misses the field.
- Calling `activate` and reporting success: activation proves nothing about the XFA.
- Rendering once, getting a PDF, and stopping: without a new uuid and a blank control you
  cannot tell your layout from a cached or empty one.
- Editing the XDP with an XML library and writing its output back: namespaces move.
- Leaving scratch forms, reports or their generated FMs behind: delete and query TADIR.
