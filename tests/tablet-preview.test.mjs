import { readFile } from "node:fs/promises";
import assert from "node:assert/strict";
import { test } from "node:test";

const source = await readFile(new URL("../code/main.js", import.meta.url), "utf8");
const { tabletPreview } = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
const pieces = ["powered_millennium_puzzle", "powered_millennium_rod", "powered_millennium_necklace",
    "powered_millennium_ring", "powered_millennium_scales", "powered_millennium_key", "eye"];

test("all seven pieces show accurate static Tablet eligibility with no invented progress", () => {
    for (const id of pieces) {
        const card = tabletPreview(id);
        assert.equal(card.title, "Tablet material");
        assert.equal(card.progress, null);
        assert.match(card.recipe, /^Fixed recipe: .*Freeform can use any two distinct owned Items/);
        assert.match(card.location, /shop altar/);
    }
    assert.equal(tabletPreview("urn", {artifacts: []}, "mixed"), null);
});

test("fixed tooltips describe exact components, powers, and known ownership", () => {
    const fixed = "mixed_fusion_fixed";
    const puzzle = tabletPreview(pieces[0], {artifacts: [pieces[1]]}, fixed);
    assert.match(puzzle.recipe, /Puzzle \+ Rod \(owned\).*Arsenal Seal.*\+28 coins/);
    assert.equal(puzzle.progress, "1/7 owned · 0/6 fusions");
    assert.match(puzzle.passive, /Automatic pair.*Pharaoh/);
    assert.match(tabletPreview("eye", {artifacts: []}, fixed).recipe, /Sanctuary Tablet \(needs Arsenal, Fortune and Guardian seals\)/);
});

test("a saved freeform Tablet overrides a later fixed setting and separates existing powers", () => {
    const run = {artifacts: pieces.slice(0,3), powered_millennium_tablet: {mode:"freeform", steps:[{pieces:[0,1]}]}};
    const bound = tabletPreview(pieces[0], run, "mixed_combos_off_fusion_fixed");
    assert.match(bound.title, /Freeform/);
    assert.match(bound.recipe, /Already bound.*Guardian/);
    assert.equal(bound.passive, "Automatic pair combos are off.");
    assert.match(tabletPreview(pieces[2], run, "mixed").recipe, /Bind this Item.*Guardian/);
});

test("starter preview uses saved indices and counts one new common separately", async () => {
    const { starterDisplay } = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
    const cards = new Map([[11,{data:{type:1}}],[12,{data:{type:2}}],[13,{data:{type:4}}],[14,{data:{type:0x40}}],[15,{data:{type:1}}]]);
    const run = {
        pool:[11,12,13,14], selected:[0], guaranteed:[11],
        powered_starter_deck:{preview:{style:"powered_starter_supplement",plan:{selected:[0,1,2,3,4],card:15}}},
    };
    const summary=starterDisplay(run,cards);
    assert.deepEqual(summary,{monsters:2,spells:1,traps:1,extra:1,before_main:1,added:[12,13,14,15],
        removed:[],retained:[11],supplement:15});
    assert.deepEqual(run.pool,[11,12,13,14]);
    assert.deepEqual(run.selected,[0]);
    run.powered_starter_deck.preview.plan={selected:[0],card:null};
    assert.deepEqual(starterDisplay(run,cards).added,[]);
    assert.equal(starterDisplay(run,cards).supplement,null);
});
