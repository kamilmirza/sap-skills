# SAP public cloud (S/4HANA Cloud Public Edition, BTP ABAP environment)

Tested on S/4HANA 2023 on-premise only, with APIs released for cloud development; nothing here
was run in a cloud system. There is no SFP in the cloud, so the scripts of this skill do not run
there.

## Pick the path

| Task | Path |
|---|---|
| Change an SAP-delivered output form (delivery note, invoice, order confirmation) in S/4HANA Cloud Public Edition | Key-user path |
| Render a PDF from your own ABAP Cloud code (developer extensibility, BTP ABAP environment) | Developer path |

## Developer path (ABAP Cloud): render an XDP with released APIs

1. Data: a CDS view entity for the root, with an association for the items, exposed in a
   service definition (no service binding needed). Then
   `cl_fp_fdp_services=>get_instance( iv_service_definition = '<SRVD>' iv_root_node = '<CDS
   ENTITY>' )`. The root node is the entity name, not an alias in the service definition;
   without it, value-help entities give "Multiple root nodes defined".
2. `get_keys( )`, fill the key values, `get_xsd( )` for the schema, `read_to_xml( keys )` for the
   data. Shape: `Form / <ROOT ENTITY> / fields` and each association as `_<NAME>` wrapping
   repeated `<ITEM ENTITY>` rows; field names upper case.
3. Render:

   ```abap
   cl_fp_ads_util=>render_pdf( EXPORTING iv_xml_data   = xml
                                         iv_xdp_layout = xdp
                                         iv_locale     = 'en_US'
                               IMPORTING ev_pdf        = pdf
                                         ev_pages      = pages ).
   ```

   Errors come as `cx_fp_ads_util` with only "ADS error". Check the XDP before the call the way
   `sfp_steps.py` does (xfa-template namespace on `<template>`, well-formed XML).

XDP bindings for that data: a root subform named `Form`, a subform named like the root entity
(fields bind by name), a repeating row subform (`<occur min="0" max="-1"/>`) with
`<bind match="dataRef" ref="$._ITEM.<ITEM ENTITY>[*]"/>`. No config packet was needed.

Proof is the same as in SFP: the PDF's `xmpMM:DocumentID` carries the `uuid` of the XDP you
passed, and a render with unmatched bindings is the blank control (smaller, no data text). Check
your rendering class with ATC variant `ABAP_CLOUD_READINESS` and use only released objects.

Where the XDP lives in the cloud system was not tested: current BTP documentation stores it as a
Forms object in ADT and reads it with `cl_fp_form_reader=>create_form_reader( name )->get_layout(
)`; older setups use the template store of the BTP Forms service by Adobe through a REST client
(`/v1/forms/{form}/templates`). Some FDP method names differ by release (for example `_v2`
variants); read the class in the target system.

## Key-user path: custom form templates (from SAP documentation, not tested)

SAP-delivered output forms are changed with the key-user app for form templates (Maintain Form
Templates): copy the SAP template, download it, edit the XDP, upload it, then assign it in output
management. The download contains the template's data schema (XSD): check every binding of the
edited XDP against it, plus the namespace and well-formed XML. The skill cannot upload or render
in the cloud: give the user the checked file and these steps, and the check after upload: preview the
template in the app or issue output for a test document, and look for the changed text in the PDF.
