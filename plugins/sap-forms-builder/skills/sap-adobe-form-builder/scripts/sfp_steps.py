"""Write the ABAP snippets that create or change SFP forms and interfaces by API, activate them,
render them through ADS and delete throwaways. Each snippet runs in its own ABAP session.

Layout mode: load an XDP layout into a $TMP copy of an existing form and check it.
  python sfp_steps.py --source FORM --scratch ZTMP_NAME --xdp candidate.xdp [--negative] [--out DIR]
  0_interface.abap  read-only: list the interface of FORM, check the candidate's top-level
                    data bindings against it and its bound names against the form context
  1_copy.abap    copy FORM to SCRATCH in $TMP (skips if SCRATCH exists)
  2_load.abap    splice the candidate <template> into SCRATCH, new uuid + timeStamp, save, activate
  3_render.abap  render SCRATCH through ADS; prints bytes, pages, DocumentID check (run in a NEW session)
  4_delete.abap  delete SCRATCH
--in-place (or --package without --interface): change the layout of the existing form SCRATCH;
only 0_interface (on SCRATCH), 2_load and 3_render are written, --source is not needed.
--negative writes 2_load_negative.abap too: a blank layout (the candidate's page set, no
content), for the control render that must come out clearly smaller.

Create mode: a new interface and form, or what an existing $TMP interface or form lacks.
  python sfp_steps.py --interface ZINTF [--param NAME=DDIC_TYPE ...] --scratch ZFORM --source BASE_FORM --xdp layout.xdp
  0_create_interface.abap  create ZINTF in $TMP or replace its import parameters (only with --param)
  1_create_form.abap       create ZFORM on ZINTF (layout packets of BASE_FORM, the candidate template,
                           context nodes per parameter), or add missing nodes and fields to it
  2_check.abap             the interface and context check, on ZFORM
  3_render.abap; 8_delete.abap, 9_delete_interface.abap only with --with-delete (new $TMP test form)

--package PKG --transport REQUEST (create mode, and the check/load/render steps on an existing form;
no delete or blank-control steps):
create or change in a transportable package and record it in your modifiable workbench request.
Every writing step first checks that the package exists and that the request is yours and open,
and after activation that the object is in the request. Layout-mode copies stay in $TMP.

--data FILE puts an ABAP snippet into the render that fills its parameters with real rows.
--pdf makes the render print the PDF as PDF: lines; --save-pdf OUTPUT_TXT PDF decodes them.
--report NAME also writes all steps as one $TMP report with a STEP parameter.
The load and create-form steps first ask ADS for its version and change nothing when it does not answer.

Backup and restore of a whole form (interface name, context and layout in one XML):
  python sfp_steps.py --backup --scratch FORM [--out DIR]      writes backup.abap; run it and save its output
  python sfp_steps.py --save-backup OUTPUT_TXT FORM.xml        decodes the BACKUP: lines into the XML file
  python sfp_steps.py --restore FORM.xml --scratch FORM [--package PKG --transport REQUEST] [--out DIR]
                                                               writes restore.abap: delete FORM, create it from the XML, activate
  With --report NAME both write NAME.prog.abap instead: a $TMP report to deploy and run as a job.

--spec FILE (CSV field mapping or XSD) compares the names a specification expects with the names
the candidate binds; without --scratch it only runs that check.
--expect VALUE (repeatable) or --expect-file FILE (one value per line), with --save-pdf or --check-pdf PDF:
every value must appear in the PDF's text.
"""
import csv
import argparse
import base64
import hashlib
import os
import re
import sys
import xml.etree.ElementTree as ET
import zlib

TEMPLATE_NS = "http://www.xfa.org/schema/xfa-template/"
NAME_RE = re.compile(r"^[YZ][A-Z0-9_]{1,29}$")


def template_block(text):
    """Return the <template ...>...</template> block, checked but never re-serialized."""
    return checked_case(raw_template_block(text))


def checked_case(block):
    lower = lower_case_refs(block)
    if lower:
        sys.exit("data paths must be upper case (SFP data names are): " + ", ".join(lower))
    return block


def raw_template_block(text):
    # the template packet is the <template> that declares the xfa-template namespace; the config
    # packet has its own <template> options element, so a greedy match runs into it
    match = re.search(r"<template\b[^>]*xfa-template/[^>]*>.*?</template>", text, re.S)
    if not match:
        sys.exit("no <template> element in the XDP")
    block = match.group(0)
    head = block[:block.index(">") + 1]
    if TEMPLATE_NS not in head:
        sys.exit("the xfa-template namespace must be declared on <template> itself: " + head[:120])
    try:
        ET.fromstring(block)  # well-formedness only; ElementTree output would move namespaces
    except ET.ParseError as error:
        sys.exit("template is not well-formed XML: %s" % error)
    return block


DEFAULT_PAGESET = ('<pageSet><pageArea name="Page1"><contentArea x="20mm" y="20mm" w="170mm" h="250mm"/>'
                   '<medium stock="a4" short="210mm" long="297mm"/></pageArea></pageSet>')


def binding_roots(block):
    """Top-level data names the candidate binds to: $record.X anywhere, $.X where no enclosing
    container is bound yet (a nested $.X is relative to its bound parent, so it is skipped)."""
    roots = set()

    def walk(element, bound):
        ref = next((child.get("ref", "") for child in element
                    if child.tag.endswith("}bind") and child.get("match") == "dataRef"), "")
        name = ""
        if ref.startswith("$record."):
            name = ref[8:]
        elif ref.startswith("$.") and not bound:
            name = ref[2:]
        name = re.split(r"[.\[]", name)[0]
        if name:
            roots.add(name.upper())
        for child in element:
            walk(child, bound or bool(ref))

    walk(ET.fromstring(block), False)
    return sorted(roots)


def binding_names(block):
    """Every data name the candidate's fields resolve to: each segment of an explicit dataRef,
    or the field's own name when it has no bind (normal binding matches by name).
    shortcut: names only, not full paths; a name active elsewhere in the context counts as found."""
    names = set()
    for element in ET.fromstring(block).iter():
        tag = element.tag.split("}")[-1]
        bind = next((child for child in element if child.tag.endswith("}bind")), None)
        if bind is not None and bind.get("match") == "dataRef":
            ref = re.sub(r"\[[^\]]*\]", "", bind.get("ref", "")).split(".")
            names.update(part.upper() for part in ref if part not in ("$", "$record", ""))
        elif tag in ("field", "exclGroup") and element.get("name") and (bind is None or bind.get("match") != "none"):
            names.add(element.get("name").upper())
    return sorted(names)


def spec_names(path):
    """Field names a specification expects: XSD leaf elements, or a CSV column (the one whose
    header mentions "binding", else the first), each reduced to its last path segment."""
    if path.lower().endswith(".xsd"):
        root = ET.parse(path).getroot()
        # a named complex type with child elements is a group; simpleContent types are values
        complex_types = {e.get("name") for e in root.iter() if e.tag.endswith("}complexType") and e.get("name")
                         and any(c.tag.endswith("}element") for c in e.iter())}
        names = set()
        for element in root.iter():
            if not (element.tag.endswith("}element") and element.get("name")):
                continue
            nested = any(child.tag.endswith("}element") for child in element.iter() if child is not element)
            if not nested and element.get("type", "").split(":")[-1] not in complex_types:
                names.add(element.get("name").upper())
        return sorted(names)
    with open(path, encoding="utf-8-sig", newline="") as handle:
        text = handle.read()
    first = text.splitlines()[0] if text else ""
    delimiter = ";" if ";" in first and first.count(";") >= first.count(",") else ","
    rows = [row for row in csv.reader(text.splitlines(), delimiter=delimiter) if any(c.strip() for c in row)]
    if not rows:
        sys.exit("--spec file is empty: " + path)
    header = [cell.lower() for cell in rows[0]]
    column = next((i for i, cell in enumerate(header) if "binding" in cell), 0)
    names = set()
    for row in rows[1:]:
        value = re.sub(r"\[[^\]]*\]", "", row[column] if column < len(row) else "").strip()
        last = value.split(".")[-1].strip()
        if last and last not in ("$", "$record"):
            names.add(last.upper())
    return sorted(names)


PDF_STRING = rb"\((?:\\.|[^\\)])*\)"


def pdf_literal(raw):
    """Decode one PDF literal string (without its parentheses)."""
    raw = re.sub(rb"\\(\r\n|\r|\n)", b"", raw)  # line continuation
    simple = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}

    def escape(match):
        code = match.group(1)
        if code[:1].isdigit():
            return bytes([int(code, 8) & 0xFF])
        return simple.get(code, code)
    return re.sub(rb"\\([0-7]{1,3}|.)", escape, raw, flags=re.S).decode("cp1252", errors="replace")


def pdf_text(pdf):
    """Text of an ADS PDF: one string per Tj / TJ operator of its deflated content streams (a TJ
    array's pieces are joined, so kerning does not split a value).
    shortcut: literal strings only; a font with hex (CID) encoding yields nothing, check visually then."""
    chunks = []
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", pdf, re.S):
        for wbits in (15, -15):
            try:
                chunks.append(zlib.decompress(match.group(1), wbits))
                break
            except zlib.error:
                pass
    content = b"\n".join(chunks)
    operators = re.findall(rb"(" + PDF_STRING + rb")\s*Tj|\[((?:" + PDF_STRING + rb"|[^\]()])*)\]\s*TJ", content)
    texts = []
    for single, array in operators:
        pieces = [single] if single else re.findall(PDF_STRING, array)
        texts.append("".join(pdf_literal(piece[1:-1]) for piece in pieces))
    return texts


def check_expected(pdf, expected):
    texts = pdf_text(pdf)
    if not texts:
        sys.exit("no readable text in the PDF (hex-encoded font?): check the values visually")
    joined = "\n".join(texts)
    missing = [value for value in expected if value not in joined]
    for value in expected:
        print("FOUND  " if value not in missing else "MISSING", value)
    if missing:
        sys.exit("%d of %d expected values not in the PDF text" % (len(missing), len(expected)))
    print("all %d expected values are in the PDF text" % len(expected))


def check_spec(path, block):
    """Spec names the layout never binds print nowhere: stop. Layout names outside the spec are
    listed only (static, user-entry or script-filled fields are normal)."""
    expected, bound = set(spec_names(path)), set(binding_names(block))
    if not expected:
        sys.exit("no field names found in --spec " + path)
    extra = sorted(bound - expected)
    if extra:
        print("layout names not in the spec (fine if static or script-filled):", ", ".join(extra))
    missing = sorted(expected - bound)
    for name in missing:
        print("SPEC NOT IN LAYOUT", name)
    if missing:
        sys.exit("%d spec names have no binding in the candidate" % len(missing))
    print("spec: all %d names bound in the candidate" % len(expected))


def lower_case_refs(block):
    """dataRef paths with a lower-case name segment: SFP data names are upper case and XFA
    names are case-sensitive, so such a path finds no data (the checks compare upper-cased names)."""
    found = set()
    for element in ET.fromstring(block).iter():
        if element.tag.endswith("}bind") and element.get("match") == "dataRef":
            ref = element.get("ref", "")
            path = re.sub(r"\[[^\]]*\]|\.\([^)]*\)", "", ref)  # subscripts and filters
            path = re.sub(r"^(!|xfa\.datasets\.)?data\.", "", path)
            segments = path.split(".")
            if any(s != s.upper() for s in segments if s and not s.startswith(("$", "#"))):
                found.add(ref)
    return sorted(found)


def negative(block):
    """Blank control: the candidate's page set with no content. ADS can tolerate invalid XFA
    (an unknown element and a broken script rendered like the valid layout), so the control is
    a layout that must render visibly emptier, not one that must fail."""
    head = block[:block.index(">") + 1]
    pageset = re.search(r"<pageSet\b.*?</pageSet>", block, re.S)
    pages = pageset.group(0) if pageset else DEFAULT_PAGESET
    # pageArea-level draws (headers, logos) would make the blank control non-blank
    pages = re.sub(r"<(draw|field)\b.*?</\1>|<(draw|field)\b[^>]*/>", "", pages, flags=re.S)
    return '%s<subform name="data" layout="tb">%s<subform name="empty" layout="tb"/></subform></template>' % (head, pages)


def abap_payload(block):
    raw = block if isinstance(block, bytes) else block.encode("utf-8")
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)  # raw deflate: cl_abap_gzip rejects a gzip header
    b64 = base64.b64encode(packer.compress(raw) + packer.flush()).decode("ascii")
    chunks = [b64[i:i + 200] for i in range(0, len(b64), 200)]
    assert "".join(chunks) == b64
    lines = "\n".join("APPEND `%s` TO parts." % c for c in chunks)
    return lines, hashlib.sha1(raw).hexdigest().upper(), len(raw)


INTERFACE = """\
" Step 0 (read-only): the interface and form context of {source}, which the copy reuses.
" Checks that the candidate's top-level bindings exist in the interface and that every name its
" fields bind to is an active context node: an inactive node never reaches ADS and prints empty.
TRY.
    DATA(source_form) = cl_fp_wb_form=>load( i_name = '{source}' ).
    DATA(interface_name) = CAST if_fp_form( source_form->get_object( ) )->get_interface_name( ).
    source_form->free( ).
    DATA(wb_interface) = cl_fp_wb_interface=>load( i_name = interface_name ).
    DATA(form_interface) = CAST if_fp_interface( wb_interface->get_object( ) ).
    DATA(interface_data) = form_interface->get_interface_data( ).
    DATA(params) = interface_data->get_parameters( ).
    DATA names TYPE string_table.
    RETURN_VALUE( |interface { interface_name }, type '{ form_interface->get_interface_type( ) }' (space = ABAP Dictionary, X = XSD, S = Smart Forms)| ).
    LOOP AT params->get_import_parameters( ) INTO DATA(param).
      RETURN_VALUE( |import { param-name } { param-typing } { param-typename }{ COND #( WHEN param-optional = abap_true THEN ` optional` ) }| ).
      INSERT CONV string( param-name ) INTO TABLE names.
    ENDLOOP.
    LOOP AT params->get_table_parameters( ) INTO param.
      RETURN_VALUE( |table { param-name } { param-typing } { param-typename }| ).
      INSERT CONV string( param-name ) INTO TABLE names.
    ENDLOOP.
    LOOP AT interface_data->get_global_definitions( )->get_global_data( ) INTO DATA(global).
      RETURN_VALUE( |global { global-name } { global-typing } { global-typename }| ).
      INSERT CONV string( global-name ) INTO TABLE names.
    ENDLOOP.
    wb_interface->free( ).
    DATA(roots) = VALUE string_table( {roots} ).
    LOOP AT roots INTO DATA(root).
      RETURN_VALUE( |binding { root }: { COND #( WHEN line_exists( names[ table_line = root ] ) THEN `in interface` ELSE `NOT IN INTERFACE` ) }| ).
    ENDLOOP.
    IF roots IS INITIAL.
      RETURN_VALUE( `the candidate has no data bindings: it will render its static content only` ).
    ENDIF.
    " form context: walk every node; a name counts as active if any node with that name is active
    TYPES: BEGIN OF node_ref, node TYPE REF TO if_fp_node, END OF node_ref.
    DATA nodes TYPE STANDARD TABLE OF node_ref WITH EMPTY KEY.
    DATA active_names TYPE SORTED TABLE OF string WITH UNIQUE KEY table_line.
    DATA inactive_names TYPE SORTED TABLE OF string WITH UNIQUE KEY table_line.
    DATA(context_form) = cl_fp_wb_form=>load( i_name = '{source}' ).
    APPEND VALUE #( node = CAST if_fp_node( CAST if_fp_form( context_form->get_object( ) )->get_context( ) ) ) TO nodes.
    WHILE nodes IS NOT INITIAL.
      DATA(node) = nodes[ 1 ]-node.
      DELETE nodes INDEX 1.
      IF node->get_state( ) = 'A'.
        INSERT CONV string( node->get_name( ) ) INTO TABLE active_names.
      ELSE.
        INSERT CONV string( node->get_name( ) ) INTO TABLE inactive_names.
      ENDIF.
      DATA(kid) = node->get_child( ).
      WHILE kid IS BOUND.
        APPEND VALUE #( node = kid ) TO nodes.
        kid = kid->get_successor( ).
      ENDWHILE.
    ENDWHILE.
    context_form->free( ).
    DATA(bound_names) = VALUE string_table( {names} ).
    DATA problems TYPE i.
    LOOP AT bound_names INTO DATA(bound_name).
      IF line_exists( active_names[ table_line = bound_name ] ).
        CONTINUE.
      ENDIF.
      problems = problems + 1.
      DATA(verdict) = COND string( WHEN line_exists( inactive_names[ table_line = bound_name ] )
                                   THEN `INACTIVE IN CONTEXT (prints empty)` ELSE `NOT IN CONTEXT (gets no data)` ).
      RETURN_VALUE( |field data { bound_name }: { verdict }| ).
    ENDLOOP.
    RETURN_VALUE( |context: { lines( bound_names ) - problems } of { lines( bound_names ) } bound names active| ).
  CATCH cx_fp_api INTO DATA(error).
    RETURN_VALUE( |interface read failed: { error->get_text( ) }| ).
ENDTRY.
"""


COPY = """\
" Step 1: copy {source} to {scratch} in $TMP. Run in the session that will also write it.
SELECT SINGLE devclass FROM tadir WHERE pgmid = 'R3TR' AND object = 'SFPF' AND obj_name = '{scratch}'
  INTO @DATA(package).
IF sy-subrc = 0.
  RETURN_VALUE( |{scratch} exists in { package }: not copied| ).
  RETURN.
ENDIF.
TRY.
    cl_fp_wb_form=>copy( i_name = '{scratch}' i_source = '{source}' i_devclass = '$TMP' i_dark = abap_true ).
    COMMIT WORK AND WAIT.
    " the copy is inactive and has no function module until it is activated
    cl_fp_wb_form=>activate( i_name = '{scratch}' i_dark = abap_true ).
    COMMIT WORK AND WAIT.
    RETURN_VALUE( |copied {source} to {scratch} ($TMP) and activated it| ).
  CATCH cx_fp_api INTO DATA(error).
    RETURN_VALUE( |copy failed: { error->get_text( ) }| ).
ENDTRY.
"""

LOAD = """\
" Step 2: splice the candidate template into {scratch}, new uuid + timeStamp, save, activate.
" Candidate template: {size} bytes, SHA1 {sha1}.
{target}SELECT SINGLE devclass FROM tadir WHERE pgmid = 'R3TR' AND object = 'SFPF' AND obj_name = '{scratch}'
  INTO @DATA(package).
IF package <> '{package}'.
  RETURN_VALUE( |{scratch} is not in package {package} ('{{ package }}'): nothing changed| ).
  RETURN.
ENDIF.
{ads_check}
DATA parts TYPE string_table.
DATA phase TYPE string VALUE `decompress`.
{lines}
TRY.
    DATA candidate TYPE xstring.
    cl_abap_gzip=>decompress_binary( EXPORTING gzip_in = cl_web_http_utility=>decode_x_base64( concat_lines_of( parts ) )
                                     IMPORTING raw_out = candidate ).
    DATA hash TYPE string.
    cl_abap_message_digest=>calculate_hash_for_raw( EXPORTING if_algorithm = 'SHA1' if_data = candidate
                                                    IMPORTING ef_hashstring = hash ).
    IF hash <> '{sha1}'.
      RETURN_VALUE( |payload SHA1 { hash } <> {sha1}: nothing changed| ).
      RETURN.
    ENDIF.
    DATA(template) = cl_abap_codepage=>convert_from( candidate ).

    phase = `load write mode`.
    DATA(wb_form) = cl_fp_wb_form=>load( i_name = '{scratch}' i_mode = if_fp_wb_object=>c_mode_write i_dark = abap_true{ordernum} ).
    DATA(layout) = CAST if_fp_form( wb_form->get_object( ) )->get_layout( ).
    DATA(xdp) = cl_abap_codepage=>convert_from( layout->get_layout_data( ) ).
    " keep the base form's config, connectionSet and localeSet packets; replace only <template>.
    " Match the template packet by its namespace, lazily: <config> has its own <template> element.
    FIND PCRE `<template\\b[^>]*xfa-template/[^>]*>[\\s\\S]*?</template>` IN xdp MATCH OFFSET DATA(offset) MATCH LENGTH DATA(length).
    IF sy-subrc <> 0.
      wb_form->free( ).
      RETURN_VALUE( |no <template> in the layout of {scratch}: nothing changed| ).
      RETURN.
    ENDIF.
    xdp = replace( val = xdp off = offset len = length with = template ).
    " a new uuid and timeStamp, or ADS serves the cached render of the old layout
    DATA(uuid) = to_lower( cl_system_uuid=>create_uuid_c36_static( ) ).
    GET TIME STAMP FIELD DATA(now).
    DATA(stamp) = |{{ now TIMESTAMP = ISO }}Z|.
    " the first uuid= and timeStamp= are the <xdp:xdp> root's (no $1 back-reference: a uuid starting
    " with a digit would turn $1 into $1<digits>)
    REPLACE FIRST OCCURRENCE OF PCRE `\\buuid="[^"]*"` IN xdp WITH |uuid="{{ uuid }}"|.
    DATA(uuid_set) = sy-subrc.
    REPLACE FIRST OCCURRENCE OF PCRE `\\btimeStamp="[^"]*"` IN xdp WITH |timeStamp="{{ stamp }}"|.
    IF sy-subrc <> 0.
      REPLACE FIRST OCCURRENCE OF `<xdp:xdp ` IN xdp WITH |<xdp:xdp timeStamp="{{ stamp }}" |.
    ENDIF.
    IF uuid_set <> 0.
      REPLACE FIRST OCCURRENCE OF `<xdp:xdp ` IN xdp WITH |<xdp:xdp uuid="{{ uuid }}" |.
    ENDIF.
    phase = `set_layout_data`.
    layout->set_layout_data( cl_abap_codepage=>convert_to( xdp ) ).
    phase = `save`.
    wb_form->save( ).
    wb_form->free( ).
    COMMIT WORK AND WAIT.
    phase = `activate`.
    cl_fp_wb_form=>activate( i_name = '{scratch}' i_dark = abap_true{ordernum} ).
    COMMIT WORK AND WAIT.
    phase = `read back`.
{recorded}

    " read back. SAP rewrites the template on save (sorted attributes, an XLIFF <tags> block,
    " xft-xliff:id on texts), so compare the uuid and element counts, not bytes
    DATA(check) = cl_fp_wb_form=>load( i_name = '{scratch}' ).
    DATA(stored) = cl_abap_codepage=>convert_from( CAST if_fp_form( check->get_object( ) )->get_layout( )->get_layout_data( ) ).
    check->free( ).
    FIND ALL OCCURRENCES OF PCRE `<(field|draw|subform|exclGroup)\\b` IN template MATCH COUNT DATA(sent).
    FIND ALL OCCURRENCES OF PCRE `<(field|draw|subform|exclGroup)\\b` IN stored MATCH COUNT DATA(kept).
    RETURN_VALUE( |activated {scratch}, { strlen( stored ) } chars| ).
    RETURN_VALUE( |uuid {{ uuid }} { COND #( WHEN stored CS uuid THEN 'stored' ELSE 'MISSING' ) }, elements sent { sent } stored { kept }| ).
  CATCH cx_root INTO DATA(error).
    " class and the whole previous chain: the top text alone ("Error when transforming object data")
    " does not say which step or which XML node failed
    RETURN_VALUE( |load failed in { phase }| ).
    DATA(link) = CAST cx_root( error ).
    WHILE link IS BOUND.
      RETURN_VALUE( |{{ cl_abap_classdescr=>get_class_name( link ) }}: {{ link->get_text( ) }}| ).
      link = link->previous.
    ENDWHILE.
ENDTRY.
"""

RENDER = """\
" Step 3: render {scratch} through ADS. Run in a NEW session, never in the one that activated.
DATA function TYPE rs38l_fnam.
TRY.
    CALL FUNCTION 'FP_FUNCTION_MODULE_NAME' EXPORTING i_name = '{scratch}' IMPORTING e_funcname = function.
  CATCH cx_fp_api INTO DATA(error).
    RETURN_VALUE( |no function module: { error->get_text( ) }| ).
    RETURN.
ENDTRY.
" every importing parameter without a default must be passed, even as an initial value
SELECT parameter, structure FROM fupararef
  WHERE funcname = @function AND paramtype = 'I' AND r3state = 'A' AND optional = @space
  INTO TABLE @DATA(params).
DATA bindings TYPE abap_func_parmbind_tab.
DATA output TYPE fpformoutput.
DATA docparams TYPE sfpdocparams.
docparams-langu = sy-langu.
LOOP AT params INTO DATA(param).
  DATA value TYPE REF TO data.
  TRY.
      CREATE DATA value TYPE (param-structure).
    CATCH cx_sy_create_data_error.
      RETURN_VALUE( |cannot create parameter { param-parameter } of type { param-structure }: not rendered| ).
      RETURN.
  ENDTRY.
  INSERT VALUE #( name = param-parameter kind = abap_func_exporting value = value ) INTO TABLE bindings.
ENDLOOP.
INSERT VALUE #( name = '/1BCDWB/DOCPARAMS' kind = abap_func_exporting value = REF #( docparams ) ) INTO TABLE bindings.
INSERT VALUE #( name = '/1BCDWB/FORMOUTPUT' kind = abap_func_importing value = REF #( output ) ) INTO TABLE bindings.
{data}
DATA(exceptions) = VALUE abap_func_excpbind_tab( ( name = 'OTHERS' value = 9 ) ).

DATA(job) = VALUE sfpoutputparams( getpdf = abap_true nodialog = abap_true ).
CALL FUNCTION 'FP_JOB_OPEN' CHANGING ie_outputparams = job EXCEPTIONS OTHERS = 1.
IF sy-subrc <> 0.
  RETURN_VALUE( |FP_JOB_OPEN failed, sy-subrc { sy-subrc }| ).
  RETURN.
ENDIF.
CALL FUNCTION function PARAMETER-TABLE bindings EXCEPTION-TABLE exceptions.
DATA(rc) = sy-subrc.
DATA ads_error TYPE string.
IF rc <> 0.
  CALL FUNCTION 'FP_GET_LAST_ADS_ERRSTR' IMPORTING e_adserrstr = ads_error.
ENDIF.
CALL FUNCTION 'FP_JOB_CLOSE' EXCEPTIONS OTHERS = 1.
IF rc <> 0.
  RETURN_VALUE( |render failed, sy-subrc { rc }: { ads_error }| ).
  RETURN.
ENDIF.
" ADS writes the layout's xdp uuid into the PDF's XMP DocumentID: no match means a stale render
DATA(active) = cl_fp_wb_form=>load( i_name = '{scratch}' ).
DATA(layout_text) = cl_abap_codepage=>convert_from( CAST if_fp_form( active->get_object( ) )->get_layout( )->get_layout_data( ) ).
active->free( ).
FIND PCRE `\\buuid="([^"]*)"` IN layout_text SUBMATCHES DATA(layout_uuid).
FIND cl_abap_codepage=>convert_to( |uuid:{{ layout_uuid }}| ) IN output-pdf IN BYTE MODE.
DATA(fresh) = COND string( WHEN sy-subrc = 0 THEN 'current layout' ELSE 'STALE OR UNKNOWN' ).
RETURN_VALUE( |rendered: { xstrlen( output-pdf ) } bytes, { output-pages } pages| ).
RETURN_VALUE( |PDF DocumentID: { fresh } (uuid { layout_uuid })| ).
{pdf_out}
"""

ADS_CHECK = """\
" ADS first (the check abapGit runs before it writes a form): stop before any change when it does not answer
DATA ads_version TYPE string.
TRY.
    ads_version = cl_fp=>get_reference( )->create_pdf_object( connection = cl_fp=>get_ads_connection( ) )->get_version_info( ).
  CATCH cx_root INTO DATA(ads_error).
    RETURN_VALUE( |ADS did not answer ({ ads_error->get_text( ) }): nothing changed. Run FP_PDF_TEST_00, SAP Note 944221| ).
    RETURN.
ENDTRY.
IF ads_version IS INITIAL.
  RETURN_VALUE( |ADS returned no version: nothing changed. Run FP_PDF_TEST_00, SAP Note 944221| ).
  RETURN.
ENDIF.
RETURN_VALUE( |ADS { ads_version }| )."""

BACKUP = """\
" Backup of form {scratch}: interface name, context and layout as one XML (cl_fp_helper, as abapGit
" serializes a form), deflated, base64 in 76-character lines. Read-only.
" Save it with: python sfp_steps.py --save-backup <output.txt> <file.xml>
TRY.
    DATA(wb_form) = cl_fp_wb_form=>load( i_name = '{scratch}' ).
    DATA(xml) = cl_fp_helper=>convert_form_to_xstring( CAST if_fp_form( wb_form->get_object( ) ) ).
    wb_form->free( ).
    DATA packed TYPE xstring.
    cl_abap_gzip=>compress_binary( EXPORTING raw_in = xml IMPORTING gzip_out = packed ).
    DATA hash TYPE string.
    cl_abap_message_digest=>calculate_hash_for_raw( EXPORTING if_algorithm = 'SHA1' if_data = xml
                                                    IMPORTING ef_hashstring = hash ).
    DATA(text64) = cl_web_http_utility=>encode_x_base64( packed ).
    DATA(pos) = 0.
    WHILE pos < strlen( text64 ).
      RETURN_VALUE( |BACKUP:{{ substring( val = text64 off = pos len = nmin( val1 = 76 val2 = strlen( text64 ) - pos ) ) }}| ).
      pos = pos + 76.
    ENDWHILE.
    RETURN_VALUE( |BACKUP_END:{{ xstrlen( xml ) }}:{{ hash }}| ).
  CATCH cx_fp_api cx_abap_message_digest INTO DATA(error).
    RETURN_VALUE( |backup failed: {{ error->get_text( ) }}| ).
ENDTRY.
"""

RESTORE = """\
" Restore form {scratch} in package {package} from a backup ({size} bytes, SHA1 {sha1}).
" Replaces the form: the backup is read first, then {scratch} is deleted, created from it, saved and activated.
{target}SELECT SINGLE devclass FROM tadir WHERE pgmid = 'R3TR' AND object = 'SFPF' AND obj_name = '{scratch}'
  INTO @DATA(package).
DATA(exists) = xsdbool( sy-subrc = 0 ).
IF exists = abap_true AND package <> '{package}'.
  RETURN_VALUE( |{scratch} is not in package {package} ('{{ package }}'): nothing changed| ).
  RETURN.
ENDIF.
DATA parts TYPE string_table.
DATA phase TYPE string VALUE `decompress`.
{lines}
TRY.
    DATA backup TYPE xstring.
    cl_abap_gzip=>decompress_binary( EXPORTING gzip_in = cl_web_http_utility=>decode_x_base64( concat_lines_of( parts ) )
                                     IMPORTING raw_out = backup ).
    DATA hash TYPE string.
    cl_abap_message_digest=>calculate_hash_for_raw( EXPORTING if_algorithm = 'SHA1' if_data = backup
                                                    IMPORTING ef_hashstring = hash ).
    IF hash <> '{sha1}'.
      RETURN_VALUE( |payload SHA1 {{ hash }} <> {sha1}: nothing changed| ).
      RETURN.
    ENDIF.
    phase = `convert`.
    DATA(form) = cl_fp_helper=>convert_xstring_to_form( backup ).
    IF exists = abap_true.
      phase = `delete`.
      cl_fp_wb_form=>delete( i_name = '{scratch}' i_dark = abap_true{ordernum} ).
      COMMIT WORK AND WAIT.
    ENDIF.
    phase = `create`.
    DATA(wb_form) = cl_fp_wb_form=>create( i_name = '{scratch}' i_form = form i_devclass = '{package}' i_dark = abap_true{ordernum} ).
    wb_form->save( ).
    wb_form->free( ).
    COMMIT WORK AND WAIT.
    phase = `activate`.
    cl_fp_wb_form=>activate( i_name = '{scratch}' i_dark = abap_true{ordernum} ).
    COMMIT WORK AND WAIT.
{recorded}
    RETURN_VALUE( |restored {scratch} from the backup and activated it; render it in a new session| ).
  CATCH cx_root INTO DATA(error).
    RETURN_VALUE( |restore failed in {{ phase }}; after delete, run this step again: it creates the form from the same backup| ).
    DATA(link) = CAST cx_root( error ).
    WHILE link IS BOUND.
      RETURN_VALUE( |{{ cl_abap_classdescr=>get_class_name( link ) }}: {{ link->get_text( ) }}| ).
      link = link->previous.
    ENDWHILE.
ENDTRY.
"""

PDF_OUT = """\
" the PDF as base64 in 76-character lines (code runners and list output cut long lines);
" save it with: python sfp_steps.py --save-pdf <output.txt> <file.pdf>
DATA(pdf64) = cl_web_http_utility=>encode_x_base64( output-pdf ).
DATA(pos) = 0.
WHILE pos < strlen( pdf64 ).
  RETURN_VALUE( |PDF:{ substring( val = pdf64 off = pos len = nmin( val1 = 76 val2 = strlen( pdf64 ) - pos ) ) }| ).
  pos = pos + 76.
ENDWHILE.
RETURN_VALUE( |PDF_END:{ xstrlen( output-pdf ) }| )."""

CREATE_INTERFACE = """\
" Create step A: create interface {interface} in package {package} (ABAP Dictionary type), or
" replace the import parameters of an existing interface there. Each parameter is TYPE <DDIC type>.
{target}DATA(wanted) = VALUE tfpiopar( {params} ).
SELECT SINGLE devclass FROM tadir WHERE pgmid = 'R3TR' AND object = 'SFPI' AND obj_name = '{interface}'
  INTO @DATA(package).
DATA(exists) = xsdbool( sy-subrc = 0 ).
IF exists = abap_true AND package <> '{package}'.
  RETURN_VALUE( |{interface} is not in package {package} ('{{ package }}'): nothing changed| ).
  RETURN.
ENDIF.
DATA phase TYPE string VALUE `create`.
TRY.
    DATA wb_interface TYPE REF TO if_fp_wb_interface.
    IF exists = abap_true.
      phase = `load write mode`.
      wb_interface = cl_fp_wb_interface=>load( i_name = '{interface}' i_mode = if_fp_wb_object=>c_mode_write{ordernum} ).
      CAST if_fp_interface( wb_interface->get_object( ) )->get_interface_data( )->get_parameters( )->set_import_parameters( wanted ).
    ELSE.
      DATA(new_interface) = cl_fp_interface=>create( i_interface_type = space ).
      new_interface->get_interface_data( )->get_parameters( )->set_import_parameters( wanted ).
      wb_interface = cl_fp_wb_interface=>create( i_name = '{interface}' i_interface = new_interface i_devclass = '{package}'{ordernum} ).
    ENDIF.
    phase = `save`.
    wb_interface->save( ).
    wb_interface->free( ).
    COMMIT WORK AND WAIT.
    phase = `activate`.
    cl_fp_wb_interface=>activate( i_name = '{interface}'{ordernum} ).
    COMMIT WORK AND WAIT.
{recorded}    DATA(check) = cl_fp_wb_interface=>load( i_name = '{interface}' ).
    LOOP AT CAST if_fp_interface( check->get_object( ) )->get_interface_data( )->get_parameters( )->get_import_parameters( ) INTO DATA(param).
      RETURN_VALUE( |import { param-name } { param-typing } { param-typename }| ).
    ENDLOOP.
    check->free( ).
    RETURN_VALUE( |{ COND #( WHEN exists = abap_true THEN `updated` ELSE `created` ) } and activated {interface} ({package})| ).
  CATCH cx_root INTO DATA(error).
    RETURN_VALUE( |interface step failed in { phase }| ).
    DATA(link) = CAST cx_root( error ).
    WHILE link IS BOUND.
      RETURN_VALUE( |{{ cl_abap_classdescr=>get_class_name( link ) }}: {{ link->get_text( ) }}| ).
      link = link->previous.
    ENDWHILE.
ENDTRY.
"""

CREATE_FORM = """\
" Create step B: create form {scratch} in package {package} on interface {interface}, with the layout of
" {source} (its config and locale packets, its layout type) and the candidate <template>.
" Every import parameter gets a context node: structure, loop (table) or data (element).
" An existing form there on {interface} only gets the nodes and fields it lacks (a parameter or a DDIC
" field added later); change its layout with the load step.
" Candidate template: {size} bytes, SHA1 {sha1}.
{target}SELECT SINGLE devclass FROM tadir WHERE pgmid = 'R3TR' AND object = 'SFPF' AND obj_name = '{scratch}'
  INTO @DATA(package).
DATA(exists) = xsdbool( sy-subrc = 0 ).
IF exists = abap_true AND package <> '{package}'.
  RETURN_VALUE( |{scratch} is not in package {package} ('{{ package }}'): nothing changed| ).
  RETURN.
ENDIF.
{ads_check}
DATA parts TYPE string_table.
DATA phase TYPE string VALUE `decompress`.
{lines}
TRY.
    DATA candidate TYPE xstring.
    cl_abap_gzip=>decompress_binary( EXPORTING gzip_in = cl_web_http_utility=>decode_x_base64( concat_lines_of( parts ) )
                                     IMPORTING raw_out = candidate ).
    DATA hash TYPE string.
    cl_abap_message_digest=>calculate_hash_for_raw( EXPORTING if_algorithm = 'SHA1' if_data = candidate
                                                    IMPORTING ef_hashstring = hash ).
    IF hash <> '{sha1}'.
      RETURN_VALUE( |payload SHA1 { hash } <> {sha1}: nothing changed| ).
      RETURN.
    ENDIF.
    DATA form TYPE REF TO if_fp_form.
    DATA wb_form TYPE REF TO if_fp_wb_form.
    IF exists = abap_true.
      phase = `load write mode`.
      wb_form = cl_fp_wb_form=>load( i_name = '{scratch}' i_mode = if_fp_wb_object=>c_mode_write i_dark = abap_true{ordernum} ).
      form = CAST if_fp_form( wb_form->get_object( ) ).
      IF form->get_interface_name( ) <> '{interface}'.
        wb_form->free( ).
        RETURN_VALUE( |{scratch} uses interface { form->get_interface_name( ) }, not {interface}: nothing changed| ).
        RETURN.
      ENDIF.
    ELSE.
      phase = `layout of {source}`.
      DATA(base) = cl_fp_wb_form=>load( i_name = '{source}' ).
      DATA(base_layout) = CAST if_fp_form( base->get_object( ) )->get_layout( ).
      DATA(xdp) = cl_abap_codepage=>convert_from( base_layout->get_layout_data( ) ).
      FIND PCRE `<template\\b[^>]*xfa-template/[^>]*>[\\s\\S]*?</template>` IN xdp MATCH OFFSET DATA(offset) MATCH LENGTH DATA(length).
      IF sy-subrc <> 0.
        base->free( ).
        RETURN_VALUE( |no <template> in the layout of {source}: nothing created| ).
        RETURN.
      ENDIF.
      xdp = replace( val = xdp off = offset len = length with = cl_abap_codepage=>convert_from( candidate ) ).
      DATA(uuid) = to_lower( cl_system_uuid=>create_uuid_c36_static( ) ).
      GET TIME STAMP FIELD DATA(now).
      REPLACE FIRST OCCURRENCE OF PCRE `\\buuid="[^"]*"` IN xdp WITH |uuid="{{ uuid }}"|.
      IF sy-subrc <> 0.
        REPLACE FIRST OCCURRENCE OF `<xdp:xdp ` IN xdp WITH |<xdp:xdp uuid="{{ uuid }}" |.
      ENDIF.
      REPLACE FIRST OCCURRENCE OF PCRE `\\btimeStamp="[^"]*"` IN xdp WITH |timeStamp="{{ now TIMESTAMP = ISO }}Z"|.
      phase = `new form`.
      form = cl_fp_form=>create( ).
      form->set_interface_name( '{interface}' ).
      DATA(layout) = form->get_layout( ).
      layout->set_layout_type( base_layout->get_layout_type( ) ).
      layout->set_form_tech( base_layout->get_form_tech( ) ).
      layout->set_layout_data( cl_abap_codepage=>convert_to( xdp ) ).
      base->free( ).
    ENDIF.
    phase = `context`.
    DATA(context) = form->get_context( ).
    DATA(wb_interface) = cl_fp_wb_interface=>load( i_name = '{interface}' ).
    DATA(params) = CAST if_fp_interface( wb_interface->get_object( ) )->get_interface_data( )->get_parameters( )->get_import_parameters( ).
    wb_interface->free( ).
    LOOP AT params INTO DATA(param).
      DATA(existing) = CAST if_fp_node( context )->get_child_by_name( CONV #( param-name ) ).
      IF existing IS BOUND.
        " a field added to the DDIC type later does not reach an existing context node: add it
        " shortcut: one level only; fields of nested structures inside the type are not synced
        DATA(param_type) = cl_abap_typedescr=>describe_by_name( param-typename ).
        DATA(parent) = existing.
        IF param_type->kind = cl_abap_typedescr=>kind_table.
          param_type = CAST cl_abap_tabledescr( param_type )->get_table_line_type( ).
          parent = existing->get_child( ).
        ENDIF.
        IF param_type->kind = cl_abap_typedescr=>kind_struct AND parent IS BOUND.
          LOOP AT CAST cl_abap_structdescr( param_type )->components INTO DATA(component).
            IF parent->get_child_by_name( CONV #( component-name ) ) IS NOT BOUND.
              context->create_data( i_name = CONV #( component-name ) i_field = CONV #( |{ param-name }-{ component-name }| ) i_parent = parent ).
              RETURN_VALUE( |context field { param-name }-{ component-name } added| ).
            ENDIF.
          ENDLOOP.
        ENDIF.
        CONTINUE.
      ENDIF.
      " shortcut: TYPE <DDIC type> parameters only; LIKE and TYPE REF TO get no node
      CASE cl_abap_typedescr=>describe_by_name( param-typename )->kind.
        WHEN cl_abap_typedescr=>kind_struct.
          context->create_structure( i_name = CONV #( param-name ) i_field = CONV #( param-name ) ).
        WHEN cl_abap_typedescr=>kind_table.
          context->create_loop( i_name = CONV #( param-name ) i_table_name = CONV #( param-name ) ).
        WHEN cl_abap_typedescr=>kind_elem.
          context->create_data( i_name = CONV #( param-name ) i_field = CONV #( param-name ) ).
        WHEN OTHERS.
          RETURN_VALUE( |parameter { param-name }: no context node for type { param-typename }| ).
          CONTINUE.
      ENDCASE.
      RETURN_VALUE( |context node { param-name } added| ).
    ENDLOOP.
    IF exists = abap_false.
      phase = `create`.
      wb_form = cl_fp_wb_form=>create( i_name = '{scratch}' i_form = form i_devclass = '{package}' i_dark = abap_true{ordernum} ).
    ENDIF.
    phase = `save`.
    wb_form->save( ).
    wb_form->free( ).
    COMMIT WORK AND WAIT.
    phase = `activate`.
    cl_fp_wb_form=>activate( i_name = '{scratch}' i_dark = abap_true{ordernum} ).
    COMMIT WORK AND WAIT.
{recorded}    DATA(check) = cl_fp_wb_form=>load( i_name = '{scratch}' ).
    DATA(stored) = CAST if_fp_form( check->get_object( ) ).
    DATA(node) = CAST if_fp_node( stored->get_context( ) )->get_child( ).
    WHILE node IS BOUND.
      RETURN_VALUE( |context { node->get_name( ) } state { node->get_state( ) }| ).
      node = node->get_successor( ).
    ENDWHILE.
    RETURN_VALUE( |{ COND #( WHEN exists = abap_true THEN `updated` ELSE `created` ) } and activated {scratch}: interface { stored->get_interface_name( ) }, layout { xstrlen( stored->get_layout( )->get_layout_data( ) ) } bytes| ).
    check->free( ).
  CATCH cx_root INTO DATA(error).
    RETURN_VALUE( |form step failed in { phase }| ).
    DATA(link) = CAST cx_root( error ).
    WHILE link IS BOUND.
      RETURN_VALUE( |{{ cl_abap_classdescr=>get_class_name( link ) }}: {{ link->get_text( ) }}| ).
      link = link->previous.
    ENDWHILE.
ENDTRY.
"""

DELETE_INTERFACE = """\
" Delete interface {interface} of package {package} (delete its forms first).
{target}SELECT SINGLE devclass FROM tadir WHERE pgmid = 'R3TR' AND object = 'SFPI' AND obj_name = '{interface}'
  INTO @DATA(package).
IF package <> '{package}'.
  RETURN_VALUE( |{interface} is not in package {package} ('{{ package }}'): not deleted| ).
  RETURN.
ENDIF.
TRY.
    cl_fp_wb_interface=>delete( i_name = '{interface}'{ordernum} ).
    COMMIT WORK AND WAIT.
    RETURN_VALUE( |deleted {interface}| ).
  CATCH cx_fp_api INTO DATA(error).
    RETURN_VALUE( |delete failed: { error->get_text( ) }| ).
ENDTRY.
"""

TARGET = """\
" target: package {package}, request {transport}. Checked before any change.
SELECT SINGLE devclass FROM tdevc WHERE devclass = '{package}' INTO @DATA(target_package).
IF sy-subrc <> 0.
  RETURN_VALUE( |package {package} does not exist: nothing changed| ).
  RETURN.
ENDIF.
" a top-level workbench request, still modifiable, owned by the user who runs this
SELECT SINGLE trkorr FROM e070
  WHERE trkorr = '{transport}' AND strkorr = @space AND trfunction = 'K' AND trstatus IN ( 'D', 'L' ) AND as4user = @sy-uname
  INTO @DATA(own_request).
IF sy-subrc <> 0.
  RETURN_VALUE( |{transport} is not a modifiable workbench request of { sy-uname }: nothing changed| ).
  RETURN.
ENDIF.
"""

RECORDED = """\
    " the object must now be in the request or one of its tasks
    SELECT SINGLE e071~trkorr FROM e071 INNER JOIN e070 ON e070~trkorr = e071~trkorr
      WHERE e071~pgmid = 'R3TR' AND e071~object = '{kind}' AND e071~obj_name = '{name}'
        AND ( e070~trkorr = '{transport}' OR e070~strkorr = '{transport}' )
      INTO @DATA(recorded_in).
    RETURN_VALUE( |{kind} {name}: { COND #( WHEN sy-subrc = 0 THEN |recorded in { recorded_in }| ELSE `NOT IN REQUEST {transport}` ) }| ).
"""

DATA_HEAD = """\
" --data: fill the parameters with real rows. Each required parameter is a data reference in
" bindings, e.g. ASSIGN bindings[ name = 'HEADER' ]-value->* TO FIELD-SYMBOL(<header>)."""

DELETE = """\
" Step 4: delete {scratch}. Then confirm with a TADIR query that it is gone.
{target}SELECT SINGLE devclass FROM tadir WHERE pgmid = 'R3TR' AND object = 'SFPF' AND obj_name = '{scratch}'
  INTO @DATA(package).
IF package <> '{package}'.
  RETURN_VALUE( |{scratch} is not in package {package} ('{{ package }}'): not deleted| ).
  RETURN.
ENDIF.
TRY.
    cl_fp_wb_form=>delete( i_name = '{scratch}' i_dark = abap_true{ordernum} ).
    COMMIT WORK AND WAIT.
    RETURN_VALUE( |deleted {scratch}| ).
  CATCH cx_fp_api INTO DATA(error).
    RETURN_VALUE( |delete failed: { error->get_text( ) }| ).
ENDTRY.
"""


REPORT_HEAD = """\
REPORT {report}.
" Throwaway $TMP report: {purpose}
" Run each step as its own run, in this order: {order}
PARAMETERS step TYPE i DEFAULT {first}.

CLASS sfp_steps DEFINITION.
  PUBLIC SECTION.
{declarations}
ENDCLASS.

START-OF-SELECTION.
  TRY.
      CASE step.
{cases}
      ENDCASE.
    CATCH cx_root INTO DATA(error).
      WRITE / error->get_text( ).
  ENDTRY.

CLASS sfp_steps IMPLEMENTATION.
"""


def as_method(name, code):
    body = re.sub(r"RETURN_VALUE\( (.*) \)\.$", r"WRITE / \1.", code, flags=re.M)
    if "RETURN_VALUE" in body:
        # only one-line RETURN_VALUE( ... ). calls convert; a split one would not compile in a report
        sys.exit("%s: put each RETURN_VALUE( ... ). on one line (also in a --data snippet)" % name)
    body = "\n".join(("    " + line) if line else "" for line in body.splitlines())
    return "  METHOD %s.\n%s\n  ENDMETHOD.\n" % (name, body)


def braces(template, **values):
    """str.format that leaves ABAP string templates alone: only {source}/{scratch}/... are filled."""
    out = template
    for key, value in values.items():
        out = out.replace("{%s}" % key, value)
    return out.replace("{{", "{").replace("}}", "}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", help="existing form: copied (layout mode) or the base whose packets a new form reuses")
    parser.add_argument("--scratch", help="$TMP form to write, Z or Y: a copy of --source, or with --interface the new form")
    parser.add_argument("--xdp", help="candidate layout: a full XDP or a <template> block")
    parser.add_argument("--interface", help="create mode: the new form's interface (created when --param is given)")
    parser.add_argument("--param", action="append", default=[], metavar="NAME=DDIC_TYPE",
                        help="create mode: an import parameter of the interface, TYPE a DDIC structure, table type or element")
    parser.add_argument("--package", help="package to create or change in (default $TMP); needs --transport")
    parser.add_argument("--transport", help="your modifiable workbench request for --package, e.g. DEVK900123")
    parser.add_argument("--data", help="ABAP snippet that fills the render parameters with real rows")
    parser.add_argument("--save-pdf", nargs=2, metavar=("OUTPUT_TXT", "PDF"),
                        help="decode the PDF: lines of a render step run with --pdf into a PDF file")
    parser.add_argument("--check-pdf", metavar="PDF", help="check --expect values in an existing PDF file")
    parser.add_argument("--expect", action="append", default=[], metavar="VALUE",
                        help="with --save-pdf or --check-pdf: a value that must appear in the PDF text")
    parser.add_argument("--expect-file", metavar="FILE", help="like --expect, one value per line")
    parser.add_argument("--spec", help="CSV field mapping or XSD: compare its field names with the candidate's bindings")
    parser.add_argument("--with-delete", action="store_true",
                        help="create mode: also write 8_delete/9_delete_interface, for a new $TMP test form only")
    parser.add_argument("--in-place", action="store_true",
                        help="layout mode: change the layout of the existing form --scratch (check, load, render; no copy, blank control or delete)")
    parser.add_argument("--negative", action="store_true", help="also write the negative-control load step")
    parser.add_argument("--pdf", action="store_true", help="render step also prints the PDF as base64")
    parser.add_argument("--out", help="output folder (default: the XDP's folder)")
    parser.add_argument("--backup", action="store_true", help="write backup.abap: the whole form --scratch as XML")
    parser.add_argument("--save-backup", nargs=2, metavar=("OUTPUT_TXT", "XML"),
                        help="decode the BACKUP: lines of a backup run into an XML file")
    parser.add_argument("--restore", metavar="XML", help="write restore.abap: replace form --scratch with this backup")
    parser.add_argument("--report", help="also write REPORT.abap: all steps in one $TMP report for SA38 "
                                         "(when no execute_abap tool is available)")
    args = parser.parse_args()
    if args.expect_file:
        if not os.path.isfile(args.expect_file):
            parser.error("--expect-file not found: " + args.expect_file)
        with open(args.expect_file, encoding="utf-8-sig") as handle:
            args.expect += [line.strip() for line in handle if line.strip()]
        if not args.expect:
            parser.error("--expect-file has no values")
    if args.expect and not (args.save_pdf or args.check_pdf):
        parser.error("--expect needs --save-pdf or --check-pdf")
    if args.spec and (args.save_pdf or args.check_pdf):
        parser.error("--spec checks a layout (--xdp), not a PDF")
    if args.save_pdf:
        text = open(args.save_pdf[0], encoding="utf-8").read()
        # take the PDF lines up to the first PDF_END: some runners print their output twice
        end = re.search(r"PDF_END:(\d+)", text)
        if not end:
            sys.exit("no PDF_END line: the output is incomplete")
        b64 = "".join(re.findall(r"PDF:([A-Za-z0-9+/=]+)", text[:end.start()]))
        pdf = base64.b64decode(b64)
        if not pdf.startswith(b"%PDF") or len(pdf) != int(end.group(1)):
            sys.exit(f"decoded {len(pdf)} bytes, expected {end.group(1)}: lines missing or doubled")
        open(args.save_pdf[1], "wb").write(pdf)
        print("wrote", args.save_pdf[1], len(pdf), "bytes")
        if args.expect:
            check_expected(pdf, args.expect)
        return
    if args.save_backup:
        text = open(args.save_backup[0], encoding="utf-8").read()
        end = re.search(r"BACKUP_END:(\d+):([0-9A-F]{40})", text)
        if not end:
            sys.exit("no BACKUP_END line: the output is incomplete")
        packed = base64.b64decode("".join(re.findall(r"BACKUP:([A-Za-z0-9+/=]+)", text[:end.start()])))
        try:
            xml = zlib.decompress(packed, -15)  # cl_abap_gzip writes raw deflate, no gzip header
        except zlib.error:
            sys.exit("the BACKUP: lines do not decode: lines missing, doubled or cut")
        if len(xml) != int(end.group(1)) or hashlib.sha1(xml).hexdigest().upper() != end.group(2):
            sys.exit(f"decoded {len(xml)} bytes, expected {end.group(1)} with SHA1 {end.group(2)}: lines missing or doubled")
        open(args.save_backup[1], "wb").write(xml)
        print("wrote", args.save_backup[1], len(xml), "bytes, SHA1", end.group(2))
        return
    if args.backup or args.restore:
        if not args.scratch or args.xdp or args.interface or args.source:
            parser.error("--backup and --restore take --scratch (and --out); not --xdp, --interface or --source")
        name = args.scratch.upper()
        package = (args.package or "$TMP").upper()
        transport = (args.transport or "").upper()
        if (package == "$TMP") != (not transport):
            parser.error("--package and --transport go together; leave both out for $TMP")
        if transport and (not re.fullmatch(r"[A-Z/][A-Z0-9_/]{0,29}", package) or not re.fullmatch(r"[A-Z0-9]{3}K\d{6}", transport)):
            sys.exit("--package must be a transportable package (not $...) and --transport a request such as DEVK900123")
        if not re.fullmatch(r"[A-Z0-9_/]{1,30}", name) or (args.restore and not NAME_RE.fullmatch(name)):
            sys.exit("not a valid form name (a restore target must start with Z or Y): " + name)
        out = args.out or "."
        os.makedirs(out, exist_ok=True)
        if args.backup:
            text, file_name = braces(BACKUP, scratch=name), "backup.abap"
        else:
            backup = open(args.restore, "rb").read()
            if b"<asx:abap" not in backup[:300]:
                sys.exit(args.restore + " is not a backup XML (use --save-backup first)")
            lines, sha1, size = abap_payload(backup)
            ordernum = " i_ordernum = '%s'" % transport if transport else ""
            text = braces(RESTORE, scratch=name, package=package, ordernum=ordernum, lines=lines, sha1=sha1, size=str(size),
                          target=braces(TARGET, package=package, transport=transport) if transport else "",
                          recorded=braces(RECORDED, kind="SFPF", name=name, transport=transport) if transport else "")
            file_name = "restore.abap"
        if args.report:
            # the same code as a $TMP report for the deploy-a-file + background-job routes
            report = args.report.upper()
            if not NAME_RE.fullmatch(report):
                sys.exit("report name must start with Z or Y: " + report)
            body = re.sub(r"RETURN_VALUE\( (.*) \)\.$", r"WRITE / \1.", text, flags=re.M)
            if "RETURN_VALUE" in body:
                sys.exit("internal: a RETURN_VALUE call is split over lines")
            text, file_name = "REPORT %s.\n\nSTART-OF-SELECTION.\n%s" % (report.lower(), body), report.lower() + ".prog.abap"
        long = [n for n, line in enumerate(text.splitlines(), 1) if len(line) > 255]
        if long:
            sys.exit("%s: line %d is over 255 characters" % (file_name, long[0]))
        with open(os.path.join(out, file_name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print("wrote", os.path.join(out, file_name))
        return
    if args.check_pdf:
        if not args.expect:
            parser.error("--check-pdf needs --expect")
        check_expected(open(args.check_pdf, "rb").read(), args.expect)
        return
    if args.spec and args.xdp and not args.scratch:
        check_spec(args.spec, template_block(open(args.xdp, encoding="utf-8").read()))
        return
    in_place = args.in_place or bool(args.transport and not args.interface)
    if not (args.scratch and args.xdp and (args.source or in_place)):
        parser.error("--scratch and --xdp are required, and --source unless --in-place")
    if args.in_place and args.interface:
        parser.error("--in-place is for layout mode; create mode already changes an existing form")
    if args.param and not args.interface:
        parser.error("--param needs --interface")

    package = (args.package or "$TMP").upper()
    transport = (args.transport or "").upper()
    if (package == "$TMP") != (not transport):
        parser.error("--package and --transport go together; leave both out for $TMP")
    if transport and (not re.fullmatch(r"[A-Z/][A-Z0-9_/]{0,29}", package) or not re.fullmatch(r"[A-Z0-9]{3}K\d{6}", transport)):
        sys.exit("--package must be a transportable package (not $...) and --transport a request such as DEVK900123")
    scratch, source = args.scratch.upper(), (args.source or "").upper()
    interface = (args.interface or "").upper()
    for name in [scratch] + ([interface] if args.param else []):
        if not NAME_RE.fullmatch(name):
            sys.exit("new object names must start with Z or Y, max 30 chars: " + name)
    # every name lands inside ABAP quotes: allow only characters an object name can have
    for name in filter(None, (source, interface)):
        if not re.fullmatch(r"[A-Z0-9_/]{1,30}", name):
            sys.exit("not a valid object name: " + name)
    if args.with_delete and (transport or not args.interface):
        sys.exit("--with-delete is for a new create-mode test form in $TMP only")
    if args.negative and (in_place or interface):
        sys.exit("--negative is for the $TMP layout-mode test only")
    # create mode on an existing form does not read --source, so the form itself is fine there
    if scratch == source and not interface:
        sys.exit("scratch and source must differ")
    params = []
    for spec in args.param:
        name, _, typename = spec.partition("=")
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,29}", name.upper()) or not re.fullmatch(r"[A-Z/][A-Z0-9_/]{0,29}", typename.upper()):
            sys.exit("--param must be NAME=DDIC_TYPE: " + spec)
        params.append("( name = '%s' typing = 'TYPE' typename = '%s' )" % (name.upper(), typename.upper()))
    block = template_block(open(args.xdp, encoding="utf-8").read())
    if args.spec:
        check_spec(args.spec, block)
    out = args.out or os.path.dirname(os.path.abspath(args.xdp))
    os.makedirs(out, exist_ok=True)

    def write(name, text):
        with open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print("wrote", os.path.join(out, name))

    ordernum = " i_ordernum = '%s'" % transport if transport else ""
    target = braces(TARGET, package=package, transport=transport) if transport else ""

    def recorded(kind, name):
        return braces(RECORDED, kind=kind, name=name, transport=transport) if transport else ""

    common = dict(source=source, scratch=scratch, interface=interface, package=package, ordernum=ordernum,
                  target=target, transport=transport, ads_check=ADS_CHECK)
    roots = binding_roots(block)
    names = binding_names(block)
    print("binding roots:", ", ".join(roots) or "none")
    lines, sha1, size = abap_payload(block)
    print("candidate template bytes", size, "SHA1", sha1)
    data = DATA_HEAD + "\n" + open(args.data, encoding="utf-8").read().rstrip() if args.data else ""
    # the snippet goes in after braces(), so its own braces stay as written
    render = braces(RENDER, pdf_out=PDF_OUT if args.pdf else "", **common).replace("{data}", data)
    # one item per line: ABAP rejects source lines over 255 characters
    roots_abap = "\n      ".join("( `%s` )" % r for r in roots)
    names_abap = "\n      ".join("( `%s` )" % n for n in names)

    # each step: (report step number, method name, file name, code)
    steps = []
    if interface:
        if params:
            steps.append((0, "create_interface", "0_create_interface.abap",
                          braces(CREATE_INTERFACE, params="\n  ".join(params), recorded=recorded("SFPI", interface), **common)))
        steps.append((1, "create_form", "1_create_form.abap",
                      braces(CREATE_FORM, lines=lines, sha1=sha1, size=str(size), recorded=recorded("SFPF", scratch), **common)))
        # the interface check, run on the new form itself
        steps.append((2, "interface", "2_check.abap",
                      braces(INTERFACE, roots=roots_abap, names=names_abap, **dict(common, source=scratch))))
        steps.append((3, "render", "3_render.abap", render))
        purpose = "create interface/form %s from an XDP layout, check, render." % scratch
        order = "0, 1, 2, 3" if params else "1, 2, 3"
        # no delete steps for package objects: a delete there is recorded in the request
        # opt-in: on a form that existed before, 8 would delete the user's form
        if args.with_delete and not transport:
            # numbered away from the run order: in layout mode 4 is the render
            steps.append((8, "delete", "8_delete.abap", braces(DELETE, **common)))
            if params:
                steps.append((9, "delete_interface", "9_delete_interface.abap", braces(DELETE_INTERFACE, **common)))
            order += " (8 and 9 delete the form and the interface)" if params else " (8 deletes the form)"
    elif in_place:
        # an existing form of the package, changed in place: check, load, render; no copy, blank control or delete
        steps.append((0, "interface", "0_interface.abap",
                      braces(INTERFACE, roots=roots_abap, names=names_abap, **dict(common, source=scratch))))
        steps.append((2, "load", "2_load.abap", braces(LOAD, lines=lines, sha1=sha1, size=str(size), recorded=recorded("SFPF", scratch), **common)))
        steps.append((4, "render", "3_render.abap", render))
        purpose = "load a tested XDP layout into the existing form %s (package %s)." % (scratch, package)
        order = "0, 2, 4"
    else:
        steps.append((0, "interface", "0_interface.abap",
                      braces(INTERFACE, roots=roots_abap, names=names_abap, **common)))
        steps.append((1, "copy", "1_copy.abap", braces(COPY, **common)))
        steps.append((2, "load", "2_load.abap", braces(LOAD, lines=lines, sha1=sha1, size=str(size), recorded=recorded("SFPF", scratch), **common)))
        if args.negative or args.report:
            neg_lines, neg_sha1, neg_size = abap_payload(negative(block))
            steps.append((3, "load_negative", "2_load_negative.abap",
                          braces(LOAD, lines=neg_lines, sha1=neg_sha1, size=str(neg_size), recorded=recorded("SFPF", scratch), **common)))
        steps.append((4, "render", "3_render.abap", render))
        steps.append((5, "delete", "4_delete.abap", braces(DELETE, **common)))
        purpose = "load an XDP layout into %s, check it through ADS, delete it." % scratch
        order = "0, 1, 4, 2, 4, 3, 4, 5 (0 = interface check, first 4 = baseline, 3 = blank control)"

    for _, method, file_name, code in steps:
        # +4: the report indents each step into a method body
        long = [n for n, line in enumerate(code.splitlines(), 1) if len(line) + 4 > 255]
        if long:
            sys.exit("%s: line %d is over 251 characters (ABAP limit 255 with the report indent)" % (file_name, long[0]))
        write(file_name, code)
    if args.report:
        report = args.report.upper()
        if not NAME_RE.fullmatch(report):
            sys.exit("report name must start with Z or Y: " + report)
        text = braces(REPORT_HEAD, report=report.lower(), purpose=purpose, order=order, first=str(steps[0][0]),
                      declarations="\n".join("    CLASS-METHODS %s RAISING cx_static_check." % m for _, m, _, _ in steps),
                      cases="\n".join("        WHEN %d. sfp_steps=>%s( )." % (n, m) for n, m, _, _ in steps))
        text += "".join(as_method(m, code) for _, m, _, code in steps) + "ENDCLASS.\n"
        write(report + ".abap", text)


if __name__ == "__main__":
    main()
