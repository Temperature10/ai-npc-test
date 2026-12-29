// Node 22, no model, embedding service or Minecraft process.
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { createCopy } = require('./install.cjs');

const { dir, dispose } = createCopy();
try {
    const dest = path.join(dir, 'src/fusion');
    const copy = (file, to) => fs.copyFileSync(path.join(__dirname, 'test', file), to, fs.constants.COPYFILE_EXCL);
    copy('regression.mjs', path.join(dir, 'src/production-v2/regression.mjs'));
    for (const name of ['offline.mjs', 'test.mjs']) copy(name, path.join(dest, name));
    for (const name of ['delivery.json', 'production.json']) copy('fixtures/' + name, path.join(dest, name));

    const run = spawnSync(process.execPath, ['--import', './src/fusion/offline.mjs', '--test',
        '--test-force-exit', '--test-concurrency=1', '--test-reporter=spec',
        'src/production-v2/regression.mjs', 'src/fusion/test.mjs'], {
        cwd: dir, windowsHide: true, stdio: 'inherit', timeout: 90000,
        env: { SystemRoot: process.env.SystemRoot, PATH: process.env.PATH, TEMP: dir, TMP: dir, TMPDIR: dir, HOME: dir, USERPROFILE: dir }
    });
    if (run.error) throw run.error;
    process.exitCode = run.status ?? 1;
} finally {
    dispose();
}
