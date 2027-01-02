import test from "node:test";
import assert from "node:assert/strict";
import { pendingVictoryChoices, runDashboard } from "../code/main.js";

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
