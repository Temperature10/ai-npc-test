// One set of checked edits against the original tree. Both features share the
// same registry, conversation prompt and Agent.handleMessage dispatch.
const assert = require('node:assert/strict');

function edit(source, edits, file) {
    let code = source.replaceAll('\r\n', '\n');
    for (const [before, after] of edits) {
        assert.equal(code.split(before).length, 2, file + ' unexpected anchor ' + before);
        code = code.replace(before, () => after);
    }
    return code;
}

const edits = {
    'agent/commands/index.js': [
        ['const commandList = queryList.concat(actionsList);', `import * as Production from '../../production-v2/runtime.mjs';
import { searchTool } from '../../fusion/router.mjs';
const commandList = [...Production.definitions, ...queryList, ...actionsList, searchTool];`],
        ['return actionsList.find(action => action.name === name) !== undefined;',
            "return name === '!produce' || actionsList.some(action => action.name === name);"],
        ['export function parseCommandBlock(message) {', 'export function parseCommandBlock(message, turn = null) {'],
        ['// only models write these blocks', `// Check before schema validation so a hidden name cannot elicit its parameter docs.
        if (typeof name === 'string' && (Production.hidden.has(withBang(name.trim())) ||
            (turn && !turn.offered(withoutBang(name.trim()))))) {
            found = { ...position, rejectedName: withoutBang(name.trim()), error: 'Command unavailable. Use only the documented tools.' };
            continue;
        }
        // only models write these blocks`],
        ["commandBlock('collectBlocks', { type: 'oak_log', num: 10 }) };", "commandBlock('inventory') };"],
        ["        commandBlock('collectBlocks', { type: 'oak_log', num: 10 }) +",
            "        (turn?.offered('inventory') ? commandBlock('inventory') : '') +"],
        ['export function getCommandDocs(agent) {', 'export function getCommandDocs(agent, turn) {'],
        ['        TARGET_DOCS;', "        TARGET_DOCS + (turn?.instruction() ?? '');"],
        ['if (command.operatorOnly || agent.blocked_actions', 'if (!turn?.offered(withoutBang(command.name)) || command.operatorOnly || agent.blocked_actions']
    ],
    'utils/examples.js': [
        ['async getRelevant(turns) {', 'async getRelevant(turns, query = null) {'],
        ['let embedding = await this.model.embed(turn_text);', `let embedding = await this.model.embed(turn_text);
            if (query) Object.assign(query, { vector: embedding, model: this.model.model_name });`],
        ['let selected_examples = await this.getRelevant(turns);', `return this.formatExamples(await this.getRelevant(turns));
    }

    formatExamples(selected_examples) {`]
    ],
    'models/prompter.js': [
        ['async replaceStrings(prompt, messages, examples=null, to_summarize=[])',
            'async replaceStrings(prompt, messages, examples=null, to_summarize=[], turn=null)'],
        [`        if (prompt.includes('$COMMAND_DOCS'))
            prompt = prompt.replaceAll('$COMMAND_DOCS', getCommandDocs(this.agent));`, ''],
        [`        if (prompt.includes('$EXAMPLES') && examples !== null)
            prompt = prompt.replaceAll('$EXAMPLES', await examples.createExampleMessage(messages));`,
        `        if (turn) {
            const query = {};
            const withExamples = prompt.includes('$EXAMPLES') && examples != null;
            const selected = withExamples ? await examples.getRelevant(messages, query) : [];
            if (prompt.includes('$COMMAND_DOCS')) {
                turn.select(messages, query);
                prompt = prompt.replaceAll('$COMMAND_DOCS', () => getCommandDocs(this.agent, turn));
            } else turn.visible.clear();
            if (withExamples) {
                const usable = selected.filter(example => example.every(msg => {
                    if (msg.role !== 'assistant') return true;
                    const parsed = parseCommandBlock(msg.content, turn);
                    return !parsed?.error;
                }));
                prompt = prompt.replaceAll('$EXAMPLES', () => usable.length ? examples.formatExamples(usable) : '');
            }
        } else if (prompt.includes('$EXAMPLES') && examples !== null)
            prompt = prompt.replaceAll('$EXAMPLES', await examples.createExampleMessage(messages));`],
        ['async promptConvo(messages) {', 'async promptConvo(messages, turn) {'],
        ['this.replaceStrings(prompt, messages, this.convo_examples);',
            'this.replaceStrings(prompt, messages, this.convo_examples, [], turn);']
    ],
    'agent/agent.js': [
        ['import { containsLegacyCommand,', `import * as Production from '../production-v2/runtime.mjs';
import * as mc from '../utils/mcdata.js';
import { ToolTurn, invalidate } from '../fusion/router.mjs';
import { getCommand, buildCommand, containsLegacyCommand,`],
        ['gatherMessage(source, message) {', 'gatherMessage(source, message) {\n        invalidate(this);'],
        ['const from_other_bot = serverProxy.isOtherAgent(source);', `const from_other_bot = serverProxy.isOtherAgent(source);
        const turn = new ToolTurn(this, !self_prompt && !from_other_bot && message, { getCommand, buildCommand, isAction });`],
        ['res = await this.prompter.promptConvo(history);', 'res = await this.prompter.promptConvo(history, turn);'],
        ['const command = parseCommandBlock(res);', `if (!turn.current()) break;
            const command = parseCommandBlock(res, turn);
            if (command?.rejectedName) turn.reject(command.rejectedName);`],
        ['this.self_prompter.handleUserPromptedCmd(self_prompt, isAction(command.commandName));',
        `if (!turn.accept(command)) {
                    if (!turn.current()) break;
                    await this.history.add('system', 'Command unavailable. Use only the documented tools.');
                    continue;
                }
                this.self_prompter.handleUserPromptedCmd(self_prompt, isAction(command.commandName));`],
        ['let execute_res = await executeCommand(this, command);',
        `const result = await Production.handle(this, turn.order, command, {
                    stop: () => checkInterrupt() || !turn.current(), mc, isAction,
                    build: (name, params) => turn.buildLocal(name, params), run: executeCommand
                });
                if (!turn.current()) break;
                if (result?.terminal) {
                    used_command = true;
                    if (result.reply) {
                        await this.history.add(this.name, result.reply);
                        await this.routeResponse(source, result.reply);
                    }
                    break;
                }
                let execute_res = result ? result.observation : await executeCommand(this, command);`]
    ],
    // Preserve production-v2's guards at the actual world/skill boundaries.
    'agent/library/world.js': [
        ['export function shouldPlaceTorch(bot) {', `import * as Production from '../../production-v2/runtime.mjs';
export function shouldPlaceTorch(bot) {
    if (Production.holdTorch(bot)) return false;`]
    ],
    'agent/library/skills.js': [
        ['if (crop && !isRipe(block))', 'if (!Production.canCollect(bot, block)) return false;\n        if (crop && !isRipe(block))'],
        ["let hasTable = world.getInventoryCounts(bot)['crafting_table'] > 0;",
            `if (Production.active(bot)) { log(bot, 'Workstation missing; no implicit placement.'); return false; }
            let hasTable = world.getInventoryCounts(bot)['crafting_table'] > 0;`],
        ['const recipe = recipes[0];', 'if (!Production.validStep(bot)) return false;\n    const recipe = recipes[0];'],
        ['return await opening(bot, () => bot.openFurnace(furnaceBlock));',
            `if (Production.active(bot)) {
            const actual = bot.blockAt(furnaceBlock.position);
            if (actual?.name !== furnaceBlock.name) { log(bot, 'Furnace disappeared. No interaction.'); return null; }
            if (!Production.validStep(bot)) return null;
            furnaceBlock = actual;
        }
        return await opening(bot, () => bot.openFurnace(furnaceBlock));`],
        ['// what the last one to use the furnace',
            `if (Production.active(bot)) {
        if (!Production.validStep(bot)) return await leave();
        if (furnace.outputItem() || furnace.inputItem() || furnace.fuelItem()) {
            log(bot, 'Occupied furnace. Left untouched.');
            return await leave();
        }
    }
    // what the last one to use the furnace`],
        ['let fuel = mc.getSmeltingFuel(bot);', 'let fuel = Production.fuel(bot, mc.getSmeltingFuel(bot));'],
        ['export async function craftRecipe(bot,', `import * as Production from '../../production-v2/runtime.mjs';
export async function craftRecipe(bot,`]
    ]
};
module.exports = { edits, edit };
