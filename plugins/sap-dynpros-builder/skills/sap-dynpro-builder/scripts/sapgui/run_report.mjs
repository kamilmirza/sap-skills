// Runs a report in SA38 and prints its list. Usage: node run_report.mjs <REPORT>
import { sap, gui, start, status } from './lib.mjs';
await start(process.argv[2]);
// Only the visible rows are readable: page down to the end. Key = scroll position + screen row, the first page to fill it wins
const [max, size] = gui('props', { Id: 'wnd[0]/usr', Names: 'VerticalScrollbar.Maximum,VerticalScrollbar.PageSize' }).match(/\d+/g).map(Number);
const lines = [];
for (let top = 0; ; top = Math.min(top + (size || 1), max)) {
  if (max) gui('setprop', { Id: 'wnd[0]/usr', Name: 'VerticalScrollbar.Position', Value: top });
  const page = gui('tree', { Id: 'wnd[0]/usr', Rows: 1 }).split('\n').slice(1).map((l) => l.trim().split(' | ')).reduce((rows, [id, , text]) => { const y = id.match(/\[\d+,(\d+)\]$/)?.[1]; if (y) (rows[y] ??= []).push(text); return rows; }, []);
  Array.from(page, (r) => r?.join(' ') ?? '').forEach((l, y) => { lines[top + y] ??= l; });  // blank rows keep their place
  if (top >= max) break;
}
const list = lines.filter(Boolean).join('\n');
// A short dump: only the lines that explain it
const dump = /Runtime Errors/.test(list) ? list.split('\n').filter((l) => /Runtime Errors|Short Text/.test(l)).join('\n') + '\n' + list.split('Error analysis')[1]?.slice(0, 1200) + (list.match(/Source Code Extract[\s\S]{0,1500}/)?.[0] ?? '') : list;
console.log(dump, '|', await status());
// a non-zero exit fails deploy.sh: a dump, an ERROR line, or no list at all (the report did not run)
if (/Runtime Errors/.test(list) || /^ERROR/m.test(list) || !/^(OK|EXISTS)/m.test(list)) process.exitCode = 1;
await sap.okcode('/n'); await sap.close();
