import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { get, Agent } from 'node:http';
import { createServer } from 'node:net';
import { fileURLToPath } from 'node:url';
import test from 'node:test';

const root = fileURLToPath(new URL('../', import.meta.url));

async function unusedPort() {
  const server = createServer();
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const port = server.address().port;
  await new Promise(resolve => server.close(resolve));
  return port;
}

test('callback proxy failures hide authorization parameters and return a login error', { timeout: 20000 }, async () => {
  const port = await unusedPort();
  const unavailable = await unusedPort();
  const process = spawn('node', ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--bypass-lock'], {
    cwd: root,
    env: { ...globalThis.process.env, VIP_DEV_WEB_PORT: String(port), VIP_API_PROXY_TARGET: `http://127.0.0.1:${unavailable}` },
  });
  let logs = '';
  process.stdout.on('data', data => { logs += data; });
  process.stderr.on('data', data => { logs += data; });
  try {
    await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error('Vite startup timed out: ' + logs.slice(-1000))), 10000);
      const ready = data => {
        if (data.toString().includes('Local:')) { clearTimeout(timeout); resolve(); }
      };
      process.stdout.on('data', ready);
      process.once('exit', code => { clearTimeout(timeout); reject(new Error(`Vite exited: ${code}: ${logs.slice(-1000)}`)); });
    });
    const response = await new Promise((resolve, reject) => {
      const request = get(`http://127.0.0.1:${port}/api/v1/auth/feishu/callback?code=redaction-test-code&state=redaction-test-state`, { agent: new Agent({ keepAlive: false }), timeout: 3000 }, res => {
        clearTimeout(deadline);
        res.resume();
        resolve({ status: res.statusCode, location: res.headers.location });
      });
      const deadline = setTimeout(() => request.destroy(new Error('Local proxy probe timed out')), 3000);
      request.on('error', error => { clearTimeout(deadline); reject(error); });
    });
    assert.equal(response.status, 303);
    assert.equal(response.location, '/login?error=upstream_unavailable');
  } finally {
    if (process.exitCode === null && process.signalCode === null) {
      const exited = once(process, 'exit');
      process.kill('SIGTERM');
      let force;
      await Promise.race([exited, new Promise(resolve => {
        force = setTimeout(() => { process.kill('SIGKILL'); resolve(); }, 1500);
      })]);
      clearTimeout(force);
    }
  }
  assert.ok(logs.includes('/api/v1/auth/feishu/callback'));
  assert.ok(!logs.includes('redaction-test-code'));
  assert.ok(!logs.includes('redaction-test-state'));
});
