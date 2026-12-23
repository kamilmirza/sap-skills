"""Worked example: ZDYNPRO_EXAMPLE, an order screen with header, tabstrip (item table, ALV grid) and a dialog box."""
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))  # in your own folder: the absolute path of this skill's scripts
from gui_status import Gui  # noqa: E402
from screen_file import Screen  # noqa: E402

P = "ZDYNPRO_EXAMPLE"
AREA = (49, 193)  # lines, columns of the tabstrip's subscreens: drawn big, resize=True shrinks them to the window

main = Screen(P, "0100", "Order: header and tabs", size=(60, 200))
main.frame("HEADER_FRAME", 1, 1, 196, 5, "Order")
main.text("T_ORDER", 2, 3, "Order", label=True)
main.field("ORDER_HEADER-NUMBER", 2, 18, "C", "CHAR", 10, output_only=True)
main.text("T_STATE", 2, 45, "Status", label=True)
main.status_icon("STATE_ICON", 2, 60, 40, 20)
main.text("T_CARRIER", 3, 3, "Airline", label=True)
main.dictionary_field("SCARR-CARRID", 3, 18, "C", "CHAR", 3, flg3="80")
main.field("CARRIER_NAME", 3, 24, "C", "CHAR", 20, output_only=True)
main.text("T_DATE", 3, 45, "Delivery date", label=True)
main.field("ORDER_HEADER-DELIVERY_DATE", 3, 60, "D", "DATS", 10, f4_button=True)
main.text("T_PRIORITY", 4, 3, "Priority", label=True)
main.field("ORDER_HEADER-PRIORITY", 4, 18, "C", "CHAR", 20, dropdown="")  # "" = list box without function code; 20: room for the text of the entry
main.checkbox("ORDER_HEADER-URGENT", 4, 60, "Urgent")
main.tabstrip("TABS", 7, 1, 196, 52, "TAB_AREA", [("TAB_ITEMS", "Items"), ("TAB_GRID", "Summary")], resize=True)
main.okcode()
main.flow = [
    "PROCESS BEFORE OUTPUT.",
    "  MODULE status_0100.",
    "  CALL SUBSCREEN tab_area INCLUDING sy-repid tab_screen.",
    "PROCESS AFTER INPUT.",
    "  MODULE exit_command AT EXIT-COMMAND.",
    "  CHAIN.",
    "    FIELD scarr-carrid.",
    "    FIELD order_header-delivery_date.",
    "    MODULE check_header ON CHAIN-REQUEST.",
    "  ENDCHAIN.",
    "  CALL SUBSCREEN tab_area.",
    "  MODULE user_command_0100.",
]

items = Screen(P, "0110", "Tab Items: table control", kind="I", size=AREA)
items.table_control("ITEM_CONTROL", 3, 1, 190, 46, "Items", [
    dict(name="ITEM-POSITION", heading="Item", kind="field", ityp="N", fmt="NUMC", leng=4, output_only=True),
    dict(name="ITEM-DESCRIPTION", heading="Description", kind="field", ityp="C", fmt="CHAR", leng=40, lowercase=True),
    dict(name="ITEM-QUANTITY", heading="Quantity", kind="field", ityp="I", fmt="INT4", leng=11),
    dict(name="ITEM-DONE", heading="Done", kind="checkbox"),
], selection="ITEM-MARK", fixed_columns=1, resize=True)
items.pushbutton("B_ADD", 1, 1, "@17@ Add item", "ITEM_ADD", quickinfo="Add a line")
items.pushbutton("B_DELETE", 1, 18, "@18@ Delete marked", "ITEM_DELETE", quickinfo="Delete the marked lines")
items.okcode("")
items.flow = [
    "PROCESS BEFORE OUTPUT.",
    "  MODULE items_output.",
    "  LOOP AT items INTO item WITH CONTROL item_control.",
    "  ENDLOOP.",
    "PROCESS AFTER INPUT.",
    "  LOOP AT items.",
    "    CHAIN.",
    "      FIELD item-description.",
    "      FIELD item-quantity.",
    "      FIELD item-done.",
    "      FIELD item-mark.",
    "      MODULE item_input ON CHAIN-REQUEST.",
    "    ENDCHAIN.",
    "  ENDLOOP.",
]

grid = Screen(P, "0120", "Tab Summary: ALV grid", kind="I", size=AREA)
grid.custom_control("GRID_AREA", 1, 1, 190, 47, resize=True)
grid.okcode("")
grid.flow = ["PROCESS BEFORE OUTPUT.", "  MODULE grid_output.", "PROCESS AFTER INPUT."]

box = Screen(P, "0900", "Dialog box: release note", kind="M", size=(8, 70))
box.text("T_NOTE", 2, 2, "Note", label=True)
box.field("RELEASE_NOTE", 2, 12, "C", "CHAR", 50, lowercase=True, required=True)
box.okcode()
box.flow = ["PROCESS BEFORE OUTPUT.", "  MODULE status_0900.", "PROCESS AFTER INPUT.",
            "  MODULE exit_command AT EXIT-COMMAND.", "  MODULE user_command_0900."]

gui = Gui(P)
gui.function("BACK", "Back", type="E")
gui.function("EXIT", "Exit", type="E")
gui.function("CANCEL", "Cancel", type="E", icon="ICON_CANCEL")
gui.function("SAVE", "Save", icon="ICON_SYSTEM_SAVE")
gui.function("RELEASE", "Release", icon="ICON_RELEASE")
gui.function("OK", "Continue", icon="ICON_OKAY")
gui.status("MAIN", keys={"03": "BACK", "11": "SAVE", "12": "CANCEL", "15": "EXIT", "05": "RELEASE"}, toolbar=["RELEASE"],
           menus=[("Order", ["SAVE", "RELEASE", "-", "EXIT"]), ("Goto", ["BACK", "CANCEL"])])
gui.status("POPUP", kind="dialog", keys={"00": "OK", "12": "CANCEL"}, toolbar=["OK", "CANCEL"])
gui.title("MAIN", "Order &1")
gui.title("POPUP", "Release order")

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "out"
OUT.mkdir(exist_ok=True)
for screen in (main, items, grid, box):
    screen.write(OUT)
gui.write(OUT)
(OUT / "zdynpro_example.abap").write_bytes((HERE / "zdynpro_example.abap").read_bytes())
