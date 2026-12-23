# SFP API reference

| Need | Call |
|---|---|
| Read a form | `cl_fp_wb_form=>load( i_name )`, `->get_object( )` cast to `if_fp_form`, `->get_layout( )->get_layout_data( )`, `->get_interface_name( )`, `->free( )` |
| Write the layout | `load( i_name i_mode = if_fp_wb_object=>c_mode_write i_dark = abap_true )` → `get_layout( )->set_layout_data( xstring )` → `save( )` → `free( )` → `COMMIT WORK AND WAIT` |
| Copy / activate / delete | `cl_fp_wb_form=>copy( i_name i_source i_devclass i_dark )`, `activate( i_name i_dark )`, `delete( i_name i_dark )`, each + COMMIT |
| Interface | form `get_interface_name( )` → `cl_fp_wb_interface=>load( i_name )` → `get_object( )` cast to `if_fp_interface` → `get_interface_data( )` → `get_parameters( )->get_import_parameters( )` / `get_table_parameters( )` (TFPIOPAR: `name`, `typing`, `typename`, `optional`) and `get_global_definitions( )->get_global_data( )` |
| Context | form `get_context( )` cast to `if_fp_node`: `get_child( )`, `get_successor( )`, `get_name( )`, `get_state( )` (`A` active, `I` inactive) |
| Generated FM and its parameters | `FP_FUNCTION_MODULE_NAME` (`i_name` → `e_funcname`); parameters in FUPARAREF (`paramtype = 'I'`, `optional = space` = required); pool in TFDIR-PNAME |
| Render | `FP_JOB_OPEN` (`sfpoutputparams-getpdf`/`nodialog`) → generated FM (`/1BCDWB/DOCPARAMS`, `/1BCDWB/FORMOUTPUT` type `fpformoutput`: `pdf`, `pages`) → `FP_JOB_CLOSE`; on error `FP_GET_LAST_ADS_ERRSTR` (`e_adserrstr`) |
| Create an interface | `cl_fp_interface=>create( i_interface_type = space )` → `get_interface_data( )->get_parameters( )->set_import_parameters( tfpiopar )` → `cl_fp_wb_interface=>create( i_name i_interface i_devclass )` → `save( )`, `free( )`, COMMIT, `cl_fp_wb_interface=>activate( i_name )` |
| Create a form | `cl_fp_form=>create( )` → `set_interface_name( )`; `get_layout( )`: `set_layout_type( )`, `set_form_tech( )` (copy both from a working form), `set_layout_data( )`; context nodes; `cl_fp_wb_form=>create( i_name i_form i_devclass i_dark = abap_true )` → `save( )`, COMMIT, `activate( )` |
| Context nodes | `get_context( )` (`if_fp_context`): `create_structure( i_name i_field )`, `create_loop( i_name i_table_name )`, `create_data( i_name i_field i_parent i_before )`; a structure's child field is `'PARAM-FIELD'`, a loop's work area is its first child; `remove_node( )`; `get_child_by_name( )` |
| Package and request | `create( … i_devclass = <package> i_ordernum = <request> )`; `load( … i_mode = c_mode_write i_ordernum )`, `activate( … i_ordernum )`, `delete( … i_ordernum )` on both classes; all optional. Request check: `E070` trfunction `K`, trstatus D/L, strkorr empty, as4user = sy-uname; recorded check: `E071` joined to `E070` on the request or its tasks |
| ADS answers | `cl_fp=>get_reference( )->create_pdf_object( connection = cl_fp=>get_ads_connection( ) )->get_version_info( )`: the ADS version string; a destination that does not exist raises `cx_fp_runtime_usage` ("Invalid HTTP connection") |
| Whole form as XML (backup, restore) | `cl_fp_helper=>convert_form_to_xstring( if_fp_form )` / `convert_xstring_to_form( xstring )`: interface name, context and layout in one XML; restore = `delete`, then `create( i_name i_form i_devclass i_dark )`, `save( )`, COMMIT, `activate( )`. The interface pair: `convert_interface_to_xstring` / `convert_xstring_to_interface`. A re-export is not byte-identical; compare renders |
| Lock | a write-mode `load` of a form open in another session raises `cx_fp_api_repository` "Object already locked" (lock object `EFPFORM`, held on FPCONTEXT) |
| XLIFF ids | `set_layout_data( i_layout_data i_set_xliff_ids = abap_false )` stops SAP adding `xft-xliff:id` and the `<tags>` block on save but keeps ids already there; the default (`abap_true`) keeps texts translatable, so leave it |
| Exceptions | `cx_fp_api` (superclass of `cx_fp_api_usage`, `_repository`, `_internal`) |

The FM is named `/1BCDWB/SM…` per form and changes with every copy: always resolve it with
`FP_FUNCTION_MODULE_NAME` and call it dynamically.

The ADS, whole-form XML, lock and XLIFF rows follow abapGit's SFPF/SFPI object handlers
(github.com/abapGit/abapGit, `zcl_abapgit_object_sfpf`, MIT licence); each was tested on S/4HANA 2023.
