'use strict';
const path = require('node:path');
const os = require('node:os');
const fs = require('node:fs/promises');
const net = require('node:net');
const { launch } = require('./tongpin.cjs');

function freePort() {
    return new Promise((resolve, reject) => {
        const server = net.createServer();
        server.once('error', reject);
        server.listen(0, '127.0.0.1', () => {
            const port = server.address().port;
            server.close(() => resolve(port));
        });
    });
}

async function smoke() {
    const root = path.resolve(__dirname, '..');
    const runtime = path.join(root, 'runtime', 'dotnet-10.0.16-win-x64', 'dotnet.exe');
    await fs.access(runtime);
    for (const edition of ['full']) {
        const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'dlt-author-demo-'));
        let server;
        try {
            const port = await freePort();
            let httpsPort = await freePort();
            while (port === httpsPort) httpsPort = await freePort();
            server = await launch({ kitRoot: root, edition, dataDir: dir, port, httpsPort, test: true });
            const before = await server.health();
            if (!before.httpsReady || before.buildId !== server.buildId || before.version !== server.version) throw new Error('Backend identity mismatch');
            const checks = await server.smoke();
            const after = await server.health();
            if (after.clientBuildId !== server.buildId) throw new Error('Client build mismatch');
            console.log(JSON.stringify({ ...checks, clientBuildId: after.clientBuildId }));
        } finally {
            if (server) await server.stop();
            if (path.dirname(dir) === path.resolve(os.tmpdir()) && /^dlt-author-demo-[a-z0-9]+$/i.test(path.basename(dir)))
                await fs.rm(dir, { recursive: true, force: true, maxRetries: 3 });
        }
    }
}
smoke().catch(error => { console.error(error.message); process.exitCode = 1; });
