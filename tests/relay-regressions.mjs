import assert from "node:assert/strict";
import fs from "node:fs";
const { installRelayTracker } = await import("data:text/javascript;base64," + fs.readFileSync(new URL("../code/main.js", import.meta.url)).toString("base64"));
const M = Object.fromEntries(["MOVE","SWAP","SUMMONING","SUMMONED","SPSUMMONING","SPSUMMONED","FLIPSUMMONING","FLIPSUMMONED","ATTACK","SHUFFLE_SET_CARD"].map((name, i) => [name, i]));
const L = { MZONE: 4 };
class Duel {
  constructor() { this.activeSeats = [0, 0]; this.presentationKey = "test"; this.events = []; }
  onMessage(m) {
    if (m.type === M.SUMMONING) this.last = m;
    if (m.type === M.SUMMONED) this.events.push({kind:"summon", card:this.last.code});
  }
}
installRelayTracker(Duel, M, L);
function summon(e, sequence, code) {
  e.onMessage({type:M.SUMMONING, controller:0, sequence, code});
  e.onMessage({type:M.SUMMONED});
}
const card = (controller, sequence, code) => ({controller, location:L.MZONE, sequence, code});
const attack = (e, sequence, code) => e.onMessage({type:M.ATTACK, card:card(0,sequence,code)});
const relay = e => e.events.filter(event => event.kind === "powered_relay_attack");
{
  const e = new Duel(); summon(e, 0, 100);
  e.onMessage({type:M.SWAP, card1:card(0,0,100), card2:card(1,1,200)});
  e.activeSeats[0] = 1; attack(e,0,200);
  assert.deepEqual(relay(e), []);
}
{
  const e = new Duel(); summon(e, 0, 100); e.activeSeats[0] = 1; summon(e, 1, 200);
  e.onMessage({type:M.SWAP, card1:card(0,0,100), card2:card(0,1,200)});
  attack(e,0,200); assert.deepEqual(relay(e), []);
  attack(e,1,100); attack(e,1,100); assert.equal(relay(e).length,1); assert.equal(relay(e)[0].card,100);
  e.activeSeats[0] = 0; attack(e,0,200); assert.equal(relay(e).length,2); assert.equal(relay(e)[1].card,200);
}
{
  const e = new Duel(); summon(e,0,100);
  e.onMessage({type:M.MOVE, from:card(0,0,100), to:card(0,1,100)});
  e.activeSeats[0]=1; attack(e,1,100); assert.equal(relay(e)[0].card,100);
}
console.log("PASS Relay swaps across sides, swaps within a side, movement, and repeat attack");
