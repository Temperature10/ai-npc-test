// Builds a fresh copy only. No destination argument, old installer or server entry point.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { edits, edit } = require('./adapter.cjs');
const { catalog } = require('./catalog.cjs');

const root = __dirname;
const game = process.env.MINDCRAFT_DIR ? path.resolve(process.env.MINDCRAFT_DIR) : path.join(root, 'mindcraft');
const runtime = path.join(root, 'runtime');
const revision = 'a678dd2a9a63a701b5b6de41af6f2fc021310947';
const git = (...args) => execFileSync('git', ['-C', game, ...args], { encoding: 'utf8', windowsHide: true });
const read = name => fs.readFileSync(path.resolve(__dirname, name), 'utf8').replaceAll('\r\n', '\n');

function modules() {
    const generated = new Map();
    for (const [file, ops] of Object.entries(edits))
        generated.set(file, edit(fs.readFileSync(path.join(game, 'src', file), 'utf8'), ops, file));

    // Ready-to-install modules. No historical experiment directories are needed.
    for (const name of [
        'production-v1/recipe.mjs', 'production-v1/split.mjs',
        'production-v2/plan.mjs', 'production-v2/runtime.mjs',
        'fusion/context.mjs', 'fusion/router.mjs'
    ]) generated.set(name, read('src/' + name));
    generated.set('fusion/index.json', JSON.stringify(catalog()));
    return generated;
}

function createCopy() {
    assert.ok(fs.existsSync(path.join(game, '.git')), 'Clone the pinned Mindcraft revision first. See README.md.');
    assert.equal(git('rev-parse', 'HEAD').trim(), revision, 'Unexpected Mindcraft base');
    assert.ok(fs.existsSync(path.join(game, 'node_modules', 'mineflayer')), 'Install Mindcraft dependencies first. See README.md.');
    fs.mkdirSync(runtime, { recursive: true });
    git('diff', '--quiet', 'HEAD', '--');
    assert.equal(fs.realpathSync(runtime), path.join(fs.realpathSync(root), 'runtime'));
    const files = git('ls-tree', '-r', '--name-only', '-z', 'HEAD').split('\0').filter(Boolean);
    const generated = modules();
    const dir = fs.mkdtempSync(path.join(runtime, 'fusion-v1-'));
    const link = path.join(dir, 'node_modules');
    const dispose = () => {
        assert.equal(path.dirname(fs.realpathSync(dir)), fs.realpathSync(runtime));
        assert.ok(/^fusion-v1-[a-zA-Z0-9]{6}$/.test(path.basename(dir)));
        if (fs.existsSync(link)) {
            assert.ok(fs.lstatSync(link).isSymbolicLink());
            fs.unlinkSync(link);
        }
        fs.rmSync(dir, { recursive: true, maxRetries: 3 });
    };
    try {
        for (const file of files) {
            if (file.startsWith('src/') && generated.has(file.slice(4))) continue;
            const dest = path.join(dir, file);
            fs.mkdirSync(path.dirname(dest), { recursive: true });
            fs.copyFileSync(path.join(game, file), dest, fs.constants.COPYFILE_EXCL);
        }
        for (const [file, source] of generated) {
            const dest = path.join(dir, 'src', file);
            fs.mkdirSync(path.dirname(dest), { recursive: true });
            fs.writeFileSync(dest, source, { flag: 'wx' });
        }
        fs.symlinkSync(path.join(game, 'node_modules'), link, process.platform === 'win32' ? 'junction' : 'dir');
        return { dir, dispose };
    } catch (error) {
        dispose();
        throw error;
    }
}

module.exports = { createCopy, revision };
if (require.main === module) console.log(createCopy().dir);
