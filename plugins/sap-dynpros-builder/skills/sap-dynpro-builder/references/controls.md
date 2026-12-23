# Controls in a dynpro

A control lives in a container. Create container and control in a PBO module the first time only, keep the references global,
and refresh afterwards. `cl_gui_cfw=>flush( )` is needed only when you read something back from the control at once.

| Container | Use |
|---|---|
| `NEW cl_gui_custom_container( container_name = 'GRID_AREA' )` | a custom control on the screen |
| `NEW cl_gui_docking_container( side = cl_gui_docking_container=>dock_at_left extension = 250 )` | a side panel without any element on the screen |
| `NEW cl_gui_splitter_container( parent = container rows = 2 columns = 1 )`, then `get_container( row = 1 column = 1 )` | several controls in one area |
| `NEW cl_gui_dialogbox_container( ... )` | a floating window (handle event close) |

The dynpro splitter (`s.splitter`) divides subscreens, the splitter container divides controls.

## ALV: which one
- Read only: `CL_SALV_TABLE=>FACTORY( r_container = ... container_name = 'GRID_AREA' )`. Headings come from each column's data element: `c LENGTH 10` shows
  none, `char10` showed an unrelated label from another application. Set `set_short_text`, `set_medium_text` and `set_long_text`
  per column; the medium text alone was not enough for a `char10` column (seen).
  Double-click on a SALV in a container: `SET HANDLER h->double_click FOR salv->get_event( )` with
  `METHODS double_click FOR EVENT double_click OF cl_salv_events_table IMPORTING row column`, then
  `cl_gui_cfw=>set_new_ok_code( 'LOAD' )` to get a PAI (seen). Functions: `grid->get_functions( )->set_all( )`.
- Editable, own buttons, drag and drop: `CL_GUI_ALV_GRID`.

```abap
CLASS grid_events DEFINITION.
  PUBLIC SECTION.
    METHODS toolbar FOR EVENT toolbar OF cl_gui_alv_grid IMPORTING e_object.
    METHODS user_command FOR EVENT user_command OF cl_gui_alv_grid IMPORTING e_ucomm.
    METHODS data_changed FOR EVENT data_changed OF cl_gui_alv_grid IMPORTING er_data_changed.
    METHODS double_click FOR EVENT double_click OF cl_gui_alv_grid IMPORTING e_row.
ENDCLASS.
```
```abap
grid = NEW #( i_parent = container ).
catalog = VALUE #( ( fieldname = 'QUANTITY' coltext = 'Quantity' edit = abap_true ref_table = 'VBAP' ref_field = 'KWMENG' ) ).
SET HANDLER events->toolbar events->user_command events->data_changed FOR grid.
grid->set_table_for_first_display( EXPORTING is_layout = VALUE #( zebra = abap_true sel_mode = 'A' )
                                   CHANGING  it_outtab = rows it_fieldcatalog = catalog ).
grid->register_edit_event( cl_gui_alv_grid=>mc_evt_modified ).
grid->set_ready_for_input( 1 ).
```
The output table must stay alive: a global table or an attribute, never a local one. Before saving call
`grid->check_changed_data( )`. Refresh with `refresh_table_display( is_stable = VALUE #( row = abap_true col = abap_true ) )`.
`catalog` without `ref_table` needs `inttype`, `intlen`, `decimals`. Total row: `do_sum = abap_true`.
Cells locked per row: a column `styles TYPE lvc_t_styl` and `is_layout-stylefname = 'STYLES'`.
Colour: a field `color TYPE lvc_t_scol` and `is_layout-ctab_fname`. Status light: `is_layout-excp_fname`.
Cell colour, the disabled style and `excp_fname` were seen working.

## Tree
`CL_GUI_ALV_TREE` for columns, `CL_SIMPLE_TREE_MODEL` / `CL_GUI_SIMPLE_TREE` for a plain navigation tree.
Simple tree: node table with fields of `treev_node` plus a text field, `add_nodes( table_structure_name = 'MTREESNODE' node_table = nodes )`.
`MTREESNODE-TEXT` holds 30 characters; for longer texts use your own Dictionary structure. The table structure goes to `add_nodes`, not to
the constructor.
Register events before they can fire:
```abap
tree->set_registered_events( events = VALUE #( ( eventid = cl_gui_simple_tree=>eventid_node_double_click appl_event = abap_true ) ) ).
SET HANDLER events->node_double_click FOR tree.
```
Register double-click or selection change, not both (ILLEGAL_EVENT_COMBINATION, seen). Change nodes with `node_set_text`,
`node_set_n_image` (seen) or `add_nodes` (new nodes only).

## Drag and drop
Seen working: a grid row dragged to a tree node.

```abap
drop->add( flavor = 'ITEM' dragsrc = abap_false droptarget = abap_true effect = cl_dragdrop=>move ).   " target: tree
drop->get_handle( IMPORTING handle = drop_handle ).                                                     " node-dragdropid = drop_handle
drag->add( flavor = 'ITEM' dragsrc = abap_true droptarget = abap_false effect = cl_dragdrop=>move ).    " source: grid
drag->get_handle( IMPORTING handle = drag_handle ).                        " is_layout-s_dragdrop = VALUE #( row_ddid = drag_handle )
```
Grid event `ondrag` (`e_row`, `e_dragdropobj`) puts your own object into `e_dragdropobj->object`; tree event `on_drop` (`node_key`,
`drag_drop_object`) casts it back and moves the line.

## Events and PAI
A system event (`appl_event = space`) runs the handler only. An application event (`'X'`) runs PBO / PAI; call
`cl_gui_cfw=>dispatch( )` first thing in user_command (seen). To make a handler run the screen's PAI with your own function code:
`cl_gui_cfw=>set_new_ok_code( new_code = 'DETAIL' ).` (seen: PAI ran).

## Text, HTML, pictures
- `CL_GUI_TEXTEDIT`: `set_text_as_r3table`, `get_text_as_r3table`, `set_readonly_mode( 1 )`, `set_toolbar_mode( 0 )`.
  `get_text_as_r3table` raises POTENTIAL_DATA_LOSS for any line width (255 too) unless the editor uses wordwrap at fixed position:
  pass `EXCEPTIONS OTHERS = 1`, the table is still filled.
- `CL_GUI_HTML_VIEWER` (seen): `load_data( IMPORTING assigned_url = url CHANGING data_table = html )`, `show_url( url )`; events `sapevent`.
- `CL_GUI_TIMER` (seen): `interval = 10`, `run( )`, event finished: run again for a repeating timer.

## Leaving
Create containers under `IS NOT BOUND`: a grid in a dialog box created that way showed again on the second open. Read an editor's text
before its block closes. A floating `cl_gui_dialogbox_container`: in its close handler call `free( )` and `CLEAR` the container and grid references,
then the next open builds a new box with the grid (seen). `free( )` without `CLEAR`, or `set_visible( abap_false )`, showed nothing on
the second open; `CLEAR` without `free( )` left the old box open next to the new one; an empty handler does not close the window.
