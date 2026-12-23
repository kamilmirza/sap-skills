"""Write SAP Screen Painter files (SE51 > Utilities > Upload/Download) element by element.

Format: ../references/file-format.md. Each Screen method adds the rows of one element with the attribute bytes that SAP's
own screens use (observed screens) or that SAP's converter RPY_DYNPRO_CVT_FROM_EXTFORMAT wrote. In the comments below,
"oracle" means: taken from that converter's output.
line and col are 1-based screen positions. Run a build script that ends with screen.write(folder) per screen.
"""
import sys
from pathlib import Path

STAMP = ("20260101", "000000")  # DGEN / TGEN; the installer sets them again
# SCR_CHFLD column widths in file order (DD03L). A %_PARAMS row is one D023S row (TYPE 10 + CONTENT 512) moved into
# this 1126-character structure, so the download cuts it at these widths.
WIDTHS = (132, 1, 4, 3, 2, 2, 2, 2, 2, 3, 3, 1, 3, 3, 3, 3, 3, 1, 1, 20, 5, 3, 3, 3, 132, 132, 3, 3, 3, 3, 132,
          255, 255)
COLUMNS = {name: i for i, name in enumerate(
    "FNAM ITYP TYPE LENG FLG1 FLG2 FLG3 FMB1 FMB2 LINE COLN LTYP LANF LBLK LREP FMKY DIDX FILL COLR PAID UCNV AGLT ADEZ "
    "AUTH WNAM DMAC GRP1 GRP2 GRP3 GRP4 STXT RES1 RES2".split())}
INPUT_HELP = {"none": "1C", "temporary": "18", "permanent": "0C"}  # FMB2 for POSS_ENTRY 0 / 1 / 2 (oracle)
TAB_POSITION = {"top": "08", "bottom": "04", "right": "02", "left": "01"}  # strip FLG1, MSEUSBIT FLG1TAB-FLG1TRG


_cp1252_noted = set()


def read_text(path):
    """A screen file as text: UTF-8 (what write() makes), or cp1252 when SAP GUI downloaded it with the Windows code page."""
    data = Path(path).read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        if path not in _cp1252_noted:
            _cp1252_noted.add(path)
            print(f"note: {path} is not UTF-8, read as cp1252", file=sys.stderr)
        return data.decode("cp1252")


def file_name(program):
    """/NS/PROG as a file name: #NS#PROG."""
    return program.replace("/", "#")


def num(value):
    return str(value).rjust(3)


def bits(*flags):
    """OR two-digit hex flag bytes: bits("80", "01") == "81"."""
    value = 0
    for flag in flags:
        value |= int(flag, 16)
    return f"{value:02X}"


def row(name="", ityp="", fmt="CHAR", leng=0, flg1="00", flg2="00", flg3="00", fmb1="00", fmb2="00",
        line=0, coln=0, ltyp="", lanf=0, lblk=0, lrep=0, didx=0, fill="", paid="", ucnv="", aglt=0, adez=0,
        auth="", wnam="", dmac="", groups=(), stxt="", template=True, res1=None):
    """One SCR_CHFLD row: the 33 columns in file order (references/file-format.md section 5)."""
    res = [" "] * 255
    for pos, value in (res1 or {}).items():
        res[pos - 1:pos - 1 + len(value)] = value.upper() if pos == 229 else value  # ctmenu: FORM names are upper case
    # STXT stores blanks as "_" and is padded with "_" to the length (include LSIFPF11); containers have none.
    # So a literal "_" in a text comes out as a blank (seen): refuse it.
    assert "_" not in stxt, f"{name}: STXT shows '_' as a blank, a literal underscore cannot be uploaded"
    stxt = stxt.replace(" ", "_").rjust(min(leng, 132) if stxt == "V" else 0, "_").ljust(min(leng, 132), "_") if template else ""
    grp = (list(groups) + [""] * 4)[:4]
    return [name, ityp, fmt, num(leng), flg1, flg2, flg3, fmb1, fmb2, num(line), num(coln), ltyp,
            num(lanf), num(lblk), num(lrep), "", num(didx), fill, "", paid, ucnv, num(aglt), num(adez),
            str(auth), wnam, dmac, *grp, stxt, "".join(res).rstrip(), ""]


def param_row(d023s):
    """One %_PARAMS line: the D023S row cut into the 33 SCR_CHFLD columns, trailing blanks of each column dropped
    (leading blanks inside a column stay)."""
    assert len(d023s) <= 522
    text, columns, start = d023s.ljust(sum(WIDTHS)), [], 0
    for width in WIDTHS:
        columns.append(text[start:start + width].rstrip())
        start += width
    return "\t".join(columns)


class Screen:
    # write() adds the cursor modules to the flow logic: the cursor stays on the field the user left, also after a pushbutton (buttons and
    # row marks get screen group 4 = BTN). Without them SAP moves it. False = the program places the cursor itself on this screen.
    keep_cursor = True

    def __init__(self, program, number, description, kind=" ", next_screen=None, size=(27, 120), group="",
                 cursor="", hold_data=False, keep_scroll=False, no_toolbar=False, no_execute=False, compress=True,
                 fiori_enlargement=True, ctmenu=""):
        """kind: " " normal, "I" subscreen, "M" modal dialog box. size = maintenance size NOLI x NOCO.
        Header (oracle): group = DGRP (sy-dyngr); cursor = CUPO, the element that gets the cursor (30 characters in
        the file); hold_data = HDAT 'X'; MILI x'80' plus 0x40 runtime compression (compress=False clears it),
        0x20 no_execute (template, not generated), 0x08 keep_scroll, 0x04 no_toolbar; fiori_enlargement=False is
        CUAN 'L'. ctmenu: CTMENU param row, the screen's context menu FORM on_ctmenu_<ctmenu>."""
        assert len(description) <= 60 and len(group) <= 4 and len(cursor) <= 30 and len(ctmenu) <= 20
        self.program, self.number, self.description, self.kind = program, number, description, kind
        self.next_screen, self.size = next_screen or number, size
        self.group, self.cursor, self.hold_data = group, cursor, hold_data
        self.mili = (0x80 | (0x40 if compress else 0) | (0x20 if no_execute else 0) | (0x08 if keep_scroll else 0)
                     | (0x04 if no_toolbar else 0))
        self.cuan = "G" if fiori_enlargement else "L"
        self.rows, self.flow, self.link, self.valp, self.params = [], [], 100, 0, []
        if ctmenu:  # D023S_M: CTMENUFLG blank, CTMENUPROG 40 blank, CTMENUSTAT (oracle)
            ctmenu = ctmenu.upper()  # a lower-case name never calls FORM on_ctmenu_<name>
            self.params.append(("CTMENU", "CTMENU".ljust(10) + " " + " " * 40 + ctmenu))

    @classmethod
    def load(cls, path, program=None, number=None):
        """Read a Screen Painter file (SE51 download) to change or copy it: screen.find("ITEM-TEXT") gives the rows of an
        element, set a column by its name in COLUMNS, add new elements with the normal methods, then write()."""
        lines = [line.rstrip("\r").split("\t") for line in read_text(path).split("\n")]
        mark = {line[0]: i for i, line in enumerate(lines) if line[0].startswith("%_")}
        head = lines[mark["%_HEADER"] + 1][0].ljust(127)
        screen = cls(program or head[:40].strip(), number or head[40:44], lines[mark["%_DESCRIPTION"] + 1][0], head[44],
                     head[45:49], (int(head[71:74]), int(head[74:77])), head[49:53].strip(), head[83:113].strip(),
                     head[81] != " ", fiori_enlargement=head[80] != "L")
        screen.keep_cursor = False
        screen.mili, screen.valp = int(head[59:62]), int(head[77:80])
        screen.rows = lines[mark["%_FIELDS"] + 1:mark["%_FLOWLOGIC"]]
        screen.flow = [line[0] for line in lines[mark["%_FLOWLOGIC"] + 1:mark["%_PARAMS"]]]
        for line in lines[mark["%_PARAMS"] + 1:]:
            content = "".join(cell.ljust(width) for cell, width in zip(line, WIDTHS)).rstrip()
            if content:
                screen.params.append((content[:10].strip(), content))
        screen.link = max([100, *(int(r[i]) for r in screen.rows for i in (12, 23) if r[i].strip().isdigit())])
        return screen

    def find(self, name):
        return [r for r in self.rows if r[0].upper() == name.upper()]

    def new_link(self):
        # Link numbers (AUTH) and loop numbers (LANF) share one counter from 101, as SE51 numbers them
        self.link += 1
        return self.link

    def add(self, **attributes):
        self.rows.append(row(**attributes))

    # Screen parameters (%_PARAMS); layouts read from SAP's converter output (oracle)
    def class_parameter(self, parname, clsname, scope=""):
        """D023S_C: PARNAME 30, CLSNAME 30, SCOPE 1 (RPY_DYPARA CLS_PNAME, CLS_CNAME, CLS_SCOPE)."""
        self.params.append(("CLASS", "CLASS".ljust(10) + parname.ljust(30) + clsname.ljust(30) + scope))

    def search_help_parameter(self, field, shlp_parameter, screen_field=None, shtype=""):
        """D023S_S: FIELDNAME 132, SHLPFIELD 30, SHFIELD 132, SHTYPE 1 = which screen field fills which parameter of the
        search help in the field's DMAC (DEMO_DYNPRO_F4_HELP_DYNPRO_0100: SHLP CARRIER / CARRID / CARRIER)."""
        self.params.append(("SHLP", "SHLP".ljust(10) + field.ljust(132) + shlp_parameter.ljust(30)
                            + (screen_field or field).ljust(132) + shtype))

    def property(self, element, element_type, text):
        """Property bag of one element (CL_DYNPRO_PROPERTY_BAG): header row H (EL_NAME 132, EL_TYPE 40), then the
        text in B rows of 500 characters. element_type as GET_PROP_LIST_FOR_ALL_TYPES names it, e.g. ENTRYFIELD;
        SAP's screens use <TextField><Name>label</Name></TextField> (the label of an entry field)."""
        pr_id = 1 + len({content[10:15] for kind, content in self.params if kind == "PROPERTY"})
        head = "PROPERTY".ljust(10) + f"{pr_id:05d}"
        self.params.append(("PROPERTY", head + "H000001" + element.ljust(132) + element_type))
        for index in range(0, len(text), 500):
            self.params.append(("PROPERTY", head + f"B{index // 500 + 2:06d}" + text[index:index + 500]))

    def text(self, name, line, col, value, label=False, bright=False, ctmenu="", groups=(), icon="", quickinfo="",
             label_right=False, dblclick=False):
        """label: RES1 249 = label on the left (LABELLEFT); label_right: RES1 250 (oracle). ctmenu: RES1 229 =
        FORM on_ctmenu_<ctmenu>. dblclick: RES1 251, the text answers a double-click like F2 (oracle).
        icon: two-character icon ID (ICON-ID without @, the icon must allow text fields: ICON-TEXTFIELD = X);
        quickinfo: tooltip. STXT then reads @0S\\Qtooltip@ text, or @\\Qtooltip@text without icon (observed)."""
        res1 = {249: "X"} if label else {}
        if label_right:
            res1[250] = "X"
        if dblclick:
            res1[251] = "X"
        if ctmenu:
            res1[229] = ctmenu
        visible = 0
        if icon or quickinfo:
            visible = len(value) + (3 if icon else 0)
            value = f"@{icon}" + (f"\\Q{quickinfo}" if quickinfo else "") + "@" + (f" {value}" if icon else value)
        self.add(name=name, leng=len(value), fmb1="38" if bright else "30", line=line, coln=col + 1, didx=visible,
                 groups=groups, stxt=value, res1=res1)

    def field(self, name, line, col, ityp, fmt, leng, output_only=False, bright=False, required=False,
              dropdown=None, f4_button=False, lowercase=False, visible=None, invisible=False, lead_zeros=False,
              right_justified=False, star_entry=False, no_reset=False, fixed_font=False, two_dimensional=False,
              set_parameter=False, get_parameter=False, paid="", no_template=False, input_help=None,
              dropdown_key=False, dropdown_abap=False, recommended=False, dblclick=False, ltr=False, bidi=False,
              ctmenu="", conversion_exit="", search_help="", ref_field="", with_icon=False, sign=False, fmb2=None,
              flg3=None, digits=0, decimals=0, **extra):
        """I/O field of a program variable. ityp / fmt / leng must match the ABAP type: C CHAR n, N NUMC n, D DATS 10,
        T TIMS 8, I INT4 11, P DEC or CURR / QUAN (output length). FMB1 31 = output only (39 bright), FLG3 A0 = required (the upload adds "?" to STXT),
        dropdown = function code of a listbox filled with VRM_SET_VALUES (RES1 2-3 "DL"; dropdown_key adds RES1 5
        "K" = list box with key, dropdown_abap RES1 4 "A" = values programmed in ABAP), f4_button: FMB2 18 as on SAP's
        DATS fields with an input help button, lowercase: FLG2 02 keeps lower case.
        Oracle bits: visible < leng = scrollable (FLG1 01, DIDX = visible length), no_template FLG1 04, star_entry
        FLG2 80 (ON *-INPUT), no_reset FLG2 40, right_justified FLG2 20, get_parameter FLG2 08, set_parameter FLG2 04
        (both with paid), fixed_font FMB1 40, invisible FMB1 04 (input shown as *), two_dimensional FMB1 02,
        input_help none / temporary / permanent = FMB2 1C / 18 / 0C, lead_zeros FILL 0, recommended RES1 254,
        dblclick RES1 251, ltr RES1 38, bidi RES1 39, ctmenu RES1 229, conversion_exit UCNV, search_help DMAC,
        ref_field WNAM (currency key or unit of a CURR or QUAN field), with_icon STXT @00@ (icon in the value).
        Numbers (ityp P): digits = AGLT, decimals = ADEZ of the ABAP type; sign=True (FLG3 10 plus a template ending in V)
        when the value can be negative, otherwise a negative value dumps with DYNPRO_FIELD_CONVERSION "Sign lost". fmb2: explicit format byte 2, e.g.
        08 on a field with a search help (DEMO_DYNPRO_F4_HELP_DYNPRO_0100 CARRIER). flg3: explicit FLG3 copied from
        an observed row (that CARRIER field has 88)."""
        assert not (set_parameter or get_parameter) or paid, f"{name}: SET/GET parameter needs paid"
        res1 = extra.pop("res1", {})
        if dropdown is not None:
            res1.update({2: "DL", 169: dropdown})
        if dropdown_abap:
            res1[4] = "A"
        if dropdown_key:
            res1[5] = "K"
        for position, wanted in ((254, recommended), (251, dblclick), (38, ltr), (39, bidi)):
            if wanted:
                res1[position] = "X"
        if ctmenu:
            res1[229] = ctmenu
        fmb1 = ("39" if bright else "31") if output_only else "00"
        self.add(name=name, ityp=ityp, fmt=fmt, leng=leng,
                 flg1=bits("80", "01" if visible and visible < leng else "00", "04" if no_template else "00"),
                 flg2=bits("02" if lowercase else "00", "80" if star_entry else "00", "40" if no_reset else "00",
                           "20" if right_justified else "00", "08" if get_parameter else "00",
                           "04" if set_parameter else "00"),
                 flg3=flg3 or bits("A0" if required else "80", "10" if sign else "00"),
                 fmb1=bits(fmb1, "40" if fixed_font else "00", "04" if invisible else "00",
                           "02" if two_dimensional else "00"),
                 fmb2=fmb2 or (INPUT_HELP[input_help] if input_help else ("18" if f4_button else "00")),
                 line=line, coln=col + 1, didx=extra.pop("didx", visible or 0), fill="0" if lead_zeros else "",
                 paid=paid, ucnv=conversion_exit, wnam=ref_field, dmac=search_help,
                 aglt=extra.pop("aglt", digits), adez=extra.pop("adez", decimals),
                 stxt="@00@" if with_icon else "V" if sign else "", res1=res1, **extra)

    def dictionary_field(self, name, line, col, ityp, fmt, leng, flg3="80", paid="", fmb2="08", aglt=None, res1=None,
                         dropdown=False, **extra):
        """Field with the Dictionary flag (FLG1 A0): type, checks and F4 come from the DDIC field.
        Copy FLG3 from the DDIC (04 = foreign key defined); AGLT = 2 x length (max 255) for every type unless aglt is given,
        as on SAP's CHAR fields. Defaults: fmb1 not set = 00, fmb2 08.
        Number fields as SAP stores them (BCALV_GRID_AND_POPUP_0200 SFLIGHT-PRICE): ityp P, fmb1 30, fmb2 00,
        AGLT = DDIC digits, ADEZ = decimals, DIDX = output length, WNAM = reference field (extra=...).
        dropdown: list box filled from the field's input help (RES1 2-3 DL, as observed on SFLIGHT-CURRENCY)."""
        res1 = dict({1: "X", 40: "00"} if res1 is None else res1)
        if dropdown:
            res1[2] = "DL"
        self.add(name=name, ityp=ityp, fmt=fmt, leng=leng, flg1="A0", flg3=flg3, fmb2=fmb2, line=line,
                 coln=col + 1, paid=paid, aglt=min(2 * leng, 255) if aglt is None else aglt, res1=res1, **extra)

    def dictionary_text(self, name, line, col, value, leng, flg3="00", paid="", ityp="2"):
        """Field label from the DDIC (FLG1 30; ITYP 1/2/3 = short/medium/long label in SAP's screens)."""
        self.add(name=name, ityp=ityp, leng=leng, flg1="30", flg3=flg3, fmb1="30", line=line, coln=col + 1,
                 paid=paid, stxt=value)

    def checkbox(self, name, line, col, label, fcode="", groups=(), button_right=False):
        """Button row + text row, both FILL C with one link number; fcode = function code on click.
        button_right (BUTT_RIGHT, oracle): the text row comes first at col, the box follows after the text."""
        link = self.new_link()
        box = dict(name=name, leng=1, flg1="80", flg3="80", line=line, fill="C", auth=link, groups=groups,
                   res1={169: fcode})
        text = dict(name=name, leng=len(label), fmb1="30", line=line, fill="C", auth=link, groups=groups,
                    stxt=label)
        if button_right:
            self.add(coln=col + 1, **text)
            self.add(coln=col + len(label) + 2, **box)
        else:
            self.add(coln=col + 1, **box)
            self.add(coln=col + 3, **text)

    def radio_group(self, buttons, line, col, fcode=""):
        """buttons = [(field, label)] on consecutive lines; every row of the group has the same link number."""
        link = self.new_link()
        for offset, (name, label) in enumerate(buttons):
            self.add(name=name, leng=1, flg1="80", flg3="80", line=line + offset, coln=col + 1, fill="A",
                     auth=link, res1={169: fcode})
            self.add(name=name, leng=len(label), fmb1="30", line=line + offset, coln=col + 3, fill="A",
                     auth=link, stxt=label, res1={249: "X"})

    def pushbutton(self, name, line, col, value, fcode, function_type="", quickinfo="", groups=()):
        """value may start with an icon code (@0W@). function_type: "" normal, "E" exit command
        (MODULE ... AT EXIT-COMMAND), "S" system (CS = AT CURSOR-SELECTION), "T" transaction, "P" local tab paging.
        RES1 168 = type, 169-188 = function code. quickinfo needs the icon: @0W\\Qtooltip@ text (observed).
        DIDX = visible length, as SE51 stores it."""
        visible = len(value)
        if quickinfo:
            assert value.startswith("@") and value[3] == "@", f"{name}: a quick info needs an icon"
            value = value[:3] + f"\\Q{quickinfo}" + value[3:]
        self.add(name=name, leng=len(value), fmb1="30", line=line, coln=col + 1, didx=visible, fill="P",
                 auth=self.new_link(), stxt=value, res1={168: function_type or " ", 169: fcode}, groups=groups)

    def push_template(self, name, line, col, leng, fcode, function_type="", icon=False, visible=None, groups=()):
        """Pushbutton whose text is the program field name (PUSH_TMPL: FILL P + FLG1 80, STXT "_"; ITYP C, FLG3 80
        as MP052600_2070 Q0526-PUSH2); icon: STXT @00@, the field then holds @xx@ text (ICON_CREATE, quick info too)."""
        self.add(name=name, ityp="C", leng=leng, flg1="80", flg3="80", fmb1="30", line=line, coln=col + 1,
                 didx=visible or leng, groups=groups,
                 fill="P", auth=self.new_link(), stxt="@00@" if icon else "",
                 res1={168: function_type or " ", 169: fcode})

    def infobutton(self, name, line, col, text=""):
        """Info button (INFOBUTTON, oracle): icon ICON_DIALGHELP @OH@ with an empty quick info, function type H,
        function code -HLD, RES1 253, no link number."""
        value = "@OH\\Q@" + (f" {text}" if text else "")
        self.add(name=name, leng=len(value), flg3="08", fmb1="30", line=line, coln=col + 1, didx=len(value) - 2,
                 fill="P", stxt=value, res1={168: "H", 169: "-HLD", 253: "X"})

    def okcode(self, name="OK_CODE"):
        """Every screen has this row; subscreens and dialog boxes without an OK field leave the name blank."""
        self.add(name=name, leng=20, flg1="80", flg2="10", line=255, coln=1, ltyp="O")

    # Boxes and controls: LENG = width, DIDX = height
    def frame(self, name, line, col, width, height, title="", ctmenu=""):
        self.add(name=name, leng=width, fmb1="30", line=line, coln=col + 1, didx=height, fill="R",
                 auth=self.new_link(), stxt=title, template=bool(title), res1={229: ctmenu} if ctmenu else {})

    def frame_template(self, name, line, col, width, height):
        """Frame whose title is the program field name (FRAME_TMPL: FILL R + FLG1 80, STXT "_" x width; ITYP C,
        FLG3 80 as SAPLKAL1_0065 GD_FRAME1)."""
        self.add(name=name, ityp="C", leng=width, flg1="80", flg3="80", fmb1="30", line=line, coln=col + 1,
                 didx=height, fill="R", auth=self.new_link())

    def status_icon(self, name, line, col, leng, visible):
        """Output field for an icon set with ICON_CREATE (DEMO_DYNPRO_STATUS_ICONS_0100 STATUS_ICON: ITYP C, FLG1 80,
        FLG3 80, FMB1 32 = 2-dimensional, STXT @00@ = with icon, DIDX = visible length)."""
        self.add(name=name, ityp="C", leng=leng, flg1="80", flg3="80", fmb1="32", line=line, coln=col + 1,
                 didx=visible, stxt="@00@")

    def custom_control(self, name, line, col, width, height, composite="", resize=False, groups=()):
        """resize=True (here and on subscreen areas, tabstrips and table controls): the area grows and shrinks with the
        window (FLG2 30). Container for CL_GUI_CUSTOM_CONTAINER( container_name = name ); AGLT/ADEZ = minimum lines/columns.
        composite: control composite name (RPY CU_CC_NAME), a CNTCMP param row (oracle: D023S_X CCID, CCPART H,
        CCNR 1, then D023S_XH CCTYPE CC, CCCUSTOM = element name, CCNAME)."""
        self.add(name=name, fmt="", leng=width, flg2="30" if resize else "00", fmb1="30", line=line, coln=col + 1,
                 didx=height, fill="U", groups=groups,
                 aglt=1, adez=1, auth=self.new_link(), template=False)
        if composite:
            ccid = 1 + sum(1 for kind, _ in self.params if kind == "CNTCMP")
            self.params.append(("CNTCMP", "CNTCMP".ljust(10) + f"{ccid:05d}H000001CC" + name.ljust(132) + composite))

    def subscreen_area(self, name, line, col, width, height, resize=False):
        """Flow logic: CALL SUBSCREEN name INCLUDING prog dynnr (PBO) and CALL SUBSCREEN name (PAI)."""
        self.add(name=name, fmt="", leng=width, flg2="30" if resize else "00", line=line, coln=col + 1, didx=height,
                 fill="B", aglt=1 if resize else 0, adez=1 if resize else 0, auth=self.new_link(), template=False)

    def _strip(self, name, line, col, width, height, tabs_at, resize):
        strip = self.new_link()
        self.add(name=name, fmt="", leng=width, flg1=TAB_POSITION[tabs_at], flg2="30" if resize else "00", line=line, coln=col + 1, ltyp="J",
                 lanf=strip, lblk=1, lrep=1, didx=height, fill="I", aglt=4, adez=7, template=False)
        return strip

    def _strip_area(self, strip, area, line, col, width, height, resize):
        self.add(name=area, fmt="", leng=width - 3, flg2="F0" if resize else "C0", fmb1="30", line=line + 2, coln=col + 2,
                 ltyp="I", lanf=strip, didx=height - 3, fill="B", aglt=3, adez=3, auth=self.new_link(),
                 template=False)

    def tabstrip(self, name, line, col, width, height, area, tabs, tabs_at="top", resize=False):
        """Tabs on top (FLG1 08). Keep tabs_at="top": with "bottom" SAP GUI for Windows draws no tab titles (seen live). Every title (FILL P, LTYP I,
        LINE 1, COLN = position) names the one subscreen area in WNAM: server-side paging, the program picks the
        subscreen. tabs = [(name, text)]; the function code is the tab name. Program side: CONTROLS name TYPE
        TABSTRIP; set name-activetab."""
        strip = self._strip(name, line, col, width, height, tabs_at, resize)
        for index, (tab, text) in enumerate(tabs, start=1):
            self.add(name=tab, leng=len(text), fmb1="30", line=1, coln=index, ltyp="I", lanf=strip, lblk=1, lrep=1,
                     didx=len(text), fill="P", auth=self.new_link(), wnam=area, stxt=text, res1={169: tab})
        self._strip_area(strip, area, line, col, width, height, resize)

    def tabstrip_local(self, name, line, col, width, height, tabs, tabs_at="top", resize=False):
        """Tabstrip paged by the GUI (DEMO_DYNPRO_TABSTRIP_LOCAL): every tab has function type P (RES1 168) and its
        own subscreen area in WNAM; the areas lie on top of each other. tabs = [(name, text, area)]. Flow logic:
        CALL SUBSCREEN for every area in PBO and PAI; a tab click does not raise PAI."""
        strip = self._strip(name, line, col, width, height, tabs_at, resize)
        for index, (tab, text, area) in enumerate(tabs, start=1):
            self.add(name=tab, leng=len(text), fmb1="30", line=1, coln=index, ltyp="I", lanf=strip, lblk=1, lrep=1,
                     didx=len(text), fill="P", auth=self.new_link(), wnam=area, stxt=text, res1={168: "P", 169: tab})
        for _, _, area in tabs:
            self._strip_area(strip, area, line, col, width, height, resize)

    def table_control(self, name, line, col, width, height, title, columns, selection="", line_selection=None,
                      column_selection=None, configurable=False, fixed_columns=0, selection_table=False, resize=False,
                      ctmenu=""):
        """Header row (LTYP E, or A for a selection table) + rows inside (LTYP T, LINE 1, COLN = column, 0 = title /
        selection column). FLG1: E0 = separators + column headers, then line selection 08 multiple / 04 single,
        10 configurable, column selection 02 multiple / 01 single (MSEUSBIT FLG1ZSM-FLG1SSS). FLG2 C4 = scroll bars +
        title (+08 selection column). fixed_columns: FMB2 20 on columns 1..n (I_TC_ATTRIBUTES_IN).
        columns = [dict(heading, kind "field" | "checkbox" | "button", ...)]; a "field" column takes every option of
        field(): f4_button, input_help, dropdown, with_icon, sign, digits, decimals, ctmenu, groups ...; selection = the mark field, with
        line selection multiple unless line_selection says otherwise. ctmenu: RES1 229 on the header row, the menu of every column
        without its own (seen)."""
        line_selection = line_selection or ("multiple" if selection else "none")
        tc = self.new_link()
        inside = dict(line=1, ltyp="T", lanf=tc, lblk=1, lrep=1)
        flg1 = bits("E0", {"multiple": "08", "single": "04", "none": "00"}[line_selection],
                    "10" if configurable else "00", {None: "00", "single": "01", "multiple": "02"}[column_selection])
        self.add(name=name, fmt="", leng=width, flg1=flg1, flg2=bits("CC" if selection else "C4", "30" if resize else "00"), line=line,
                 coln=col + 1, ltyp="A" if selection_table else "E", lanf=tc, lblk=1, lrep=1, didx=height, fill="T",
                 template=False, res1={229: ctmenu} if ctmenu else {})
        self.add(name=f"{name}_TITLE", leng=len(title), fmb1="30", fmb2="40", coln=0, didx=width - 1, stxt=title,
                 **inside)

        def fixed(index, fmb2):
            return bits(fmb2, "20") if index <= fixed_columns else fmb2

        widths = []
        for index, column in enumerate(columns, start=1):
            visible = {"checkbox": 1, "button": len(column.get("text", ""))}.get(column["kind"], column.get("leng"))
            widths.append(max(visible, len(column["heading"])))
            self.add(name=f"{name}_HEAD{index}", leng=len(column["heading"]), fmb1="30", fmb2=fixed(index, "80"),
                     coln=index, didx=widths[-1], stxt=column["heading"], **inside)
        if selection:
            self.add(name=selection, ityp="C", leng=1, flg1="80", flg3="80", fmb2="20", coln=0, didx=1, fill="C",
                     auth=self.new_link(), **inside)
        for index, column in enumerate(columns, start=1):
            if column["kind"] == "checkbox":
                self.add(name=column["name"], ityp="C", leng=1, flg1="80", flg3="80", fmb2=fixed(index, "00"),
                         coln=index, didx=widths[index - 1], fill="C", auth=self.new_link(), **inside)
            elif column["kind"] == "button":
                self.add(name=column["name"], leng=len(column["text"]), fmb1="30", fmb2=fixed(index, "00"),
                         coln=index, didx=widths[index - 1], fill="P", auth=self.new_link(), stxt=column["text"],
                         res1={169: column["fcode"]}, **inside)
            else:
                options = {key: value for key, value in column.items() if key not in ("heading", "kind")}
                self.field(col=index - 1, didx=widths[index - 1], **options, **inside)
                self.rows[-1][8] = fixed(index, self.rows[-1][8])

    def step_loop(self, line, fields, block_lines, repeats, variable=False):
        """Step loop: the fields of the first block (LTYP L, LBLK = lines per block, LREP = blocks). Fixed unless
        variable (then header VALP = its LANF). Flow logic: LOOP. ... ENDLOOP. in PBO and PAI; sy-stepl = block.
        fields = [dict(name, col, ityp, fmt, leng, offset = line inside the block)]."""
        loop = self.new_link()
        if variable:
            self.valp = loop
        for attributes in fields:
            attributes = dict(attributes)
            self.field(line=line + attributes.pop("offset", 0), col=attributes.pop("col"), ltyp="L", lanf=loop,
                       lblk=block_lines, lrep=repeats, **attributes)

    def splitter(self, name, line, col, width, height, panes, sash=50, vertical=False, fcode=""):
        """Splitter control (FILL X; FLG1 08 = horizontal: panes side by side, 04 = vertical: panes on top of each
        other (MSEUSBIT FLG1HCL / FLG1VCL); LBLK = sash position in %), one subscreen area per pane (FILL B, LTYP X,
        LBLK = pane). Program side: CL_DYNPRO_SPLITTER, set_sash in PBO, get_guisash in PAI. fcode: RES1 169, a sash drag then
        runs PAI with this code; without it a drag runs no PAI (seen)."""
        split = self.new_link()
        self.add(name=name, fmt="", leng=width, flg1="04" if vertical else "08", line=line, coln=col + 1, lanf=split,
                 lblk=sash, lrep=1, didx=height, fill="X", auth=split, template=False, res1={169: fcode.upper()} if fcode else {})
        for pane, area in enumerate(panes, start=1):
            self.add(name=area, fmt="", leng=width, flg2="C0", line=line, coln=col + 1, ltyp="X", lanf=split,
                     lblk=pane, lrep=1, didx=height, fill="B", aglt=1, adez=1, auth=self.new_link(), template=False)

    def used(self):
        """BZMX / BZBR (references/file-format.md section 4): last line and column used by the top-level elements."""
        last_line = last_col = 0
        for r in self.rows:
            ltyp, fill = r[11], r[17]
            if ltyp in ("O", "T", "I", "X"):
                continue
            leng, line, coln, lblk, lrep, didx = (int(r[i]) for i in (3, 9, 10, 13, 14, 16))
            if fill in ("R", "T", "U", "B", "I", "X"):
                height, width = didx, leng
            elif ltyp == "L":
                height, width = lblk * lrep, didx or leng
            else:
                height, width = 1, didx or leng
            last_line, last_col = max(last_line, line + height - 1), max(last_col, coln - 1 + width - 1)
        return last_line, last_col

    def header(self):
        lines_used, cols_used = self.used()
        assert lines_used <= self.size[0] and cols_used <= self.size[1], (self.number, lines_used, cols_used)
        text = "".join([self.program.ljust(40), self.number, self.kind, self.next_screen, self.group.ljust(4),
                        num(lines_used), num(cols_used), num(self.mili), num(37),  # BZMX BZBR MILI, MICO 7.00
                        num(0), num(0), num(self.size[0]), num(self.size[1]), num(self.valp),  # MALI MACO NOLI NOCO
                        self.cuan, "X" if self.hold_data else " ", "E", self.cursor.ljust(30), *STAMP])
        assert len(text) == 127
        return text

    def flow_with_cursor(self):
        starts = [i for i, line in enumerate(self.flow) if line.strip().upper().startswith("PROCESS ")]
        pbo = next((i for i in starts if "BEFORE OUTPUT" in self.flow[i].upper()), None)
        pai = next((i for i in starts if "AFTER INPUT" in self.flow[i].upper()), None)
        if not self.keep_cursor or None in (pbo, pai) or any("MODULE CURSOR_INPUT" in line.upper() for line in self.flow):
            return self.flow
        flow = list(self.flow)
        flow[pai + 1:pai + 1] = ["  MODULE cursor_input."] if self.kind == "I" else ["  MODULE cursor_window.", "  MODULE cursor_input."]
        flow.insert(next((i for i in starts if i > pbo), len(flow)), "  MODULE cursor_output.")
        return flow

    def write(self, folder):
        def text_line(text):
            return text + "\t" * 32

        flow = self.flow_with_cursor()
        if self.keep_cursor:
            for r in self.rows:
                marks_row = r[COLUMNS["LTYP"]] == "T" and r[COLUMNS["FILL"]] == "C" and int(r[COLUMNS["COLN"]]) == 0
                if r[COLUMNS["FILL"]] == "P" or marks_row:  # neither can hold the cursor
                    assert r[COLUMNS["GRP4"]] in ("", "BTN"), f"{r[0]}: screen group 4 of a pushbutton or row mark is used for the cursor"
                    r[COLUMNS["GRP4"]] = "BTN"
        assert all(len(line) <= 72 and "\t" not in line for line in flow)  # flow lines are CHAR 72
        stars = "*" * 64
        lines = [text_line(t) for t in [
            stars, "*   THIS FILE IS GENERATED BY THE SCREEN PAINTER.".ljust(63) + "*",
            "*   NEVER CHANGE IT MANUALLY, PLEASE !".ljust(63) + "*", stars,
            "%_DYNPRO", self.program, self.number, "758", "40".rjust(15),
            "%_HEADER", self.header(), "%_DESCRIPTION", self.description, "%_FIELDS"]]
        lines += ["\t".join(r) for r in self.rows]
        lines += [text_line(t) for t in ["%_FLOWLOGIC", *flow, "%_PARAMS"]]
        lines += [param_row(content) for _, content in self.params] or [text_line("")]
        assert all(line.count("\t") == 32 for line in lines)
        path = Path(folder) / f"{file_name(self.program)}_{self.number}.txt"
        path.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))
        return path
