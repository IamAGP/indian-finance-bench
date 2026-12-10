/** Applies migrations only to local emulated storage; remote flags are not accepted. */
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
if (process.argv.length > 2) throw new Error('This command accepts no arguments; it only migrates local storage.');
const root = fileURLToPath(new URL('../', import.meta.url));
const cli = fileURLToPath(new URL('../node_modules/wrangler/bin/wrangler.js', import.meta.url));
const result = spawnSync(process.execPath, [cli, 'd1', 'migrations', 'apply', 'DB', '--local', '--config', 'wrangler.local.json', '--persist-to', '.wrangler/state'], {cwd:root,stdio:'inherit'});
if(result.error) throw result.error;
process.exit(result.status ?? 1);
