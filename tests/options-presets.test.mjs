import { readFile } from "node:fs/promises";
import assert from "node:assert/strict";
import { test } from "node:test";

const manifest = JSON.parse(await readFile(new URL("../mod.json", import.meta.url), "utf8"));
const source = await readFile(new URL("../code/main.js", import.meta.url), "utf8");
const { poweredOptions, balancedOptions } = await import(
    `data:text/javascript;base64,${Buffer.from(source).toString("base64")}`
);

test("the presets preserve all option identifiers and every Powered default", () => {
    assert.equal(manifest.options.length, 20);
    const defaults = Object.fromEntries(manifest.options.map(option => [option.id, option.default]));
    assert.deepEqual(poweredOptions, defaults);
    assert.deepEqual(Object.keys(balancedOptions), Object.keys(poweredOptions));
    for (const option of manifest.options) {
        assert.ok(option.choices.some(choice => (choice.value ?? choice) === balancedOptions[option.id]), option.id);
    }
});
