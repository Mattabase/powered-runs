# Powered Runs (WIP)

Powered Runs is a work-in-progress gameplay mod for Yu-Gi-Oh! Rogue Duelist. It adds more decisions between duels and more ways to build momentum over a run, in Solo and online Tag.

## Install or update

1. Open **Mods** in Rogue Duelist.
2. Paste `https://github.com/Mattabase/powered-runs` into the GitHub link field, then select **Install from link**.
3. Review the code-mod prompt, choose which save to use if prompted, and restart the game.

You can also download the ZIP from the [latest release](https://github.com/Mattabase/powered-runs/releases/latest) and import it through **Mods**. The mod declares its GitHub repository as its update source. From **Mods**, select **Check for updates** or enable automatic updates for Powered Runs. Restart when the game prompts you.

## What it adds

- Tunable victory coins, starter rewards, character mastery, and quick starts
- Deck-fit rewards, a bank, Workshop services, and Forge, Merchant, and Rival Hunter progression paths
- Elite encounters, rival rematches, Tag relay contracts, rest stops, and curse bargains
- Millennium Pieces and combos, card upgrades and transforms, and mystery encounters with Safe or Gamble rewards

Version 0.16.0 adds **Timekeeper’s Gift**, which boosts the next duel’s opening hand, and **Alchemist’s Lab**, which transforms eligible spare cards. Tag coin rewards go to the shared wallet once.

Tested on Rogue Duelist 0.2.74 with Complete Collection 3.0.38 in online Tag. Complete Collection is a separate mod. The options in the Mods menu can be changed for your run preferences.

## Scouting and ranked paths in 0.18.0

- A route marked **Scout after a win** names two opponents for the next ordinary draft. Win the marked encounter to carry those leads forward. Later encounter rules can still make an opponent ineligible.
- Pick a **Varied** setting under **Rival rematches and elite routes** to enable different elite risks. The route shows whether the enemy gets an extra opening card or your team starts with one fewer. When both Tag seats choose a Varied elite, the host's pick sets the team's opening-hand rule.
- At Forge rank two, finish collecting your regular rewards and choose one fitting card or **Pass**. In Tag each seat chooses for its own deck. The Forge picker displays what each card has in common with your deck.
- Merchant rank two grants one free restock per shop, and rank three adds an extra fitting single to shop stock. Rival Hunter rank two can offer scouting intel, and rank three prioritizes a fitting card from the rival's deck.

## Rest Stops in 0.18.2

Choose **Upgrade a monster** or **Transform a spare card**, then use **Show another target** to compare eligible cards. Confirm the preview you want. In Tag, each player confirms or passes on their own card. Either player can cancel while their preview is open. If both pass, the rest stop stays available.

When the host selects a Curse Bargain, the game shows the exact shared coin reward and next-duel LP penalty before confirmation. After the host approves, their teammate sees the same terms and can accept or decline. The team receives the reward once after acceptance.

## Tag choices in 0.18.4

**Shared Assault** is an optional Relay setting. Both teammates attack with monsters summoned by their team, and at least one of those attacks must use a monster summoned by the other player. Win to collect the configured team bonus once.

When the host proposes a mystery gamble, the guest can take the same gamble or choose the safe reward for both players. The game settles the reward after the guest responds.

## Signature Quick Start in 0.18.5

Once a duelist unlocks Quick Start, select **Build around signature cards** under **Mastery Quick Start** to prefer up to two fitting cards the duelist already owns in the run. The mode keeps the deck legal and preserves the opening pack presentation.

## Presets and shared choices in 0.18.7

Open **Mods → Powered Runs → Options** and preview **Powered**, **Balanced**, or **Custom**. Use the game's **Save** button to apply the fields. The first preset preview remembers the current form as Custom if no Custom setup exists. Use **Remember as Custom** to replace that stored setup. Tag players need matching applied options.

An enabled Tag Bank offers its deposit when both players are ready to leave the shop. The prompt gives the total shared cost and the deposit going to your own Bank. Either teammate can decline. At the Alchemist, selling the materials pays coins and keeps both collections intact. In Tag, the guest can approve the sale or take the lower base payment.

The **Toolbox** Quick Start is an optional mastery deck. It can replace up to two duplicate card names with different owned cards of the same role while retaining the signatures and deck legality.

A full host reload resumes the last durable duel checkpoint. Rogue Duelist 0.2.74 writes the duel journal when the turn or phase changes, so actions in the current phase can need to be repeated after a reload. Relay credit is rebuilt from the journal the game replays.

## Victory rewards in 0.19.0

A paid reroll on a regular victory card uses the native price and payment rules. When deck fit, Forge, or Millennium bonuses provide a fitting reward budget, the reroll prefers a different legal support card from the defeated deck or your starter packs. Without a fitting alternative, it uses the native defeated-deck draw.

At Forge rank two, take your ordinary victory rewards first. The free Forge picker then shows up to three fitting cards with their reasons and a Pass option. It checks copy limits after any paid rerolls. In Tag, each player makes a separate Forge choice.

Both Tag players need the same enabled mod versions and options. A partner without Powered Runs sees Rogue Duelist's mod-mismatch prompt before the run starts. To play without the mod, both players can disable it and restart with the same enabled list.

## Campaign scouting and mastery choices in 0.20.1

A scouting route can name two opponents for the first ordinary draft after an upcoming boss. Win the scouting encounter and clear the boss. The boss keeps its normal route. When both announced opponents are still eligible, one can offer onward intel and the other can carry Workshop access if that service is enabled. The route labels show which consequence follows each win.

The **Choose an opening deck style per run** setting gives Quick Start duelists a choice of Standard, Signature, or Toolbox after their starting relic and Millennium choices. Tag players choose independently for their own decks. Each style uses cards already in the collection.

## Release maintenance

The source tree is directly installable when zipped. Keep `mod.json` at the root of the archive, keep its `id` as `powered-runs`, and set its `version` to match the GitHub release tag without the leading `v`. Attach one installable ZIP to the release and mark it **Latest**. The game reads the tag and ZIP from the GitHub latest-release endpoint. Keep the work-in-progress label in the title while development continues.

Powered Runs is an unofficial fan mod.

## Local checks and candidate builds

Run `node --test tests/relay-compat.test.mjs` and run `tests/test_bank_ledger.py` with Python 3.12. The optional `tests/engine_acceptance.py` takes the path to a disposable, already extracted Rogue Duelist campaign runtime with this mod enabled. It writes test saves inside that runtime. Use a dedicated fixture directory, separate from the desktop game and its saves. The repository ships only the mod and its fixtures.

Run `tools/package.py --out Powered-Runs-0.18.0.zip` with Python 3.12 to build a reproducible ZIP. The packager keeps mod files at the archive root and excludes development scripts and tests.

## Millennium Tablet in 0.21.0

At a shop after the ordinary reward choices, bind owned Millennium Items to the Tablet. The altar previews the exact permanent power before you confirm. Pass to defer to a later shop. The items remain equipped, their original effects remain active, and their existing automatic pair combos still follow your combo setting.

- Freeform is the default. Start with any two different owned Items, then bind one new Item at a time. The order matters. For example, opening with Puzzle + Rod pays 28 coins on wins. Starting with Necklace + Key pays 20. Adding Scales next grants 420 LP recovery on wins, while adding Eye at that step grants 600. Subsequent steps add an opening card, enemy starting LP reduction, boss-victory healing and the seven-Item capstone.
- Fixed Tablet is available under Millennium settings with Powerful or Standard combos. Make Arsenal (Puzzle + Rod), Fortune (Necklace + Ring) and Guardian (Scales + Key) in any order. Merge Arsenal and Fortune into Royal Crown, join Crown and Guardian into Sanctuary, then bind Eye. Each recipe adds its own named power. The seven-Item capstone grants an extra lead opening card, up to 900 additional starting LP and up to 700 less enemy starting LP.
- The first proposed recipe fixes the mode for that run. In online Tag, the host proposes and the guest confirms or defers the exact recipe. Both seats can see the team Tablet and its benefits. Currency and healing settle for the shared team, and extra opening cards go to the lead duelist.
- Powerful caches mark an optional Millennium lead on ordinary drafts while pieces are missing and another duel remains. Standard keeps boss caches. Existing no-cache selections still disable both acquisition sources. Completing the Tablet depends on route choices and your starter setting.
