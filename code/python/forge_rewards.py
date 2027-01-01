"""Earn a fitting card at Forge rank two and temper a monster at rank three."""

from functools import wraps

from . import card_work, deck_fit, paths, rival


PENDING = "powered_forge_choices"
CHOICE = "powered_forge_pick"
SKIP = "powered-forge-pass"


def install(game, choose_cards=False):
    import relic_affinity
    import reward_slots
    import run_timeline
    from tag_campaign import TagCampaign

    original = reward_slots.prepare
    if getattr(original, "_powered_forge_rank", False):
        return
    original_accept = reward_slots.accept
    original_take = reward_slots.take_deck
    original_settle = reward_slots.settle
    original_reroll = reward_slots.reroll
    original_waiting = TagCampaign.reward_waiting

    @wraps(original)
    def prepare(run, source, start):
        original(run, source, start)
        run.pop("powered_last_forge_reward", None)
        run.pop(PENDING, None)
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
            if eligible and choose_cards:
                run[PENDING] = eligible
            elif eligible:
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

    def open_pick(run):
        queued = run.pop(PENDING, None)
        if queued:
            # An ordinary paid reroll can fill a copy limit before this picker opens.
            eligible, _ = rival._choices(game, run, (entry[rival.PRIZE] for entry in queued), None)
            for entry in eligible[:3]:
                card = entry[rival.PRIZE]
                entry["name"] = "Forge choice · " + game.BY_ID[card]["name"] + " · " + deck_fit.fit_reason(run, card, game)
            option = {"id": SKIP, "name": "Forge choice · Pass", "sprite": "card-back.jpg",
                      "main": [], "extra": []}
            choices = [*eligible[:3], option]
            run["reward_slots"] = {
                "kind": "deck", "duel": run["duel"]["id"], "source": choices,
                "choices": choices, "pending": True, CHOICE: True,
            }

    @wraps(original_accept)
    def accept(run, *args, **kwargs):
        result = original_accept(run, *args, **kwargs)
        open_pick(run)
        return result

    @wraps(original_take)
    def take(run, choice):
        if not (run.get("reward_slots") or {}).get(CHOICE):
            return original_take(run, choice)
        if choice["id"] == SKIP:
            return
        card = choice[rival.PRIZE]
        eligible, _ = rival._choices(game, run, [card], None)
        if not eligible:
            raise ValueError("This Forge card is no longer eligible. Pick another card or pass.")
        run["pool"].append(card)
        run.setdefault("last_reward_cards", []).append(card)
        run["last_reward_card"] = card
        run.setdefault("powered_last_forge_reward", {})["card"] = card

    @wraps(original_settle)
    def settle(run):
        offer = run.get("reward_slots") or {}
        if run.get(PENDING) or (offer.get(CHOICE) and offer.get("pending")):
            raise ValueError("Choose or pass on your Forge reward before dueling.")
        return original_settle(run)

    @wraps(original_reroll)
    def reroll(run, slot, *args, **kwargs):
        if (run.get("reward_slots") or {}).get(CHOICE):
            raise ValueError("The Forge choices are free. Pick a card or pass.")
        return original_reroll(run, slot, *args, **kwargs)

    @wraps(original_waiting)
    def waiting(room, seat):
        return original_waiting(room, seat) or bool(room.players[seat].get(PENDING))

    prepare._powered_forge_rank = True
    reward_slots.prepare = prepare
    if choose_cards:
        reward_slots.accept = accept
        reward_slots.take_deck = take
        reward_slots.settle = settle
        reward_slots.reroll = reroll
        TagCampaign.reward_waiting = waiting
