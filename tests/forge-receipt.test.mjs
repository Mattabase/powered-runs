import test from "node:test";
import assert from "node:assert/strict";
import { forgeReceiptContinuation } from "../code/main.js";

const run = (id, reward) => ({duel:{id}, reward_slots:{duel:id,pending:true,...reward}});
const fixture = () => {
  const tally = {};
  const next = {disabled:false};
  const dialog = {querySelector:selector=>selector.includes("reward-slots")?next:tally};
  return {dialog,next,tally,handled:new WeakSet()};
};

test("continues directly to a queued Forge card picker for the same victory receipt",()=>{
  const {dialog,next,tally,handled}=fixture();
  const forge = run("win-a", {kind:"deck",powered_forge_pick:true});
  assert.equal(forgeReceiptContinuation(dialog,forge,handled),next);
  assert.equal(tally.hidden,true);
  assert.equal(forgeReceiptContinuation(dialog,forge,handled),null);
});

test("preserves first receipts, native prizes, stale offers, and later victories",()=>{
  const {dialog,next,handled}=fixture();
  assert.equal(forgeReceiptContinuation(dialog,run("win-a",{kind:"slots"}),handled),null);
  assert.equal(forgeReceiptContinuation(dialog,run("win-a",{kind:"deck"}),handled),null);
  assert.equal(forgeReceiptContinuation(dialog,run("win-a",{kind:"deck",powered_forge_pick:true,duel:"old"}),handled),null);
  assert.equal(forgeReceiptContinuation(dialog,run("win-b",{kind:"deck",powered_forge_pick:true,pending:false}),handled),null);
  next.disabled=true;
  assert.equal(forgeReceiptContinuation(dialog,run("win-b",{kind:"deck",powered_forge_pick:true}),handled),null);
  next.disabled=false;
  assert.equal(forgeReceiptContinuation(dialog,run("win-b",{kind:"deck",powered_forge_pick:true}),handled),next);
});
