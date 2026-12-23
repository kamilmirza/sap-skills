"""Draw Screen Painter files as pictures, so a layout can be checked before it goes to SAP.

Usage: python preview.py <folder or file> ...   writes <name>.svg beside each file, and <name>.png when Chrome or Edge is found.
"""
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from screen_file import read_text  # noqa: E402

FIELDS = ['FNAM', 'ITYP', 'TYPE', 'LENG', 'FLG1', 'FLG2', 'FLG3', 'FMB1', 'FMB2', 'LINE', 'COLN', 'LTYP', 'LANF', 'LBLK',
          'LREP', 'FMKY', 'DIDX', 'FILL', 'COLR', 'PAID', 'UCNV', 'AGLT', 'ADEZ', 'AUTH', 'WNAM', 'DMAC', 'GRP1', 'GRP2',
          'GRP3', 'GRP4', 'STXT', 'RES1', 'RES2']
SCREEN_TYPES = {' ': 'normal', '': 'normal', 'I': 'subscreen', 'M': 'modal dialog box', 'S': 'selection screen',
                'W': 'modal selection screen', 'J': 'selection screen include', 'A': 'class screen', 'B': 'class subscreen'}
CW, CH, PAD = 8, 20, 12  # pixels per screen column and line; margin
ICON = re.compile(r'@[^@\s\\]{2,}(?:\\Q[^@]*)?@')  # icon code, optionally with a quick info text: @0S\QQuick info@


def num(value):
    value = (value or '').strip()
    return int(value) if value.lstrip('-').isdigit() else 0


def flag(row, name, bit):
    value = (row.get(name) or '').strip()
    return bool(re.fullmatch(r'[0-9A-Fa-f]{2}', value)) and int(value, 16) & bit != 0


def parse_header(text):
    """Fixed positions of SCR_CHHEAD (references/file-format.md section 4), 1-based."""
    text = text.ljust(127)
    return {'program': text[0:40].strip(), 'dynpro': text[40:44], 'type': SCREEN_TYPES.get(text[44], text[44]), 'next': text[45:49],
            'used_lines': num(text[53:56]), 'used_cols': num(text[56:59]), 'template': bool(num(text[59:62]) & 0x20), 'lines': num(text[71:74]),
            'cols': num(text[74:77])}


def read_se51(path):
    lines = read_text(path).splitlines()
    first = [line.split('\t')[0] for line in lines]
    header = parse_header(first[first.index('%_HEADER') + 1])
    start, end = first.index('%_FIELDS') + 1, first.index('%_FLOWLOGIC')
    rows = [dict(zip(FIELDS, line.split('\t'))) for line in lines[start:end]]
    for row in rows:
        for name in FIELDS[:-2]:  # RES1 and RES2 hold fixed positions: keep their leading blanks
            row[name] = row[name].strip()
        row['STXT'] = row['STXT'].replace('_', ' ')
    params = first.index('%_PARAMS') if '%_PARAMS' in first else len(first)
    return header, rows, [line.rstrip() for line in first[end + 1:params]]


def kind(row):
    fill, ltyp = row['FILL'].strip(), row['LTYP'].strip()
    if ltyp == 'O':
        return 'okcode'
    if fill in ('', '0'):
        return 'io' if flag(row, 'FLG1', 0x80) else 'text'
    template = flag(row, 'FLG1', 0x80)
    return {'C': 'checkbox' if template else 'text', 'A': 'radio' if template else 'text', 'P': 'pushbutton',
            'R': 'frame', 'B': 'subscreen', 'T': 'table', 'U': 'custom', 'I': 'tabstrip', 'X': 'splitter',
            'S': 'custom'}.get(fill, 'text')


def visible(row):
    return num(row['DIDX']) or num(row['LENG'])


def label(row):
    return ICON.sub('◆', row['STXT']).strip()


class Canvas:
    def __init__(self):
        self.parts, self.right, self.bottom = [], 0, 0

    def grow(self, x, y, w, h):
        self.right, self.bottom = max(self.right, x + w), max(self.bottom, y + h)

    def rect(self, col, line, width, height, cls, rx=0):
        x, y, w, h = PAD + col * CW, PAD + line * CH, max(width, 1) * CW, max(height, 1) * CH
        self.grow(x, y, w, h)
        self.parts.append(f'<rect class="{cls}" x="{x}" y="{y + 2}" width="{w}" height="{h - 4}" rx="{rx}"/>')

    def text(self, col, line, value, cls='t', width=None):
        if not value:
            return
        x, y = round(PAD + col * CW), PAD + line * CH + 14
        shown = value if width is None else value[:max(width, 1)]
        self.grow(x, y - 14, len(shown) * CW, CH)
        self.parts.append(f'<text class="{cls}" x="{x}" y="{y}">{html.escape(shown)}</text>')

    def line(self, x1, y1, x2, y2, cls):
        self.parts.append(f'<line class="{cls}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"/>')

    def svg(self, title):
        width, height = self.right + PAD, self.bottom + PAD
        style = ('.t{font:13px Consolas,monospace;fill:#1f2937}.tl{font:600 12px Consolas,monospace;fill:#475569}'
                 '.tb{font:12px Consolas,monospace;fill:#1e293b}.io{fill:#eff6ff;stroke:#60a5fa}'
                 '.fr{fill:none;stroke:#94a3b8}.pb{fill:#f1f5f9;stroke:#64748b}.cb{fill:#fff;stroke:#64748b}'
                 '.sub{fill:#f5f3ff;stroke:#8b5cf6;stroke-dasharray:5 3}.cu{fill:#fff7ed;stroke:#f97316}'
                 '.tc{fill:#f0fdf4;stroke:#10b981}.th{fill:#d1fae5;stroke:#10b981}.ts{fill:#f0f9ff;stroke:#0ea5e9}'
                 '.tab{fill:#e0f2fe;stroke:#0ea5e9}.sp{stroke:#e11d48;stroke-width:2}.gr{stroke:#e2e8f0}')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
                f'height="{height}" role="img"><title>{html.escape(title)}</title><style>{style}</style>'
                f'<rect width="100%" height="100%" fill="#ffffff"/>{"".join(self.parts)}</svg>')


def draw_table(canvas, table, rows):
    col, line, width, height = num(table['COLN']) - 2, num(table['LINE']) - 1, num(table['LENG']), num(table['DIDX'])
    canvas.rect(col, line, width, height, 'tc')
    members = [r for r in rows if r['LTYP'].strip() == 'T' and r['LANF'].strip() == table['LANF'].strip()]
    title = next((r for r in members if num(r['COLN']) == 0 and kind(r) == 'text'), None)
    top = line
    if title is not None and flag(table, 'FLG2', 0x04):
        canvas.text(col + 1, top, label(title), 'tl', width - 2)
        top += 1
    x = col + (2 if flag(table, 'FLG2', 0x08) else 0)
    for index in sorted({num(r['COLN']) for r in members if num(r['COLN']) > 0}):
        cells = [r for r in members if num(r['COLN']) == index]
        heading = next((r for r in cells if kind(r) == 'text'), None)
        cell = next((r for r in cells if kind(r) != 'text'), None)
        size = max(visible(heading) if heading else 0, visible(cell) if cell else 0) + 1
        if x + size > col + width:
            break
        canvas.rect(x, top, size, 1, 'th')
        canvas.text(x + 0.5, top, label(heading) if heading else (cell['FNAM'] if cell else ''), 'tb', size - 1)
        x += size
    for r in range(top + 2, line + height):
        canvas.line(PAD + col * CW, PAD + r * CH, PAD + (col + width) * CW, PAD + r * CH, 'gr')


def draw_tabstrip(canvas, strip, rows):
    col, line, width, height = num(strip['COLN']) - 2, num(strip['LINE']) - 1, num(strip['LENG']), num(strip['DIDX'])
    canvas.rect(col, line, width, height, 'ts')
    members = [r for r in rows if r['LTYP'].strip() == 'I' and r['LANF'].strip() == strip['LANF'].strip()]
    x = col + 1
    tab_line = line + height - 1 if flag(strip, 'FLG1', 0x04) else line  # FLG1 04: tabs at the bottom, 08: on top
    for tab in sorted((r for r in members if kind(r) == 'pushbutton'), key=lambda r: num(r['COLN'])):
        size = visible(tab) + 2
        canvas.rect(x, tab_line, size, 1, 'tab', 3)
        canvas.text(x + 1, tab_line, label(tab) or tab['FNAM'], 'tb', size - 1)
        x += size
    area = next((r for r in members if kind(r) == 'subscreen'), None)
    if area is not None:
        names = ', '.join(r['FNAM'] for r in members if kind(r) == 'subscreen')
        canvas.rect(num(area['COLN']) - 2, num(area['LINE']) - 1, num(area['LENG']), num(area['DIDX']), 'sub')
        canvas.text(num(area['COLN']) - 1, num(area['LINE']) - 1, f'Subscreen area {names}', 'tl')


def draw_splitter(canvas, splitter, rows):
    col, line, width, height = num(splitter['COLN']) - 2, num(splitter['LINE']) - 1, num(splitter['LENG']), num(splitter['DIDX'])
    canvas.rect(col, line, width, height, 'sub')
    share = num(splitter['LBLK']) if 0 < num(splitter['LBLK']) < 100 else 50
    panes = sorted((r for r in rows if r['LTYP'].strip() == 'X' and r['LANF'].strip() == splitter['LANF'].strip()),
                   key=lambda r: num(r['LBLK']))
    x0, y0 = PAD + col * CW, PAD + line * CH
    if flag(splitter, 'FLG1', 0x04):  # vertical: panes stacked
        cut = line + round(height * share / 100)
        canvas.line(x0, PAD + cut * CH, x0 + width * CW, PAD + cut * CH, 'sp')
        spots = [(col + 1, line), (col + 1, cut)]
    else:  # horizontal: panes side by side
        cut = col + round(width * share / 100)
        canvas.line(PAD + cut * CW, y0, PAD + cut * CW, y0 + height * CH, 'sp')
        spots = [(col + 1, line), (cut + 1, line)]
    for pane, (x, y) in zip(panes, spots):
        canvas.text(x, y, f'Pane {pane["FNAM"]}', 'tl')
    canvas.text(col + 1, line + height - 1, f'Splitter {splitter["FNAM"]}', 'tl')


def draw_element(canvas, row, line_offset=0):
    what = kind(row)
    col, line = num(row['COLN']) - 2, num(row['LINE']) - 1 + line_offset
    if what == 'text':
        canvas.text(col, line, label(row), 't', visible(row))
    elif what == 'io':
        canvas.rect(col, line, visible(row), 1, 'io', 2)
    elif what == 'checkbox':
        canvas.rect(col, line, 2, 1, 'cb', 2)
    elif what == 'radio':
        canvas.rect(col, line, 2, 1, 'cb', 8)
    elif what == 'pushbutton':
        canvas.rect(col, line, visible(row), 1, 'pb', 4)
        shown = label(row) or row['FNAM']
        # A label as long as the button loses its last character to the padding column, so start half a column in.
        canvas.text(col + (1 if len(shown) < visible(row) else 0.5), line, shown, 'tb', visible(row))
    elif what == 'frame':
        canvas.rect(col, line, num(row['LENG']), num(row['DIDX']), 'fr', 3)
        canvas.text(col + 1, line, label(row), 'tl', num(row['LENG']) - 2)
    elif what in ('subscreen', 'custom'):
        cls, name = ('sub', 'Subscreen area') if what == 'subscreen' else ('cu', 'Custom control')
        canvas.rect(col, line, num(row['LENG']), num(row['DIDX']), cls, 2)
        canvas.text(col + 1, line, f'{name} {row["FNAM"]}', 'tl', num(row['LENG']) - 2)


def render(header, rows):
    canvas = Canvas()
    for row in rows:
        what, ltyp = kind(row), row['LTYP'].strip()
        if what == 'okcode' or ltyp in ('T', 'I', 'X'):
            continue  # drawn by their table control, tabstrip or splitter
        if what == 'table':
            draw_table(canvas, row, rows)
        elif what == 'tabstrip':
            draw_tabstrip(canvas, row, rows)
        elif what == 'splitter':
            draw_splitter(canvas, row, rows)
        elif ltyp in ('L', 'F'):  # step loop: LREP blocks of LBLK lines
            for block in range(max(num(row['LREP']), 1)):
                draw_element(canvas, row, block * max(num(row['LBLK']), 1))
        else:
            draw_element(canvas, row)
    canvas.right = max(canvas.right, PAD + header['used_cols'] * CW)
    canvas.bottom = max(canvas.bottom, PAD + header['used_lines'] * CH)
    return canvas.svg(f'{header["program"]} {header["dynpro"]}')


def browser():
    places = [shutil.which(n) for n in ('chrome', 'google-chrome', 'chromium', 'msedge')] + [
        r'C:\Program Files\Google\Chrome\Application\chrome.exe',
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome']
    return next((p for p in places if p and Path(p).exists()), None)


def main(arguments):
    if not arguments or {'-h', '--help'} & set(arguments):
        print(__doc__)
        return
    files = [f for a in map(Path, arguments) for f in (sorted(a.glob('*.txt')) if a.is_dir() else [a])]
    chrome = browser()
    failed = 0
    for path in files:
        if '%_HEADER' not in read_text(path):
            print(f'{path.name}: not a screen file, skipped')
            continue
        header, rows, _ = read_se51(path)
        svg = path.with_suffix('.svg')
        svg.write_text(render(header, rows), encoding='utf-8')
        done = [svg.name]
        if chrome:
            width, height = re.search(r'width="(\d+)" height="(\d+)" role', svg.read_text(encoding='utf-8')).groups()
            png = path.with_suffix('.png').resolve()
            png.unlink(missing_ok=True)  # an old picture must not pass for a new one
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
                try:
                    code = subprocess.run([chrome, '--headless=new', '--disable-gpu', f'--user-data-dir={profile}',
                                           f'--window-size={width},{height}', f'--screenshot={png}', svg.resolve().as_uri()],
                                          capture_output=True, timeout=60).returncode
                except (OSError, subprocess.TimeoutExpired) as error:
                    code = error
            if code == 0 and png.exists():
                done.append(png.name)
            else:
                failed = 1
                print(f'{png.name}: the browser made no picture ({code})', file=sys.stderr)
        print(*done)
    return failed


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
