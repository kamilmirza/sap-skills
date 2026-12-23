// Creates one program ($TMP, or --package with --request) from a local file and activates it, through the ARC-1 container's stdio server
// (same command as the registered MCP entry), so large generated sources need no pasting.
// Usage: node arc1_put.mjs <container> <NAME> <file.abap> "<description>" [--include] [--replace] [--package ZPKG --request <request>]   an existing program is changed only with --replace
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
const usage = () => { console.error('Usage: node arc1_put.mjs <container> <NAME> <file.abap> "<description>" [--include] [--replace] [--package ZPKG --request <request>]'); process.exit(2); };
const [container, name, file, description] = process.argv.slice(2);
if ([container, name, file, description].some((a) => !a || a.startsWith('--'))) usage();
const option = (flag) => { const i = process.argv.indexOf(flag); if (i < 0) return ''; const v = process.argv[i + 1]; if (!v || v.startsWith('--')) usage(); return v; };
const packageName = option('--package').toUpperCase(), request = option('--request').toUpperCase();
const server = spawn('docker', ['exec', '-i', '-e', 'SAP_TRANSPORT=stdio', '-e', 'ARC1_HTTP_ADDR=', container, 'node', 'dist/index.js'], { stdio: ['pipe', 'pipe', 'pipe'] });
// The server logs much on stderr: keep the end of it, shown only when the server or a call fails
let errors = '';
server.stderr.on('data', (d) => { errors = (errors + d).slice(-1500); });
const fail = (why) => { console.error(`${why}\n${errors}`); server.kill(); process.exit(1); };
server.on('error', (e) => fail(`cannot start docker: ${e.message}`));
server.on('close', (code) => fail(`ARC-1 server in ${container} ended with exit code ${code}`));
server.stdin.on('error', () => {});  // a dead server is reported by 'close'
let buffer = '', id = 0; const waiting = new Map();
server.stdout.on('data', (d) => { buffer += d; let i; while ((i = buffer.indexOf('\n')) >= 0) { const line = buffer.slice(0, i); buffer = buffer.slice(i + 1); try { const m = JSON.parse(line); waiting.get(m.id)?.(m); } catch {} } });
const rpc = (method, params) => new Promise((resolve) => { const timer = setTimeout(() => fail(`no answer to ${method} after 120 s, check in SAP what was done`), 120000); waiting.set(++id, (m) => { clearTimeout(timer); resolve(m); }); server.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n'); });
const call = async (tool, args) => { const r = await rpc('tools/call', { name: tool, arguments: args }); const text = r.result?.content?.[0]?.text ?? JSON.stringify(r.error); return { ok: !r.error && !r.result?.isError, text }; };
const init = await rpc('initialize', { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'arc1-put', version: '1' } });
if (!init.result) fail(`initialize failed: ${JSON.stringify(init.error)}`);
server.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');
const source = readFileSync(file, 'utf8');
const transport = request ? { transport: request } : {};
const type = process.argv.includes('--include') ? 'INCL' : 'PROG';
const common = { type, name, source, lintBeforeWrite: false };
let r = await call('SAPWrite', { action: 'create', package: packageName || '$TMP', description, ...transport, ...common });
if (!r.ok && /already exists|AlreadyExists/i.test(r.text)) {
  if (!process.argv.includes('--replace')) { console.log(`EXISTS program ${name}: not changed. Ask the user, then add --replace`); server.kill(); process.exit(2); }
  r = await call('SAPWrite', { action: 'update', ...transport, ...common });
}
console.log(r.ok ? 'written' : 'WRITE FAILED', r.text.slice(0, 700));
if (r.ok) { r = await call('SAPActivate', { type, name }); console.log(r.ok ? 'activated' : 'ACTIVATE FAILED', r.text.slice(0, 1500)); }
server.kill(); process.exit(r.ok ? 0 : 1);
