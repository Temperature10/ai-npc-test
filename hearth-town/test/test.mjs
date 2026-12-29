// check.cjs copies this file into src/fusion in the fresh Mindcraft tree.
import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import { Vec3 } from 'vec3';
import { Agent } from '../agent/agent.js';
import { History } from '../agent/history.js';
import { setSettings } from '../agent/settings.js';
import { Prompter } from '../models/prompter.js';
import { Examples } from '../utils/examples.js';
import { profileDefaults } from '../utils/profiles.js';
import * as commands from '../agent/commands/index.js';
import * as mc from '../utils/mcdata.js';
import * as Production from '../production-v2/runtime.mjs';
import { ToolTurn, rank, invalidate } from './router.mjs';

const require = createRequire(import.meta.url);
const reg = require('prismarine-registry')('1.21.6');
const { Recipe } = require('prismarine-recipe')(reg);
const { reg: catalog, vectors } = require('./index.json');
const production = require('./production.json'), delivery = require('./delivery.json');
const profile = profileDefaults('assistant');
const privateNames = /craftRecipe|smeltItem|getCraftingPlan/;
const cmd = commands.commandBlock;
const make = (item, count) => cmd('produce', { item, count });
const search = query => cmd('searchTools', { query });
const noop = () => {};
mock.method(console, 'log', noop);
mock.method(console, 'warn', noop);
mc.useVersion('1.21.6');
setSettings({ language: 'en', max_messages: 100, max_commands: 10, listen_cooldown: 0 });

function trace(kind) {
    const file = process.env.HEARTH_TRACE + '/' + kind + '.jsonl';
    return fs.existsSync(file) ? fs.readFileSync(file, 'utf8').trim().split('\n').map(JSON.parse) : [];
}
const offers = () => trace('router').filter(e => e.kind === 'offer');

// Real handleMessage, history, example retrieval, prompt, command parser, Planner,
// crafting and furnace skills. Fake chat responses, game I/O and action scheduler.
function scenario(initial = {}, fixture = null) {
    process.env.HEARTH_TRACE = fs.mkdtempSync('./events-');
    const bag = { ...initial }, actions = [], prompts = [], replies = [], clicks = [], queries = [];
    const items = () => Object.entries(bag).filter(([, count]) => count > 0)
        .map(([name, count]) => ({ name, count, type: mc.getItemId(name) }));
    const bump = (id, n) => {
        const name = mc.getItemName(id);
        bag[name] = (bag[name] || 0) + n;
        assert.ok(bag[name] >= 0, name);
        if (!bag[name]) delete bag[name];
    };
    const furnacePos = new Vec3(1, 64, 0), trunk = new Vec3(2, 64, 0);
    const bot = {
        registry: reg, username: 'Andy', entities: {}, entity: { position: new Vec3(0, 64, 0) },
        time: { timeOfDay: 10 }, game: { gameMode: 'survival' }, world: { getBiome: () => 0 },
        modes: { pause: noop, flushBehaviorLog: () => '', getMiniDocs: () => '' },
        health: 20, food: 20, output: '', armorManager: { equipAll: noop },
        inventory: { items, get slots() { return [...Array(9), ...items()]; } },
        getEquipmentDestSlot: () => 45, lookAt: noop, closeWindow: noop,
        findBlocks({ matching }) {
            if (matching === reg.blocksByName.furnace.id) return [furnacePos];
            if (Array.isArray(matching) && matching.length < 100 && matching.includes(reg.blocksByName.oak_log.id)) return [trunk];
            return [];
        },
        blockAt(position) {
            const name = position.equals(furnacePos) ? 'furnace' : position.equals(trunk) ? 'oak_log' :
                position.y === 65 ? 'oak_leaves' : 'air';
            return { name, position, type: reg.blocksByName[name].id };
        },
        recipesFor(id, metadata, unused, table) {
            return Recipe.find(id, metadata).filter(r => (!r.requiresTable || table) &&
                r.delta.every(x => (bag[mc.getItemName(x.id)] || 0) + x.count >= 0));
        },
        craft(recipe) {
            clicks.push(['craft', mc.getItemName(recipe.result.id)]);
            for (const x of recipe.delta) bump(x.id, x.count);
        },
        openFurnace() {
            let output;
            return {
                inputItem: () => null, fuelItem: () => null, outputItem: () => output,
                putFuel(id, _, n) { clicks.push(['fuel', mc.getItemName(id), n]); bump(id, -n); },
                putInput(id, _, n) {
                    clicks.push(['input', mc.getItemName(id), n]);
                    bump(id, -n);
                    if (mc.getItemName(id) === 'oak_log') output = { type: mc.getItemId('charcoal'), count: n };
                },
                takeOutput() {
                    const result = output;
                    bump(result.type, result.count);
                    output = null;
                    return result;
                }
            };
        }
    };
    const agent = Object.assign(new Agent(), {
        name: 'Andy', bot, blocked_actions: [], bot_messages: [], prompts_started: 0, prompts_finished: 0, prompting: 0,
        self_prompter: { isActive: () => false, shouldInterrupt: () => false, isStopped: () => true, handleUserPromptedCmd: noop },
        routeResponse: (_, text) => { if (text) replies.push(text); },
        actions: { async runAction(label, run) {
            actions.push(label);
            bot.output = '';
            if (label === 'action:collectBlocks') {
                // Supply only the quantity requested by the Planner; no pathfinder or digging.
                const { type, num } = trace('production').filter(e => e.kind === 'local').at(-1).next.params;
                bump(mc.getItemId(type), num);
            } else await run();
            return { message: bot.output };
        } }
    });
    agent.history = new History(agent);
    agent.history.save = noop;
    const examples = new Examples(fixture ? {
        model_name: fixture.model,
        async embed(text) { queries.push(text); return fixture.vector; }
    } : null, 2);
    // Force a real upstream example containing the retired command into the selected set.
    const old = profile.conversation_examples.find(e => JSON.stringify(e).includes('craftRecipe'));
    assert.ok(old);
    examples.examples = [old];
    const script = [];
    agent.prompter = Object.assign(Object.create(Prompter.prototype), {
        agent, profile: { ...profile }, convo_examples: examples, cooldown: 0, last_prompt_time: 0, _saveLog: noop,
        chat_model: { async sendRequest(history, prompt) {
            prompts.push({ history, prompt });
            return script.shift() ?? '';
        } }
    });
    async function ask(text, ...responses) {
        script.push(...responses);
        await agent.handleMessage('Player', text, responses.length);
        assert.equal(script.length, 0, 'Unexpected early termination');
        for (const { prompt } of prompts) assert.doesNotMatch(prompt, privateNames);
    }
    const observations = () => agent.history.turns.filter(t => t.role === 'system').map(t => t.content);
    return { agent, bot, bag, actions, prompts, replies, clicks, queries, ask, observations };
}

test('only F and production-v2 are installed, no old executor or unindexed entries', () => {
    assert.deepEqual(fs.readdirSync('src/production-v1').sort(), ['recipe.mjs', 'split.mjs']);
    assert.doesNotMatch(fs.readFileSync('src/production-v1/recipe.mjs', 'utf8'), /function parse|smeltPlan|aliases/);
    assert.doesNotMatch(fs.readdirSync('src').join(' '), /recovery|orders|\bv[34]\b/);
    assert.equal(commands.commandExists('startOrder'), false);
    assert.equal(commands.isAction('produce'), true);
    assert.equal(commands.isAction('recipeInfo'), false);
    assert.ok(commands.buildCommand('produce', { item: 'stick', count: 0 }).error);
    assert.doesNotMatch(JSON.stringify(catalog) + Object.keys(vectors).join(' '), privateNames);
    for (const name of [...catalog.base, ...Object.keys(catalog.text)]) assert.ok(commands.getCommand(name), name);
    for (const key of Object.keys(catalog.text)) assert.ok(vectors[key].length);
    for (const key of ['recipeInfo', 'produce']) {
        for (const v of vectors[key]) assert.ok(rank([key], '', v)[0].sim > .999);
    }
});

test('explicit read-only order hides writes even before the first model choice', async () => {
    const s = scenario({ oak_log: 2 });
    await s.ask('只查配方，木炭怎么烧？', make('charcoal', 1),
        cmd('recipeInfo', { item: 'charcoal', count: 1 }), search('produce smeltItem 挖矿'), '需要原木、燃料和炉子。');
    for (const { prompt } of s.prompts) {
        assert.match(prompt, /\nrecipeInfo: /);
        assert.doesNotMatch(prompt, /\n(produce|collectBlocks|goTo|givePlayer): |FIRST call produce/);
    }
    const obs = s.observations();
    assert.match(obs[0], /unavailable/);
    assert.doesNotMatch(obs.join(' '), privateNames);
    const answer = JSON.parse(obs[1]);
    assert.ok(answer.readOnly && !answer.executed && answer.input === 'oak_log' && answer.fuel === 'oak_log');
    assert.deepEqual(s.actions, []);
    assert.deepEqual(s.bag, { oak_log: 2 });
});

test('recipeInfo closes writes and previously pinned candidates until a fresh player turn', async () => {
    const s = scenario({ oak_planks: 2 });
    await s.ask('帮我合成木棍', search('discard'), cmd('recipeInfo', { item: 'stick', count: 4 }),
        make('stick', 4), cmd('discard', { items: { oak_planks: 1 } }), '请确认。');
    assert.match(s.prompts[0].prompt, /\nproduce: /);
    assert.match(s.prompts[1].prompt, /\ndiscard: /);
    assert.doesNotMatch(s.prompts[2].prompt, /\n(produce|discard): /);
    assert.equal(s.actions.length, 0);
    await s.ask('帮我合成木棍', make('stick', 4));
    assert.deepEqual(s.bag, { stick: 4 });
    assert.doesNotMatch(s.prompts.at(-1).prompt, /\ndiscard: /);
});

test('one explicit final product dispatches two real craft skills, checking each inventory delta', async () => {
    const s = scenario({ oak_log: 1, stick: 4 });
    await s.ask('帮我制作 8 根木棍', make('stick', 8));
    assert.deepEqual(s.actions, ['action:craftRecipe', 'action:craftRecipe']);
    assert.deepEqual(s.clicks, [['craft', 'oak_planks'], ['craft', 'stick'], ['craft', 'stick']]);
    assert.deepEqual(s.bag, { stick: 12 });
    assert.match(s.replies.at(-1), /新做 8 .*共 12/);
    const events = trace('production');
    assert.deepEqual(events.map(e => e.kind), ['turn', 'order', 'lookup', 'local', 'receipt', 'lookup', 'local', 'receipt', 'done']);
    assert.deepEqual(events.filter(e => e.kind === 'lookup').map(e => e.bag), [{ oak_log: 1, stick: 4 }, { stick: 4, oak_planks: 4 }]);
});

test('archived query reaches the prompt once, then permitted timber and furnace with reserved fuel', async () => {
    const s = scenario({}, production);
    await s.ask(production.text, make('charcoal', 1));
    assert.deepEqual(s.queries, [production.text]);
    assert.equal(offers()[0].dim, 1024);
    assert.match(s.prompts[0].prompt, /\nproduce: /);
    assert.deepEqual(s.actions, ['action:collectBlocks', 'action:smeltItem']);
    assert.deepEqual(s.clicks, [['fuel', 'oak_log', 1], ['input', 'oak_log', 1]]);
    assert.deepEqual(s.bag, { charcoal: 1 });
    assert.match(s.replies.at(-1), /新做 1 个 charcoal/);
});

test('one log cannot serve twice and missing materials go back to the original ReAct loop', async () => {
    const s = scenario({ oak_log: 1 });
    await s.ask('只用背包里的原木烧一块木炭，禁止采集', make('charcoal', 1), cmd('inventory'), '还缺燃料。');
    const result = JSON.parse(s.prompts[1].history.at(-1).content);
    assert.equal(result.code, 'MISSING_MATERIAL');
    assert.ok(result.missing.oak_log);
    assert.match(s.prompts[2].history.at(-1).content, /INVENTORY[\s\S]*oak_log: 1/);
    assert.deepEqual(s.bag, { oak_log: 1 });
    assert.deepEqual(s.actions, []);
});

test('ordinary inventory and status use original handlers without a Planner lookup', async () => {
    const s = scenario({ oak_log: 3 });
    await s.ask('查看生命值和饥饿程度', cmd('stats'), cmd('inventory'), '查看完毕。');
    assert.match(s.observations()[0], /Health: 20/);
    assert.match(s.observations()[1], /oak_log: 3/);
    assert.doesNotMatch(s.prompts[0].prompt, /\nproduce: |FIRST call produce/);
    assert.deepEqual(trace('production').map(e => e.kind), ['turn']);
});

test('model cannot access hidden commands, blocked or unoffered actions even through search', async () => {
    const s = scenario({ oak_log: 2 });
    s.agent.blocked_actions = ['!givePlayer', 'produce'];
    await s.ask('烧一块木炭，再交给我', cmd('craftRecipe', { recipe_name: 'oak_planks', num: 1 }),
        cmd('!smeltItem', { item_name: 'oak_log', num: 1 }), cmd('getCraftingPlan', {}),
        search('craftRecipe smeltItem getCraftingPlan givePlayer produce attack'), make('charcoal', 1), '停止。');
    assert.equal(s.observations().filter(line => line.includes('unavailable')).length, 4);
    assert.deepEqual(trace('router').filter(e => e.kind === 'decision' && !e.valid).map(e => e.name),
        ['craftRecipe', 'smeltItem', 'getCraftingPlan', 'produce']);
    for (const e of trace('router')) {
        const names = [...(e.tools || []), ...(e.on || []), ...(e.changes?.hints || [])];
        assert.ok(!names.some(n => ['attack', 'givePlayer', 'produce'].includes(n) || privateNames.test(n)));
    }
    assert.deepEqual(s.actions, []);
    assert.deepEqual(s.bag, { oak_log: 2 });
});

test('failed local permission check cannot be bypassed through produce', async () => {
    const s = scenario({ oak_planks: 2 });
    s.agent.blocked_actions = ['craftRecipe'];
    await s.ask('合成四根木棍', make('stick', 4), '当前无法合成。');
    assert.match(s.observations()[0], /UNSUPPORTED_ARGUMENT/);
    assert.deepEqual(s.actions, []);
});

test('search can expose the public production entries without enabling their private implementations', async () => {
    const s = scenario({ oak_planks: 2 });
    await s.ask('Scan surroundings', search('produce recipeInfo'), '停止。');
    assert.doesNotMatch(s.prompts[0].prompt, /\n(produce|recipeInfo): /);
    assert.match(s.prompts[1].prompt, /\nproduce: /);
    assert.match(s.prompts[1].prompt, /\nrecipeInfo: /);
    assert.match(s.prompts[1].prompt, /FIRST call produce/);
    assert.deepEqual(s.actions, []);
    assert.doesNotMatch(s.observations()[0], privateNames);
});

test('multi-part goal returns a receipt to ReAct and offers delivery without auto-delivering', async () => {
    const s = scenario({ oak_planks: 2, stick: 3 });
    await s.ask('制作 4 根木棍，然后交给我', make('stick', 4), cmd('inventory'), '还没交付。');
    const receipt = JSON.parse(s.prompts[1].history.at(-1).content);
    assert.deepEqual([receipt.produced, receipt.added, receipt.now], [true, 4, 7]);
    assert.match(s.prompts[1].prompt, /\ngivePlayer: /);
    assert.deepEqual(s.actions, ['action:craftRecipe']);
    assert.deepEqual(s.bag, { stick: 7 });
});

test('unexpected output stops local execution and prevents another consumption', async () => {
    const s = scenario({ oak_log: 1 });
    s.bot.craft = () => { delete s.bag.oak_log; s.bag.oak_planks = 3; };
    await s.ask('制作 8 根木棍', make('stick', 8), make('stick', 8), '未完成。');
    assert.deepEqual(s.observations().map(line => JSON.parse(line).code), ['STEP_MISMATCH', 'ALREADY_ATTEMPTED']);
    assert.deepEqual(s.actions, ['action:craftRecipe']);
    assert.deepEqual(s.bag, { oak_planks: 3 });
    assert.ok(!trace('production').some(e => e.kind === 'done'));
});

test('archived delivery request retains givePlayer once the agent has cargo', () => {
    const s = scenario();
    const turn = new ToolTurn(s.agent, delivery.text, commands);
    turn.select([], delivery);
    s.bag.oak_log = 2;
    const second = turn.select([{ role: 'system', content: 'Action output:\nCollected 2 oak_log. Gained 2 oak_log.' }]);
    assert.ok(second.has('givePlayer'));
    assert.ok(offers().every(o => o.dim === 1024));
    assert.ok(offers().at(-1).changes.hints.includes('givePlayer'));
});

test('cargo swaps in a missing delivery action without expanding the offer', () => {
    const s = scenario();
    const goal = 'Scan surroundings, follow and bring me logs';
    const turn = new ToolTurn(s.agent, goal, commands);
    const first = turn.select([]);
    assert.ok(!first.has('givePlayer'));
    assert.ok(commands.parseCommandBlock(cmd('givePlayer', {}), turn).error.includes('unavailable'));
    s.bag.oak_log = 2;
    const second = turn.select([]);
    assert.equal(second.size, first.size);
    assert.ok(second.has('givePlayer'));
    assert.ok(offers().at(-1).changes.swaps.some(pair => pair.add === 'givePlayer'));
    s.agent.blocked_actions = ['givePlayer'];
    assert.ok(!turn.select([]).has('givePlayer'));
    assert.doesNotMatch(turn.search('givePlayer'), /givePlayer/);
});

test('search is lexical and pinned only on subsequent prompts for the same player order', () => {
    const s = scenario();
    const goal = 'Scan surroundings';
    const next = new ToolTurn(s.agent, goal, commands);
    next.select([]);
    assert.match(next.search('givePlayer'), /givePlayer/);
    assert.ok(!next.offered('givePlayer'));
    assert.ok(next.select([]).has('givePlayer'));
    assert.ok(next.added.size <= 3);
    const fresh = new ToolTurn(s.agent, goal, commands);
    assert.ok(!fresh.select([]).has('givePlayer'));
    assert.ok(!next.offered('givePlayer'));
    invalidate(s.agent);
    assert.ok(!fresh.offered('inventory'));
});

test('wrong embedding model, absent vectors and no command docs do not reuse stale offers', async () => {
    const s = scenario();
    const t = new ToolTurn(s.agent, '查看生命值', commands);
    t.select([], { ...production, model: 'other' });
    assert.equal(offers().at(-1).dim, 0);
    assert.ok(t.offered('inventory'));
    await s.agent.prompter.replaceStrings('No commands.', [], null, [], t);
    assert.ok(!t.offered('inventory'));
    const system = new ToolTurn(s.agent, null, commands);
    system.select([], production);
    assert.ok(!system.offered('produce') && !system.offered('recipeInfo'));
    assert.equal(Production.active(s.bot), false);
});
