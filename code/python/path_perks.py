"""Merchant stock and rerolls, plus dedicated Rival Hunter prize choices."""

from functools import wraps

from . import companions, deck_fit, elite, paths, rival

REROLL_USED = "powered_merchant_reroll"


def stock(game, run, items):
    import custom_cards
    import random_cards
    import unlocks

    if paths.rank(run, "merchant") < 3 or random_cards.has_pool(run):
        return
    if any(item.get("shop_upgrade_bonus") == "specialist" for item in items):
        return
    sold = {game.limit_identity(card) for item in items if item.get("kind") == "single"
            for card in (item.get("bundle") or (item.get("id"),)) if card in game.BY_ID}
    _, owned, candidates = deck_fit._ranked_cards(run, (), len(run["pool"]), game)
    ranked = sorted(candidates, key=lambda row: (-row[0], owned[row[2]], row[1]))
    for _, card, identity, _ in ranked:
        if (identity not in sold and card not in custom_cards.IDS and not random_cards.is_random(card)
                and unlocks.card_allowed(game.BY_ID[card])):
            price = companions.single_price(run, 12 if paths.strength() == 2 else 16)
            items.append({"kind": "single", "id": card, "price": price, "sold": False})
            return


def install(game):
    import approved_relics
    import relics_dec25
    import reward_slots
    from tag_campaign import TagCampaign

    original_free = relics_dec25.free_reroll
    if getattr(original_free, "_powered_merchant", False):
        return
    original_used = relics_dec25.use_free_reroll
    original_reroll = TagCampaign.reroll_together
    original_reward = reward_slots.prepare

    def available(run):
        return (paths.rank(run, "merchant") >= 2 and not approved_relics.restock_free_left(run)
                and run.get(REROLL_USED) != elite._visit(run))

    @wraps(original_free)
    def free(run):
        return original_free(run) or available(run)

    @wraps(original_used)
    def used(run):
        if original_free(run):
            original_used(run)
        elif available(run):
            run[REROLL_USED] = elite._visit(run)

    @wraps(original_reroll)
    def reroll(room):
        outcome = original_reroll(room)
        if REROLL_USED in room.players[0]:
            room.players[1][REROLL_USED] = room.players[0][REROLL_USED][:]
        return outcome

    @wraps(original_reward)
    def prepare(run, source, start):
        outcome = original_reward(run, source, start)
        offer = run.get("reward_slots") or {}
        if paths.rank(run, "rival") != 3 or not offer.get("powered_rival"):
            return outcome
        pool = offer.get("source", ())
        fit, _, _ = deck_fit._ranked_cards(run, (), len(run["pool"]), game)
        scored = [entry for entry in sorted(pool, key=lambda entry: -fit(entry[rival.PRIZE]))
                  if fit(entry[rival.PRIZE]) > 0]
        if scored:
            best = scored[0]
            choices = offer["choices"]
            known = {entry["id"] for entry in choices}
            if best["id"] not in known:
                choices[-1] = best
            for entry in choices:
                if entry["id"] == best["id"]:
                    reason = deck_fit.fit_reason(run, entry[rival.PRIZE], game)
                    if not entry["name"].endswith(" · " + reason):
                        entry["name"] += " · " + reason
                    break
        return outcome

    free._powered_merchant = True
    relics_dec25.free_reroll = free
    relics_dec25.use_free_reroll = used
    TagCampaign.reroll_together = reroll
    reward_slots.prepare = prepare
