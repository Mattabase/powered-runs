import { readFile } from "node:fs/promises";
import assert from "node:assert/strict";
import { test } from "node:test";

const source = await readFile(new URL("../code/main.js", import.meta.url), "utf8");
const { adaptServiceChoices, bargainSummary } = await import(
    `data:text/javascript;base64,${Buffer.from(source).toString("base64")}`
);

test("bargain summaries distinguish both roles and handle an older saved offer", () => {
    const title = "Tag curse bargain · +120 team coins · Next duel: enemy starts with 2,500 extra LP";
    const host = bargainSummary(title + " · Host review");
    assert.equal(host.reward, "+120 shared coins");
    assert.equal(host.penalty, "Enemy starts with 2,500 extra LP next duel");
    assert.match(host.status, /^Host review/);
    assert.match(bargainSummary(title + " · Teammate review").status, /^Host approved/);
    assert.match(bargainSummary(title).status, /Review the terms/);
    assert.match(bargainSummary("Tag curse bargain · +90 team coins · Next duel: team starts with 1,500 fewer LP").penalty,
        /1,500 fewer LP/);
    assert.equal(bargainSummary("Select a relic"), null);
});

function mockOffer(ids) {
    const buttons = ids.map(relic => ({
        dataset: { relic },
        textContent: "Choose relic",
        parentElement: { tagName: "ARTICLE", querySelectorAll: () => [] },
    }));
    let removed = false;
    const prompt = {
        textContent: "Choose 1 relic to keep for this run.",
        remove: () => { removed = true; },
    };
    const offer = {
        dataset: {},
        querySelector: selector => ({
            ":scope > p": prompt,
            ":scope > .relic-offer-options": { querySelectorAll: () => buttons },
        })[selector],
    };
    return { dialog: { querySelector: selector => selector === ".relic-offer" ? offer : null },
        buttons, removed: () => removed };
}

test("native and mixed or unknown relic pickers remain untouched", () => {
    for (const ids of [["eye"], ["powered_millennium_rod"], ["eye", "powered_quick_toolbox"],
        ["powered_tablet_unknown"], ["powered_bargain_agree", "powered_bargain_decline"]]) {
        const offer = mockOffer(ids);
        adaptServiceChoices(offer.dialog);
        assert.equal(offer.removed(), false);
        assert.ok(offer.buttons.every(button => button.textContent === "Choose relic"));
    }
});

test("service labels replace only presentation and retain the original action ID", () => {
    const offer = mockOffer(["powered_quick_toolbox", "powered_quick_signature"]);
    adaptServiceChoices(offer.dialog);
    adaptServiceChoices(offer.dialog);
    assert.equal(offer.removed(), false);
    assert.deepEqual(offer.buttons.map(button => [button.textContent, button.dataset.relic]), [
        ["Use Toolbox", "powered_quick_toolbox"], ["Use Signature", "powered_quick_signature"],
    ]);
});
