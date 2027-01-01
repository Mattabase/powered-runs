"""Earn a fitting card at Forge rank two and temper a monster at rank three."""

from functools import wraps

from . import card_work, deck_fit, paths, rival


def install(game):
    import relic_affinity
    import reward_slots
    import run_timeline

    original = reward_slots.prepare
    if getattr(original, "_powered_forge_rank", False):
        return

    @wraps(original)
    def prepare(run, source, start):
        original(run, source, start)
        run.pop("powered_last_forge_reward", None)
        rank = paths.rank(run, "forge")
        offer = run.get("reward_slots") or {}
        if rank < 2:
            return
        notes = {}
        # The rival prize keeps its native card picker. The Forge does its
        # independent bonus on ordinary card-slot offers.
        if offer.get("kind") != "deck":
            _, owned, candidates = deck_fit._ranked_cards(run, source, len(run["pool"]), game)
            ranked = sorted(candidates, key=lambda item: (-item[0], owned[item[2]]))
            eligible, _ = rival._choices(game, run, (item[1] for item in ranked), None)
            if eligible:
                card = eligible[0][rival.PRIZE]
                offer["indices"].append(len(run["pool"]))
                run["pool"].append(card)
                run["last_reward_cards"].append(card)
                run["last_reward_card"] = run["last_reward_cards"][0]
                notes["card"] = card
        duel = run.get("duel") or {}
        round_index = duel.get("round", run["round"] - 1)
        if rank == 3 and round_index >= 0 and run_timeline.is_boss(run, round_index):
            partner = relic_affinity.TAG_PARTNER or {}
            plan = card_work.plan(run, card_work.UPGRADE, game, partner.get(card_work.UPGRADES, ()))
            if plan:
                card_work.apply(run, card_work.UPGRADE, plan)
                notes["upgrade"] = {"card": plan["from"], "atk": plan["atk"], "def": plan["def"]}
        if notes:
            run["powered_last_forge_reward"] = notes

    prepare._powered_forge_rank = True
    reward_slots.prepare = prepare
