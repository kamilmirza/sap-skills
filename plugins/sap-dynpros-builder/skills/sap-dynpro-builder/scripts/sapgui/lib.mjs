// Shared by test scripts: the SDK session plus gui.ps1, printing only what a step needs.
import { execFileSync, execSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { dirname, join, resolve } from 'node:path';
import { mkdirSync } from 'node:fs';
const { connect } = await import(pathToFileURL(join(execSync('npm root -g', { encoding: 'utf8' }).trim(), 'sap-ui-automation/dist/index.js')).href);
const here = dirname(fileURLToPath(import.meta.url));
export const SESSION = process.env.SAP_SESSION;  // never a default: the first session may be the user's own work
if (!SESSION) throw new Error('Set SAP_SESSION to a free session, e.g. sapgui:/app/con[0]/ses[1]');
export const sap = await connect({ surface: 'sapgui', session: SESSION });
export const gui = (command, args = {}) => execFileSync('powershell.exe', ['-NoProfile', '-File', join(here, 'gui.ps1'), command,
  '-Connection', SESSION.match(/con\[(\d+)\]/)[1], '-Session', SESSION.match(/ses\[(\d+)\]/)[1], ...Object.entries(args).flatMap(([k, v]) => [`-${k}`, String(v)])],
  { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], timeout: 120000 }).trim();
export const prop = (id, name = 'Text') => gui('props', { Id: id, Names: name }).slice(name.length + 1);
// Absolute: gui.ps1 runs in System32
export const shot = (name) => {
  const folder = resolve(process.env.SHOTS || join(here, 'shots'));
  mkdirSync(folder, { recursive: true });
  return gui('shot', { File: join(folder, `${name}.png`) });
};
export const status = async () => { const s = await sap.status().state(); return `${s.type ?? ''} ${s.text}`.trim(); };
export async function step(name, run) {
  try { console.log(`${name}: ${await run()}`); } catch (e) { process.exitCode = 1; console.log(`${name}: ERROR ${String(e.stderr || e.message).replace(/\s+/g, ' ').slice(0, 300)}`); }
}
// Chooses a menu entry by its texts, e.g. menu('System', 'User Profile', 'Hold Data').
export function menu(...texts) {
  let id = 'wnd[0]/mbar';
  for (const text of texts) {
    const line = gui('tree', { Id: id, Rows: 1 }).split('\n').slice(1).map((l) => l.trim().split(' | ')).find((p) => (p[2] || '').trim() === text);
    if (!line) throw new Error(`no menu entry ${text} below ${id}`);
    id = line[0].replace(/^.*?(wnd)/, '$1');
  }
  return gui('select', { Id: id });
}
export async function start(program) {
  await sap.okcode('/nSA38'); await sap.set('ctxtRS38M-PROGRAMM', program); await sap.key(8);
}
