"""Route previews and workshop stock for Powered Runs."""

import mod_events
import run_timeline

from . import deck_fit, tag_workshop, rival, mastery, bank, paths, rest, bargains, millennium_combos, piece_hunt, card_work, elite, mystery, settlement, pending_choices, forge_rewards, scout, path_perks, tablet, companions, duel_contracts, expedition, corruption, evolution, trials, unfusion, dashboard, native_fusion

MOD_ID = "powered-runs"
WORKSHOP_ITEM = f"{MOD_ID}:workshop"
WORKSHOP_PASS = f"{MOD_ID}:workshop_pass"
WORKSHOP_ROUTES = "powered_workshop_routes"
LABEL_SUFFIX = " · Workshop access"
SHOP_SUFFIX = " · Shop after win"


def shop_ahead(run):
    """Preview the shop following a normal encounter if the next stop allows it."""
    next_round = run["round"] + 1
    if run.get("secret_challenge") or run_timeline.is_boss(run) or next_round >= run_timeline.length(run):
        return False
    next_duel = run_timeline.duel(run, next_round) or {}
    return next_duel.get("shop", True) is not False


def on_routes(run, rng):
    """Mark one or two non-boss opponents without changing the base rewards."""
    if run.get("history_mode") != "tag":
        scout.seed([run])
        rival.routes([run], rng)
    mode = mod_events.options().get(MOD_ID, {}).get("workshop", "one")
    count = {"one": 1, "two": 2}.get(mode, 0)
    # Some game hooks redraw the same screen. Clear the old marker first.
    run.pop(WORKSHOP_ROUTES, None)
    rewards = run.get("route_rewards") or {}
    next_shop = run.get("history_mode") != "tag" and shop_ahead(run)
    for reward in rewards.values():
        if isinstance(reward.get("label"), str):
            label = reward["label"].removesuffix(LABEL_SUFFIX).removesuffix(SHOP_SUFFIX)
            reward["label"] = label + SHOP_SUFFIX if next_shop and label else label
    if run.get("history_mode") != "tag":
        paths.label_routes(run, rewards)
        rest.label_routes(run, rewards)
        millennium_combos.label_routes(run, rewards)
        tablet.label_routes(run, rewards)
        piece_hunt.preview_solo(run, rewards)
        elite.preview_solo(run, rewards)
        mystery.preview_solo(run, rewards, expanded=True, extra_events=True)
    if not count or not next_shop:
        if run.get("history_mode") != "tag":
            scout.mark([run])
            scout.label(run, rewards, persist=True)
            duel_contracts.preview([run], rewards, persist=True)
            expedition.preview(run, rewards)
        return

    eligible = [
        opponent
        for opponent in dict.fromkeys(run.get("routes") or [])
        if rewards.get(str(opponent), {}).get("label")
    ]
    # Keep at least one normal choice. Using route order leaves the game's RNG intact.
    chosen = [str(opponent) for opponent in scout.workshop_order(run, eligible)[:min(count, max(0, len(eligible) - 1))]]
    if chosen:
        run[WORKSHOP_ROUTES] = {
            "loop": run.get("loop", 0),
            "duel": int(run["round"]) + 1,
            "opponents": chosen,
        }
    for opponent in chosen:
        rewards[opponent]["label"] += LABEL_SUFFIX
    scout.mark([run], [int(opponent) for opponent in chosen])
    scout.label(run, rewards, persist=True)
    # A paid scout route is a different bonus. Supply retains its shop access.
    route = str((run.get(scout.SCOUT) or {}).get("opponent"))
    if route in chosen and (run.get(scout.SCOUT) or {}).get("level"):
        chosen.remove(route)
        rewards[route]["label"] = rewards[route]["label"].replace(LABEL_SUFFIX, "", 1)
    duel_contracts.preview([run], rewards, [int(opponent) for opponent in chosen], persist=True)
    expedition.preview(run, rewards)


def on_shop_stocked(run, items, rng):
    companions.protect_pawn_cards()
    bank.stock(items, run)
    import campaign
    path_perks.stock(campaign, run, items)
    """Only offer the workshop in a shop where the player has earned access."""
    if not (run.get("mod_vars") or {}).get(WORKSHOP_PASS):
        items[:] = [item for item in items if item.get("id") != WORKSHOP_ITEM]


def on_cards_installed(game):
    deck_fit.install(game)
    rival.install(game)
    mastery.install(game)

    tag_workshop.install()
    bank.install()
    paths.install(game)
    rest.install()
    bargains.install()
    millennium_combos.install()
    piece_hunt.install()
    card_work.enable()
    companions.protect_pawn_cards()
    elite.install(game)
    mystery.install(game, choose_rewards=True, expanded_events=True, extra_events=True)
    tablet.install()
    settlement.install()
    pending_choices.install()
    forge_rewards.install(game, choose_cards=True)
    scout.install()
    duel_contracts.install()
    expedition.install()
    corruption.install()
    evolution.install(game)
    trials.install(game)
    bank.install_terminal(game)
    native_fusion.install()
    unfusion.install()
    dashboard.install()
    path_perks.install(game)





def on_relic_allowed(run, key):
    return key not in tablet.RESULT_IDS and key not in tablet.CHOICES and key not in paths.CHOICES and key not in rest.CHOICES and key not in bargains.CHOICES and key not in card_work.CHOICES and key not in mystery.CHOICES and key not in corruption.CHOICES and key != corruption.RELIC and key not in trials.CHOICES and (key not in unfusion.CHOICES or key in native_fusion.RECIPES)
