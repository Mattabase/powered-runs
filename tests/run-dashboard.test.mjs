import test from "node:test";
import assert from "node:assert/strict";
import { openingDeckSummary, ownedEffectRows, pendingVictoryChoices, runDashboard } from "../code/main.js";

test("recap uses native duel receipts and omits a rejected Bank withdrawal",()=>{
  const rows=runDashboard({run:{
    stage:"gameover",gold:110,powered_bank_payout:{coins:50,rejected:true},
    timeline:[{duel:1,won:true,coins:70},{duel:2,won:false,coins:0},{won:true,coins:900}],
  }});
  assert.deepEqual(rows, [
    ["Wallet","110 coins"],["Run result","Run ended"],["Duels won","1"],
    ["Coins in the native duel record","70 coins"],["Monsters upgraded","0"],
  ]);
});

test("shows authored conditions only for currently owned relics and uses the current Reliquary terms",()=>{
  const content={artifacts:{light:["Light Orb",25,"LIGHT monsters gain 200 ATK/DEF."],dark:["Dark Orb",25,"DARK bonus."]}};
  assert.deepEqual(ownedEffectRows({
    artifacts:["light","light","missing"],
    powered_ember_reliquary:{coins:30,enemy_lp:1800,purified:true},
  },content),[
    ["Light Orb","LIGHT monsters gain 200 ATK/DEF."],
    ["Ember Reliquary","+30 coins per win · Purified"],
  ]);
});

test("summarizes only the selected Main Deck and ignores Extra Deck monsters",()=>{
  const cards=new Map([
    [1,{data:{type:1,level:4}}], [2,{data:{type:1,level:7}}],
    [3,{data:{type:0x41,level:8}}], [4,{data:{type:2,level:0}}],
  ]);
  assert.equal(openingDeckSummary({pool:[1,2,3,4],selected:[0,1,2,3]},cards),
    "3 main cards · 1 Level 1–4 monsters · 1 Level 5+ monsters");
  assert.equal(openingDeckSummary({pool:[9],selected:[0]},cards),null);
});

test("keeps pending reward prompts in order and leaves closed rewards out",()=>{
  assert.deepEqual(pendingVictoryChoices({
    reward_slots:{pending:true}, powered_forge_choices:[{}], powered_evolution_pending:{duel:"won"},
    relic_offer:{title:"Pick your cache"},
  }),["Collect your card rewards","Choose a Forge card or pass","Choose a deck evolution or pass","Pick your cache"]);
  assert.deepEqual(pendingVictoryChoices({reward_slots:{pending:false,powered_forge_pick:true}}),[]);
});

test("uses the viewing seat's balance alongside shared milestones",()=>{
  const data={run:{history_mode:"tag",gold:626,powered_bank_overview:{coins:30},
    powered_expedition:{step:3}, powered_tablet_results:[{name:"Duelist's Tribute",power:"+28 coins after each win"}]},
    profile:{powered_coin_bank:{coins:65}}};
  assert.deepEqual(runDashboard(data),[
    ["Team wallet","626 coins"],["Team Millennium Tablet","0/7 Pieces · 1/6 fusions"],
    ["Duelist's Tribute","+28 coins after each win"],["Team expedition","Complete"],["Your Bank savings","30 coins"],
  ]);
});
