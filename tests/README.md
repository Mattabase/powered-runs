# Regression checks

The Relay tests use simulated engine messages and require only Node.js:

    node tests/relay-regressions.mjs

The native campaign checks require a local Rogue Duelist 0.2.74 Pyodide
directory and a campaign-files.json captured from the game's native mod loader
with Powered Runs enabled. No live profiles or save files are required:

    node tests/native-regressions.cjs <pyodide-directory> <merged-campaign-files.json>

The test runner loads the current checkout's Python hooks into a separate in-memory
game, verifies card protections, Workshop sales, pending rewards, shared choice
locks, healing limits and weighted starter rewards. It can also use a merged
campaign containing other compatible mods to exercise their hooks.

Keep tests out of the installable release ZIP.
