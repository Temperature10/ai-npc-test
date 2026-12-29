// Installed in the disposable copy's src/fusion/. F ranking and state are local.
import fs from 'node:fs';
import path from 'node:path';
import * as Production from '../production-v2/runtime.mjs';
import { rerank } from './context.mjs';

const { reg, vectors, model } = JSON.parse(fs.readFileSync(new URL('./index.json', import.meta.url), 'utf8'));
const groups = Object.keys(reg.groups);
const dynamic = Object.keys(reg.text);
const docs = { ...reg.text, ...Object.fromEntries(groups.map(g => ['@' + g, reg.groups[g][0]])) };
const catalog = new Set([...reg.base, ...dynamic, 'searchTools']);
const sessions = new WeakMap();
const bare = name => name.replace(/^!/, '');

function event(data) {
    if (process.env.HEARTH_TRACE)
        fs.appendFileSync(path.join(process.env.HEARTH_TRACE, 'router.jsonl'),
            JSON.stringify({ at: Date.now(), arm: 'fusion-v1', ...data }) + '\n');
}

function terms(text) {
    const words = text.replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase().match(/[a-z]+|[\u3400-\u9fff]+/gu) || [];
    return words.flatMap(w => /[a-z]/.test(w) ? [w] :
        [...w, ...Array.from({ length: w.length - 1 }, (_, i) => w.slice(i, i + 2))]);
}

const df = new Map(), corpus = new Map();
let total = 0;
for (const [key, text] of Object.entries(docs)) {
    const tokens = terms(key + ' ' + text), tf = new Map();
    for (const token of tokens) tf.set(token, (tf.get(token) || 0) + 1);
    for (const token of tf.keys()) df.set(token, (df.get(token) || 0) + 1);
    corpus.set(key, { tf, length: tokens.length });
    total += tokens.length;
}
const mean = total / corpus.size;

function cosine(a, b) {
    let dot = 0, x = 0, y = 0;
    for (let i = 0; i < a.length; i++) {
        dot += a[i] * b[i];
        x += a[i] * a[i];
        y += b[i] * b[i];
    }
    return dot / Math.sqrt(x * y || 1);
}

export function rank(keys, query, vec = null) {
    const tokens = new Set(terms(query));
    const hits = keys.map(k => {
        const { tf, length } = corpus.get(k);
        let bm = 0;
        for (const t of tokens) {
            const freq = tf.get(t);
            if (!freq) continue;
            const idf = Math.log(1 + (corpus.size - df.get(t) + .5) / (df.get(t) + .5));
            bm += idf * freq * 2.2 / (freq + 1.2 * (.25 + .75 * length / mean));
        }
        const sim = vec ? Math.max(...vectors[k].map(v => cosine(vec, v))) : 0;
        return { k, bm, sim, rrf: 0 };
    });
    for (const col of ['bm', 'sim']) {
        hits.filter(x => x[col] > 0).sort((a, b) => b[col] - a[col])
            .forEach((x, i) => { x.rrf += 1 / (61 + i); });
    }
    return hits.sort((a, b) => b.rrf - a.rrf || b.sim - a.sim || a.k.localeCompare(b.k));
}

export const searchTool = {
    name: '!searchTools',
    description: 'Find additional permitted tools if a needed capability is missing. No world action.',
    params: { query: { type: 'string', description: 'Missing capability in plain language or tool name.' } },
    perform: (agent, query) => sessions.get(agent)?.search(query) ?? 'No active tool session.'
};

export function invalidate(agent) {
    sessions.delete(agent);
    Production.invalidate(agent);
}

export class ToolTurn {
    visible = new Set();
    added = new Set();
    progress = {};
    step = 0;

    constructor(agent, text, registry) {
        this.agent = agent;
        this.registry = registry;
        this.goal = text || '';
        this.order = Production.begin(agent, text);
        sessions.set(agent, this);
    }

    current() { return sessions.get(this.agent) === this; }

    // Eligibility is independent of ranking. Check it again at search and execution
    // time, including changes after recipeInfo and runtime command blacklisting.
    allowed(name) {
        if (!this.current() || !catalog.has(name) || reg.disabled.includes(name) ||
            Production.hidden.has('!' + name)) return false;
        const cmd = this.registry.getCommand(name);
        if (!cmd || cmd.operatorOnly || this.agent.blocked_actions?.some(n => bare(n) === name)) return false;
        if (!this.order && (name === 'produce' || name === 'recipeInfo')) return false;
        if (this.order?.read && name !== 'stop' && this.registry.isAction(name)) return false;
        if (this.order?.sites.length && name === 'clearFurnace') return false;
        return true;
    }

    select(messages, query = {}) {
        const last = messages.at(-1);
        const feedback = last?.role === 'system' ? last.content.slice(-240) : '';
        const text = this.goal + ' ' + feedback;
        // Use F's first example query for the turn, never a previous player's vector.
        if (!this.step && query.model === model && query.vector?.length === 1024 && query.vector.every(Number.isFinite))
            this.vector = query.vector;

        const visible = new Set([...reg.base, 'searchTools'].filter(k => this.allowed(k)));
        const scores = rank(dynamic.filter(k => this.allowed(k)), text, this.vector);
        const byName = new Map(scores.map(x => [x.k, x.rrf]));
        const members = g => reg.groups[g][1].filter(k => byName.has(k));
        const keys = groups.filter(g => members(g).length).map(g => '@' + g);
        const best = rank(keys, text, this.vector).map(x => {
            const g = x.k.slice(1);
            return { g, score: .6 * x.rrf + .4 * Math.max(...members(g).map(k => byName.get(k))) };
        }).filter(x => x.score > 0).sort((a, b) => b.score - a.score).slice(0, 2);
        for (const { g } of best) for (const k of members(g)) visible.add(k);
        const top = scores.filter(x => x.rrf > 0).slice(0, 6).map(x => x.k);
        for (const k of top) visible.add(k);

        const changes = rerank({ visible, scores, base: reg.base, agent: this.agent, goal: this.goal,
            progress: this.progress, feedback, added: this.added });
        for (const k of this.added) if (this.allowed(k)) visible.add(k);
        this.visible = visible;
        event({ kind: 'offer', step: ++this.step, groups: best.map(x => x.g), rank: top,
            dim: this.vector?.length || 0, tools: [...visible], changes });
        return visible;
    }

    offered(name) {
        return this.visible.has(name) && this.allowed(name);
    }

    reject(name) {
        event({ kind: 'decision', step: this.step, name, valid: false, reason: 'unavailable' });
    }

    accept(command) {
        const name = bare(command.commandName);
        const valid = this.offered(name);
        if (valid && name !== 'searchTools') this.progress.lastAction = name;
        event({ kind: 'decision', step: this.step, name, valid });
        return valid;
    }

    search(query) {
        if (!this.offered('searchTools')) return 'Search unavailable.';
        const candidates = dynamic.filter(k => this.allowed(k) && !this.visible.has(k) && !this.added.has(k));
        const keys = rank(candidates, query).filter(x => x.bm > 0).slice(0, 3).map(x => x.k);
        for (const k of keys) this.added.add(k);
        event({ kind: 'search', step: this.step, on: keys });
        return keys.length ? 'New commands available next turn: ' + keys.join(', ') :
            'No additional permitted tool matched that query.';
    }

    // Private skills need an actual registry entry and local authorization, but
    // never an entry in the model's visible set.
    buildLocal(name, params) {
        if (!['collectBlocks', 'craftRecipe', 'smeltItem'].includes(name) ||
            !this.offered('produce') || this.agent.blocked_actions?.some(n => bare(n) === name) ||
            !this.registry.getCommand(name))
            return { error: 'This local production action is unavailable.' };
        return this.registry.buildCommand(name, params);
    }

    instruction() {
        const lines = ['Use only the commands documented here.'];
        if (this.offered('searchTools')) lines.push('Use searchTools if a needed capability is missing.');
        if (this.offered('produce') && this.offered('recipeInfo')) lines.push(Production.instruction,
            'Calling recipeInfo makes the rest of this player turn read-only.');
        else if (this.offered('produce')) lines.push('For explicit production call produce with the final item and NEW units. Never act on a question.');
        else if (this.offered('recipeInfo')) lines.push('Use recipeInfo only for questions. It locks this turn to read-only.');
        if (this.order?.read) lines.push('Read only. Answer or clarify without acting.');
        return lines.join(' ') + '\n';
    }
}
