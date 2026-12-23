"""Prepare the screen files for a manual upload in SE51 (Utilities > Upload).

Usage: python upload_files.py <folder>                      lists the data elements whose upper / lower case rule is needed
       python upload_files.py <folder> --lower MAKTX,TXZ01  writes <folder>/upload/ : files with the rule set, and STEPS.md
The installer report takes the rule from the Dictionary; an uploaded file has to carry it. --lower names the elements that keep lower
case (--lower none if there is none), all others turn input into capitals.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import program_source  # noqa: E402
from screen_file import COLUMNS, Screen  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--lower")
    options = parser.parse_args()
    source = program_source(options.folder)
    assert source, "no .abap file: the data elements of the fields are unknown"
    screens = [Screen.load(p) for p in sorted(options.folder.glob("*_[0-9][0-9][0-9][0-9].txt"))]
    assert screens, f"no screen files (<program>_<number>.txt) in {options.folder}"
    typed = [(s, r, source.data_element(r[0].upper())) for s in screens for r in s.rows
             if r[COLUMNS["ITYP"]].strip() == "C" and r[COLUMNS["FILL"]].strip() == "" and r[COLUMNS["LTYP"]] != "O"]
    elements = sorted({e for _, _, e in typed if e})
    if options.lower is None:
        names = ", ".join(f"'{e}'" for e in elements if "-" not in e)
        fields = " OR ".join("( f~tabname = '{}' AND f~fieldname = '{}' )".format(*e.split("-")) for e in elements if "-" in e)
        print("Which of these keep lower case (LOWERCASE = X)?")
        if names:
            print("SELECT e~rollname, d~lowercase FROM dd04l AS e INNER JOIN dd01l AS d ON d~domname = e~domname "
                  f"WHERE e~as4local = 'A' AND d~as4local = 'A' AND e~rollname IN ( {names} )")
        if fields:
            print("SELECT f~tabname, f~fieldname, d~lowercase FROM dd03l AS f INNER JOIN dd01l AS d ON d~domname = f~domname "
                  f"WHERE f~as4local = 'A' AND d~as4local = 'A' AND ( {fields} )")
        return
    lower = {e.strip().upper() for e in options.lower.split(",")} - {"NONE", ""}
    unknown = sorted(lower - set(elements))
    assert not unknown, f"no field uses {unknown}"
    for _, r, element in typed:
        if element:
            flags = int(r[COLUMNS["FLG2"]], 16) & ~2 | (2 if element in lower else 0)
            r[COLUMNS["FLG2"]] = f"{flags:02X}"
    out = options.folder / "upload"
    out.mkdir(exist_ok=True)
    program = screens[0].program
    steps = [f"# Upload the screens of {program}", "", f"1. SE38: create {program} if it does not exist, put in the ABAP source and activate it. The screens need its modules.",
             "2. For each file below: SE51, program and number, Create. If SE51 says that the screen exists, stop: the upload would replace it.",
             "   Enter the short text and the type, then Utilities > Upload, choose the file (encoding UTF-8), Save, Activate.", ""]
    for s in screens:
        path = s.write(out)
        kind = {"I": "Subscreen", "M": "Modal dialog box"}.get(s.kind, "Normal")
        steps.append(f"   - {path.name}: {s.description} ({kind})")
    (out / "STEPS.md").write_text("\n".join(steps) + "\n", encoding="utf-8")
    print(f"{len(screens)} files and STEPS.md in {out}")


if __name__ == "__main__":
    main()
