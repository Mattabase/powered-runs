import { readFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
import { test } from 'node:test';

const source = await readFile(new URL('../code/main.js', import.meta.url), 'utf8');
const { default: install, wireRelay } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);

test('missing relay internals do not reject the entire mod installation', async () => {
    const saved = { document: globalThis.document, fetch: globalThis.fetch, MutationObserver: globalThis.MutationObserver, warn: console.warn };
    const warnings = [];
    try {
        globalThis.document = { scripts: [], baseURI: 'https://example.invalid/', querySelector: () => null };
        globalThis.MutationObserver = class { observe() {} };
        globalThis.fetch = async () => { throw new Error('fixture: bundle has changed'); };
        console.warn = (...args) => warnings.push(args.join(' '));
        await assert.doesNotReject(() => install({ options: { relay_contract: 'round_trip', mastery_pace: 'off' } }));
        assert.ok(warnings.some(message => /relay/i.test(message)), 'Compatibility failure is diagnosed');
    } finally {
        Object.assign(globalThis, { document: saved.document, fetch: saved.fetch, MutationObserver: saved.MutationObserver });
        console.warn = saved.warn;
    }
});


const M = Object.fromEntries([
    'MOVE', 'ATTACK', 'SUMMONING', 'SUMMONED', 'SPSUMMONING', 'SPSUMMONED',
    'FLIPSUMMONING', 'FLIPSUMMONED',
].map((key, index) => [key, index]));
const L = { MZONE: 4 };
const monster = (sequence, location = L.MZONE) => ({ controller: 0, location, sequence });

class FakeDuel {
    activeSeats = [0];
    presentationKey = 'first duel';
    events = [];

    onMessage(message) {
        if (message.type === M.SUMMONED) this.events.push({ kind: 'summon', card: message.code });
        return 'native response';
    }

    summon(seat, sequence, code) {
        this.activeSeats[0] = seat;
        this.onMessage({ type: M.SUMMONING, controller: 0, sequence, code });
        this.onMessage({ type: M.SUMMONED, code });
    }

    attack(seat, sequence) {
        this.activeSeats[0] = seat;
        assert.equal(this.onMessage({ type: M.ATTACK, card: monster(sequence) }), 'native response');
    }

    get handoffs() {
        return this.events.filter(event => event.kind === 'powered_relay_attack');
    }
}

test('relay wiring is idempotent and follows copies by field slot across turns', () => {
    wireRelay(FakeDuel, M, L);
    const patched = FakeDuel.prototype.onMessage;
    wireRelay(FakeDuel, M, L);
    assert.equal(FakeDuel.prototype.onMessage, patched);
    const duel = new FakeDuel();
    duel.summon(0, 1, 123);
    duel.summon(1, 2, 123);
    duel.onMessage({ type: M.MOVE, from: monster(1), to: monster(3) });
    duel.attack(1, 1);
    assert.equal(duel.handoffs.length, 0);
    duel.attack(1, 3);
    duel.attack(1, 3);
    duel.attack(0, 2);
    assert.deepEqual(duel.handoffs.map(x => [x.setup_seat, x.attack_seat]), [[0, 1], [1, 0]]);
    duel.presentationKey = 'second duel';
    duel.attack(1, 3);
    assert.equal(duel.handoffs.length, 2);
});

test('relay does not credit a replacement card or guess ownership on a fresh engine', () => {
    wireRelay(FakeDuel, M, L);
    const duel = new FakeDuel();
    duel.summon(0, 1, 123);
    duel.onMessage({ type: M.MOVE, from: monster(3), to: monster(1) });
    duel.attack(1, 1);
    assert.equal(duel.handoffs.length, 0);
    const resumed = new FakeDuel();
    resumed.attack(1, 1);
    assert.equal(resumed.handoffs.length, 0);
    resumed.summon(0, 1, 123);
    resumed.attack(1, 1);
    assert.equal(resumed.handoffs.length, 1);
});

test('replaying the duel journal on a fresh engine reconstructs field ownership and paid directions', () => {
    wireRelay(FakeDuel, M, L);
    const journal = [
        duel => duel.summon(0, 1, 123),
        duel => duel.summon(1, 2, 123),
        duel => duel.onMessage({ type: M.MOVE, from: monster(2), to: monster(3) }),
        duel => duel.attack(1, 1),
    ];
    const first = new FakeDuel();
    const resumed = new FakeDuel();
    for (const step of journal) step(first);
    for (const step of journal) step(resumed);
    assert.deepEqual(resumed.handoffs, first.handoffs);
    resumed.attack(1, 1);
    resumed.attack(0, 3);
    assert.deepEqual(resumed.handoffs.map(event => [event.setup_seat, event.attack_seat]), [[0, 1], [1, 0]]);
});

test('Shared Assault records each player attacking with their own summoned monster only once', () => {
    wireRelay(FakeDuel, M, L);
    const duel = new FakeDuel();
    duel.attack(0, 0);
    duel.summon(0, 0, 123);
    duel.summon(1, 1, 123);
    duel.attack(0, 0);
    duel.attack(0, 0);
    duel.attack(1, 1);
    assert.deepEqual(duel.events.filter(event => event.kind === 'powered_relay_own_attack')
        .map(event => event.attack_seat), [0, 1]);
});

test('duel contract telemetry credits completed Normal Summons once per real seat', () => {
    class ContractDuel extends FakeDuel {
        onMessage(message) {
            if (message.type === M.SUMMONED) this.events.push({kind: 'summon', card: message.code, method: 'normal'});
            if (message.type === M.SPSUMMONED) this.events.push({kind: 'summon', card: message.code, method: 'special'});
            return 'native response';
        }
    }
    wireRelay(ContractDuel, M, L);
    const duel = new ContractDuel();
    duel.activeSeats[0] = 1;
    duel.onMessage({type: M.SPSUMMONING, controller: 0, sequence: 0, code: 7});
    duel.onMessage({type: M.SPSUMMONED, code: 7});
    duel.onMessage({type: M.SUMMONING, controller: 1, sequence: 3, code: 7});
    duel.onMessage({type: M.SUMMONED, code: 7});
    duel.summon(0, 1, 123);
    duel.summon(0, 2, 123);
    duel.summon(1, 3, 123);
    assert.deepEqual(duel.events.filter(e => e.kind === 'powered_contract_normal_summon'), [
        {kind: 'powered_contract_normal_summon', seat: 0}, {kind: 'powered_contract_normal_summon', seat: 1},
    ]);
});
