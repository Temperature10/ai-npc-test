// Map the frozen retrieval index to the public production commands.
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const assert = require('node:assert/strict');

function catalog() {
    const read = name => fs.readFileSync(path.join(__dirname, 'data', name), 'utf8').replaceAll('\r\n', '\n');
    const raw = read('catalog.json');
    const reg = JSON.parse(raw);
    const index = JSON.parse(read('vectors.json'));
    const hash = createHash('sha256').update(raw).digest('hex');
    assert.equal(hash, index.catalogHash, 'F catalog and embeddings do not match');
    assert.equal(index.model, 'text-embedding-v4');

    // Old vectors are retrieval signals only. Collapse hits BEFORE ranking, so
    // the same public tool cannot take two RRF slots or two votes.
    const proxies = {
        produce: ['craftRecipe', 'smeltItem'],
        recipeInfo: ['getCraftingPlan']
    };
    const retired = Object.values(proxies).flat();
    const members = reg.groups.produce[1];
    for (const k of retired) {
        assert.ok(members.includes(k) && reg.text[k]);
        delete reg.text[k];
    }
    reg.groups.produce[1] = [...members.filter(k => !retired.includes(k)), 'recipeInfo', 'produce'];
    reg.text.produce = '制作合成成品、木板、木棍、木镐、火把、熔炉。烧制原木成木炭，熔炼矿石成锭、烹饪。Make, craft, smelt or cook a finished product, new units.';
    reg.text.recipeInfo = '只读查询配方、合成、熔炼、怎么做、需要多少材料和燃料、缺什么、够不够、能做几件。Check recipe, ingredients, batches, capacity and deficits without acting.';
    const dynamic = [...Object.values(reg.groups).flatMap(([, tools]) => tools), ...reg.other];
    assert.deepEqual(dynamic.slice().sort(), Object.keys(reg.text).sort());
    const vectors = Object.create(null);
    for (const name of [...dynamic, ...Object.keys(reg.groups).map(g => '@' + g)]) {
        vectors[name] = (proxies[name] || [name]).map(source => {
            const v = index.vectors[source];
            assert.ok(v?.length === 1024 && v.every(Number.isFinite), 'Invalid vector for ' + source);
            return v;
        });
    }
    return { reg, model: index.model, sourceCatalogHash: hash, vectors };
}
module.exports = { catalog };
