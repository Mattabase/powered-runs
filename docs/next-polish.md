# Next development milestones

1. **Run dashboard.** Add a read-only view from the native run controls. Show personal and team relics, exact active effects, Tablet progress and proposals, current expedition and contracts, Bank balances and upcoming conditional rewards. Reuse saved state and distinguish confirmed effects from previews. Check Solo, both Tag seats, a pending proposal and rejoin.
2. **Unified post-win rewards.** Keep one itemized coin receipt per duel and list the choices still open for the current seat. Keep native reward pickers and allow the coin breakdown to be reopened. Check Forge pick and pass, ordinary and next-distinct victories, simultaneous offers, disconnect and replay.
3. **Deck explanations.** Show why a card fits, how many opening plays the deck has, and how many tribute monsters it carries. Read the actual selected deck and its enabled card rules. No automated edits.
4. **Tag readiness.** Show which teammate is choosing and distinguish shared from personal rewards. Keep both approvals for shared trade-offs. Check different seat decisions, veto, and rejoin.
5. **Run recap.** Show coins earned and transferred, card upgrades, fused relics, challenge results and mastery gained after a win or loss. Use settled receipts, including capped rewards.

The Ember Reliquary and post-boss deck evolution have native engine coverage on separate branches. They still need released-build-level client coverage. Campaign Trials remains in development.

Possible later additions include short themed Draft Gauntlets and a per-character journal of won duels and unlocked starting sidegrades.

## Shop unfusion

Add **Unfuse relic** to the shop, with an exact material/result preview and a separate confirmation. For the Millennium Tablet, undo only the final freeform stage or a dependency leaf in the fixed recipe graph. Keep the original Pieces and prior settled receipts. Remove the released Seal and only its active power. Tag requires both approvals for the same proposal.

For native or companion fusions, support recipes only where the fusion transaction identifies the consumed copies, owners and relevant state. Older or ambiguous results are unavailable with a reason. Re-fusion must be deliberate and must preserve material counts and charges. Verify cancel, approval, replay and reload on isolated Solo and Tag saves before enabling each recipe family.

The current native fusion event carries only the fused relic ID and a list of consumed piece IDs. It is used for the shop animation and does not preserve previous charge or owner state. The Tablet implementation can reverse its own validated records. Native and companion reversal needs a provenance capture point before consumption and an explicit fusion guard before any recipe is enabled.

## Audited native recipe reversal

The shop supports newly recorded outcomes for Chaos Orb, Amazoness Village, Relic Atlas Citadel Network, and Tag Teamwork Coordinated Assault. These exact recipe shapes have stateless materials at the shop boundary. Receipts carry copy identifiers and explicit team or Solo ownership. A Tag receipt also records the seat that triggered the fusion. Complete Collection's manual Fuse decision remains the normal way to create its first fusion. Releasing its materials marks that recipe deferred. The shop confirmation can later re-fuse the same copies without replaying acquisition payouts.

An existing result with missing provenance, a reacquired input that would produce duplicate ownership, an unsupported effect state, or a nested recipe remains unavailable. An unrelated recipe can still fuse while recorded materials stay separated.
