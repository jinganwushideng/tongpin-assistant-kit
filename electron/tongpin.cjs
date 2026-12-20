'use strict';
// For the Electron main process or Node. Keep pairing, local URLs and cookies out of renderer IPC.
const path = require('node:path');
const fs = require('node:fs/promises');
const { createHash, X509Certificate } = require('node:crypto');
const http = require('node:http');
const https = require('node:https');
const { spawn } = require('node:child_process');
const { setTimeout: sleep } = require('node:timers/promises');

async function checkModule(kitRoot, edition) {
    if (edition !== 'full') throw new Error('Expected full');
    const bundle = path.resolve(kitRoot, 'modules', edition);
    const info = JSON.parse(await fs.readFile(path.join(kitRoot, 'checks', edition + '.json'), 'utf8'));
    if (info.edition !== edition) throw new Error('Edition mismatch');
    for (const asset of info.assets) {
        const filename = path.resolve(bundle, asset.path);
        if (!filename.startsWith(bundle + path.sep)) throw new Error('Unsafe filename');
        const bytes = await fs.readFile(filename);
        if (bytes.length !== asset.size || createHash('sha256').update(bytes).digest('hex') !== asset.sha256)
            throw new Error('Invalid module file: ' + asset.path);
    }
    return { bundle, buildId: info.buildId, version: info.version };
}

function request(port, route, { ca, cookie, body, method = 'GET' } = {}) {
    const host = '127.0.0.1';
    const headers = { Origin: (ca ? 'https://' : 'http://') + host + ':' + port, 'X-DLT-Request': '1' };
    if (cookie) headers.Cookie = cookie;
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    return new Promise((resolve, reject) => {
        const req = (ca ? https : http).request({
            host, port, method, path: route, headers, ca, agent: false, rejectUnauthorized: true
        }, res => {
            const chunks = [];
            let bytes = 0;
            res.on('data', chunk => {
                bytes += chunk.length;
                if (bytes > 2 * 1024 * 1024) res.destroy(new Error('Response too large'));
                else chunks.push(chunk);
            });
            res.on('error', reject);
            res.on('end', () => resolve({ status: res.statusCode, headers: res.headers,
                text: Buffer.concat(chunks).toString('utf8') }));
        });
        req.on('error', reject);
        req.setTimeout(4500, () => req.destroy(new Error('Local request timeout')));
        req.end(body === undefined ? undefined : JSON.stringify(body));
    });
}

async function readHealth(port) {
    const result = await request(port, '/health');
    if (result.status !== 200) throw new Error('Health HTTP ' + result.status);
    const health = JSON.parse(result.text);
    if (health.app !== 'DeadlockTranslate') throw new Error('Another app owns the port');
    return health;
}

async function requireFreePort(port) {
    try { await readHealth(port); }
    catch (e) { if (e.code === 'ECONNREFUSED') return; throw e; }
    throw new Error('A backend is already running. Check installation and ownership first.');
}

// Call from trusted main-process code. Never replace the Steam wrapper with this function.
// The demo starts a helper only; the host owns VPK installation and settings integration.
async function launch({ kitRoot, edition, dataDir, port = 17865, httpsPort = 17866, test = false, gameExe }) {
    if (!path.isAbsolute(kitRoot) || !path.isAbsolute(dataDir)) throw new Error('Use absolute paths');
    if (port === httpsPort || [port, httpsPort].some(x => !Number.isInteger(x) || x < 1 || x > 65535))
        throw new Error('Invalid ports');
    const { bundle, buildId, version } = await checkModule(kitRoot, edition);
    await requireFreePort(port);
    const key = (await fs.readFile(path.join(bundle,'pairing.key'),'utf8')).trim();
    if (!/^[a-f0-9]{48}$/i.test(key)) throw new Error('Pairing file is invalid');
    const args = ['--data-dir', dataDir, '--port', String(port), '--https-port', String(httpsPort)];
    if (test) args.push('--no-shell','--no-hotkey');
    if (!test && gameExe !== undefined) {
        if (!path.isAbsolute(gameExe) || path.basename(gameExe).toLowerCase() !== 'deadlock.exe' ||
            !(await fs.stat(gameExe)).isFile()) throw new Error('Expected the installed game executable');
        args.push('--game-exe', gameExe, '--follow-game');
    }
    const child = spawn(path.join(bundle, 'DeadlockTranslate.exe'), args, {
        shell: false, windowsHide: true, cwd: bundle, stdio: 'ignore'
    });
    let spawnError, exited = false;
    const closed = new Promise(resolve => {
        child.once('error', error => { spawnError = error; exited = true; resolve(); });
        child.once('exit', () => { exited = true; resolve(); });
    });
    try {
        const deadline = Date.now() + 20000;
        let health;
        while (!exited && Date.now() < deadline) {
            try { health = await readHealth(port); break; }
            catch (e) { if (e.code !== 'ECONNREFUSED') throw e; }
            await sleep(150);
        }
        if (spawnError) throw spawnError;
        if (exited || !health || health.buildId !== buildId || health.httpsPort !== httpsPort || !health.httpsReady)
            throw new Error('Backend unavailable, wrong build or local HTTPS not ready');
        const certificate = new X509Certificate(await fs.readFile(path.join(dataDir, 'localhost-certificate.cer')));
        const ca = certificate.toString();
        const first = await request(httpsPort, '/in-game/' + key, { ca });
        const cookie = first.headers['set-cookie']?.[0]?.split(';')[0];
        if (first.status !== 200 || !cookie || exited) throw new Error('Local session failed');
        async function json(route, body) {
            if (exited) throw new Error('Owned process has exited');
            const result = await request(httpsPort, route, { ca, cookie, method: body === undefined ? 'GET' : 'POST', body });
            if (result.status !== 200) throw new Error('Local API HTTP ' + result.status);
            return result.text ? JSON.parse(result.text) : null;
        }
        return {
            buildId, version, pid: child.pid, closed,
            health: () => readHealth(port),
            async openSettings() {
                if (test || exited) throw new Error('Settings browser unavailable');
                const result = await request(httpsPort, '/control/' + key + '/settings', { ca, method: 'POST' });
                if (result.status !== 200) throw new Error('Open settings failed');
            },
            async smoke() {
                if (!test) throw new Error('Use isolated test mode');
                const preview = await json('/api/terms/preview', { text: 'Haze', direction: 'incoming', provider: 'fast', bilingual: false });
                const heartbeat = await json('/game/' + key, { session: 'dlt-kit-local-test', seq: 1, messages: [], poll: [],
                    clientVersion: version, clientBuildId: buildId, multipartSupported: true });
                const matched = preview.localOnly && preview.matches.some(x => x.source === 'Haze' && x.target === '岚梦');
                if (!matched || heartbeat.seq !== 1) throw new Error('Terms or bridge check failed');
                return { edition, buildId, https: true, localGlossary: true, gameProtocol: true };
            },
            async stop() {
                if (exited) return;
                await json('/api/stop', {});
                const deadline = Date.now() + 8000;
                while (!exited && Date.now() < deadline) await sleep(100);
                if (!exited) throw new Error('Backend is still stopping');
            }
        };
    } catch (error) {
        if (!exited) { child.kill(); await closed; }
        throw error;
    }
}
module.exports = { checkModule, launch, readHealth };
