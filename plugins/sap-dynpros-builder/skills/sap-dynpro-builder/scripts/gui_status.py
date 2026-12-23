"""Describe the GUI statuses and titles of a program; installer.py turns them into calls of the Menu Painter API.

    gui = Gui("ZORDER")
    gui.function("BACK", "Back", type="E")                       # E = exit command, runs MODULE ... AT EXIT-COMMAND
    gui.function("SAVE", "Save", icon="ICON_SYSTEM_SAVE")
    gui.status("MAIN", keys={"03": "BACK", "11": "SAVE", "05": "CHECK"}, toolbar=["CHECK"],
               menus=[("Order", ["SAVE", "-", "EXIT"])])
    gui.status("POPUP", kind="dialog", keys={"00": "OK", "12": "CANCEL"}, toolbar=["OK", "CANCEL"])
    gui.status("CTX", kind="context", menus=[("Item", ["DETAIL", "DELETE"])])
    gui.title("MAIN", "Order &1")
    gui.write(folder)

Standard toolbar keys: 03 Back, 11 Save, 12 Cancel, 15 Exit, 71 Find, 84 Find next, 80-83 first / previous / next / last
page, 86 Print. Others: 00 Enter, 02 F2 and double-click, 05-09 F5-F9, 13-24 Shift+F1 to Shift+F12.
"""
import json
from pathlib import Path

from screen_file import file_name

KINDS = {"screen": "D", "dialog": "P", "context": "C"}  # the only stored types; a list uses "screen"


class Gui:
    def __init__(self, program):
        self.program, self.functions, self.statuses, self.titles, self.copies = program.upper(), {}, [], {}, []

    def function(self, code, text, type="", icon="", info=""):
        """type: "" normal, "E" exit command, "S" system (CS on key 02 = AT CURSOR-SELECTION), "T" transaction code."""
        assert len(code) <= 20 and len(text) <= 40 and type in ("", "E", "S", "T"), code
        self.functions[code] = {"text": text, "type": type, "icon": icon, "info": info}

    def status(self, name, kind="screen", keys=None, toolbar=(), menus=()):
        """keys {key number: function code}; toolbar: functions on the application toolbar (each needs a key here);
        menus [(title, [function code or "-"])]: the menu bar, or the one menu of a context status."""
        keys = keys or {}
        used = [*keys.values(), *toolbar, *(c for _, codes in menus for c in codes if c != "-")]
        unknown = sorted({c for c in used if c not in self.functions})
        assert not unknown, f"status {name}: functions not defined: {unknown}"
        without_key = [c for c in toolbar if c not in keys.values()]
        assert not without_key, f"status {name}: toolbar functions need a key: {without_key}"
        assert len(name) <= 20 and (kind == "screen" or kind in KINDS), name
        assert kind != "context" or len(menus) == 1, f"status {name}: a context status has exactly one menu"
        assert kind != "dialog" or not menus, f"status {name}: a dialog box has no menu bar"
        assert len(menus) <= 6 and all(len(codes) <= 15 for _, codes in menus), f"status {name}: too many menus or entries"
        self.statuses.append({"name": name, "kind": kind, "keys": keys, "toolbar": list(toolbar),
                              "menus": [[title, list(codes)] for title, codes in menus]})

    def copy_standard(self, name, buttons=(), program="SAPLSLVC_FULLSCREEN", status="STANDARD_FULLSCREEN"):
        """Own copy of a standard ALV status plus own buttons [(code, text, icon)], for CL_SALV_TABLE set_screen_status."""
        free = ["07", "09", "13", "14", "16", "17", "18", "19", "20", "21", "22", "23", "24", "26", "27"]
        assert len(buttons) <= len(free), "too many buttons"
        self.copies.append({"name": name, "program": program, "status": status, "buttons": [
            {"code": code, "text": text, "icon": icon, "key": key} for (code, text, icon), key in zip(buttons, free)]})

    def title(self, code, text):
        """&1 to &9 are filled by SET TITLEBAR code WITH ..."""
        self.titles[code] = text

    def write(self, folder):
        path = Path(folder) / f"{file_name(self.program)}.gui.json"
        path.write_text(json.dumps(vars(self), indent=1), encoding="utf-8")
        return path
