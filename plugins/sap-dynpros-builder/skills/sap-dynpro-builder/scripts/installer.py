"""Write one ABAP report that creates the screens and GUI statuses of a program inside SAP (no upload dialog).

Usage: python installer.py <folder> [--name ZMY_INSTALLER] [--package $TMP] [--request <transport>] [--replace 0100,MAIN] [--existing MAIN]
Runs check.py on <folder> first and writes nothing while it reports errors.
Reads every screen file (*.txt) and the *.gui.json of one program in <folder>; writes <NAME>.abap there.
The target program must exist and be active first. A screen, status or title that exists is reported as EXISTS and not touched, unless
--replace names it. OK at the start of a line means it worked. Run it with SA38, SE38 F8 or any tool that can run a report.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import main as check, program_source  # noqa: E402
from preview import read_se51  # noqa: E402
from screen_file import file_name, read_text  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent.parent / "assets/installer_template.abap"


def chunks(text, indent):
    """An ABAP string expression for text, in literals that stay well below 255 characters per line."""
    escaped = [{"\\": "\\\\", "|": "\\|", "{": "\\{", "}": "\\}", "\t": "\\t"}.get(c, c) for c in text]
    parts, part = [], ""
    for piece in escaped:
        if len(part) + len(piece) > 180:
            parts.append(part)
            part = ""
        part += piece
    return f"\n{indent}&& ".join(f"|{p}|" for p in [*parts, part])


def literal(text):
    return "'" + text.replace("'", "''") + "'"


def screen_lines(path):
    lines = read_text(path).split("\n")
    out = [f"  CLEAR lines."]
    for line in lines:
        line = line.rstrip("\r\n")
        if line.strip() or line:
            # Trailing TABs only separate empty columns: dropped to keep the report small
            out.append(f"  APPEND {chunks(line.rstrip(chr(9)), '    ')} TO lines.")
    return "\n".join([*out, f"  install_screen( lines )."])


def gui_source(gui):
    """VALUE rows for RS_CUA_INTERNAL_WRITE. Menus, menu bars and key settings are numbered from 000001."""
    fun, keys, buttons, menu_texts, menus, bars, statuses, members, docs = ([] for _ in range(9))
    toolbar = {code for status in gui["statuses"] for code in status["toolbar"]}
    for code, f in gui["functions"].items():
        icon = f" icon_id = {f['icon'].lower()} text_name = {literal(f['icon'])}" if f["icon"] else ""
        if icon and code in toolbar:  # without it the toolbar shows the icon alone
            icon += f" icon_text = {literal(f['text'])}"
        info = f" info_text = {literal(f['info'])}" if f["info"] else ""
        kind = f" type = {literal(f['type'])}" if f["type"] else ""
        fun.append(f"( code = {literal(code)}{kind} fun_text = {literal(f['text'])}{icon}{info} )")
    menu_no = bar_no = key_no = 0
    for status in gui["statuses"]:
        kind = {"screen": "D", "dialog": "P", "context": "C"}[status["kind"]]
        row = [f"code = {literal(status['name'])} modal = '{kind}'"]
        used = dict.fromkeys([*status["keys"].values(), *(c for _, codes in status["menus"] for c in codes if c != "-")])
        members += [f"( status = {literal(status['name'])} function = {literal(code)} )" for code in used]
        first_menu = menu_no + 1
        for title, codes in status["menus"]:
            menu_no += 1
            menu_texts.append(f"( code = '{menu_no:06d}' text = {literal(title)} )")
            for number, code in enumerate(codes, start=1):
                ref = "ref_type = 'S' ref_code = '<S1>'" if code == "-" else f"ref_type = 'F' ref_code = {literal(code)} ref_no = '001'"
                menus.append(f"( code = '{menu_no:06d}' no = '{number:02d}' {ref} )")
        if kind == "C":
            statuses.append(f"( {row[0]} ctxcode = '{menu_no:06d}' )")
            continue
        key_no += 1
        row.append(f"pfkcode = '{key_no:06d}' butcode = '0001'")
        docs += [f"( modal = '{kind}' obj_type = 'P' obj_code = '{key_no:06d}' )",
                 f"( modal = '{kind}' obj_type = 'B' obj_code = '{key_no:06d}' sub_code = '0001' )"]
        if status["menus"]:
            bar_no += 1
            row.append(f"actcode = '{bar_no:06d}'")
            docs.append(f"( modal = '{kind}' obj_type = 'A' obj_code = '{bar_no:06d}' )")
            bars += [f"( code = '{bar_no:06d}' no = '{n:02d}' menucode = '{first_menu + n - 1:06d}' )"
                     for n in range(1, len(status["menus"]) + 1)]
        keys += [f"( code = '{key_no:06d}' pfno = '{key}' funcode = {literal(code)} )" for key, code in sorted(status["keys"].items())]
        key_of = {code: key for key, code in status["keys"].items()}
        buttons += [f"( pfk_code = '{key_no:06d}' no = '{n:02d}' pfno = '{key_of[code]}' )"
                    for n, code in enumerate(status["toolbar"], start=1)]
        statuses.append(f"( {' '.join(row)} )")

    def table(name, rows, common=""):
        return f"  new-{name} = VALUE #( {common}\n    " + "\n    ".join(rows) + " )." if rows else ""

    return "\n".join(filter(None, [
        table("functions", fun, "text_type = 'S' textno = '001'"), table("keys", keys, "funno = '001'"),
        table("buttons", buttons, "code = '0001'"), table("menu_texts", menu_texts, "text_type = 'S'"),
        table("menus", menus), table("menu_bars", bars), table("statuses", statuses, "int_note = program"),
        table("status_functions", members), table("attributes", docs, "int_note = program"),
        table("titles", [f"( code = {literal(c)} text = {literal(t)} )" for c, t in gui["titles"].items()]),
        *(f"  extra = VALUE #( " + " ".join(f"( code = {literal(b['code'])} text = {literal(b['text'])} key = '{b['key']}'"
          + (f" icon = {b['icon'].lower()}" if b["icon"] else "") + " )" for b in c["buttons"]) + " ).\n"
          f"  task = VALUE #( program = {literal(c['program'])} status = {literal(c['status'])} name = {literal(c['name'])} ).\n  PERFORM copy_status." for c in gui.get("copies", [])),
        "  PERFORM write_gui."]))


def case_rules(folder, program, screens):
    """Screen field -> data element, read from the ABAP source: the report asks the Dictionary whether it keeps lower case."""
    source = program_source(folder)
    if not source:
        print("WARN: no .abap file in the folder: no case rules from data elements, input fields may turn input into capitals", file=sys.stderr)
        return ""
    fields = {r["FNAM"].upper() for p in screens for r in read_se51(p)[1] if r["ITYP"].strip() == "C" and r["FILL"].strip() in ("", "0")}
    pairs = sorted((f, source.data_element(f)) for f in fields if f and source.data_element(f))
    return "\n".join(f"    ( name = {literal(f)} type = {literal(e)} )" for f, e in pairs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--name")
    parser.add_argument("--package", default="$TMP")
    parser.add_argument("--request", default="")
    parser.add_argument("--replace", default="", help="after the user agreed: 0100,MAIN or ALL. Without it nothing existing is changed")
    parser.add_argument("--existing", default="", help="as in check.py: statuses or titles the program already has")
    options = parser.parse_args()
    # the check runs here, so no installer is written for files that fail it
    if check(options.folder, [e.strip().upper() for e in options.existing.split(",") if e.strip()]):
        sys.exit("installer not written: check.py found errors, fix them and run installer.py again")
    screens = sorted(options.folder.glob("*_[0-9][0-9][0-9][0-9].txt"))
    guis = list(options.folder.glob("*.gui.json"))
    programs = {p.stem[:-5].replace("#", "/") for p in screens} | {p.name[:-9].replace("#", "/") for p in guis}
    assert len(programs) == 1, f"one program per folder, found {sorted(programs)}"
    program = programs.pop()
    own = program if program[0] in "YZ/" else f"Z{program}"  # SAPL...: the report needs a customer name
    name = (options.name or f"{own[:26]}_INS").upper()
    assert len(name) <= 30
    forms = [f"FORM screen_{p.stem[-4:]}.\n{screen_lines(p)}\nENDFORM.".replace("  install_screen( lines ).", "  PERFORM install_screen.") for p in screens]
    calls = [f"  PERFORM screen_{p.stem[-4:]}." for p in screens]
    if guis:
        source = gui_source(json.loads(guis[0].read_text(encoding="utf-8")))
        forms.append(f"FORM gui.\n{source}\nENDFORM.")
        calls.append("  PERFORM gui.")
    report = TEMPLATE.read_text(encoding="utf-8")
    for key, value in {"NAME": name.lower(), "PROGRAM": program, "PACKAGE": options.package.upper(), "REQUEST": options.request.upper(),
                       "REPLACE": " ".join(f"( `{name}` )" for name in filter(None, options.replace.upper().split(","))),
                       "CALLS": "\n".join(calls), "CASE_RULES": case_rules(options.folder, program, screens), "FORMS": "\n\n".join(forms)}.items():
        report = report.replace(f"<<{key}>>", value)
    assert max(map(len, report.splitlines())) <= 255
    path = options.folder / f"{file_name(name.lower())}.abap"
    path.write_text(report, encoding="utf-8", newline="\n")
    print(f"{path.name}: {len(screens)} screens, {'GUI status' if guis else 'no GUI status'}, {len(report) // 1024} KB")


if __name__ == "__main__":
    main()
