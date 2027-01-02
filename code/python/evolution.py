"""An optional post-boss specialization for a monster in the active deck."""

from functools import wraps

from . import card_work, deck_fit

PENDING = "powered_evolution_pending"
CHOICE = "powered_evolution_pick"
STRIKE = "powered-evolution-strike"
WARD = "powered-evolution-ward"
PASS = "powered-evolution-pass"


def _choices(run, game):
    import relic_affinity

    partner = relic_affinity.TAG_PARTNER or {}
    available = list(card_work.targets(run, card_work.UPGRADE, game, partner.get(card_work.UPGRADES, ())))
    if not available:
        return []
    strength = card_work.strength()
    result = []
    used = set()
    for key, title, stat, stats in (
        (STRIKE, "Vanguard", "attack", (500, 100)),
        (WARD, "Bulwark", "defense", (150, 650)),
    ):
        candidates = [target for target in available if target["from"] not in used] or available
        target = max(candidates, key=lambda row: (int(game.BY_ID[row["from"]]["data"].get(stat) or 0)))
        code = target["from"]
        card = game.BY_ID[code]
        atk, defense = tuple(value if strength == 2 else value // 2 for value in stats)
        reason = deck_fit.fit_reason(run, code, game)
        result.append({
            "id": key, "name": f"{title} · {card['name']} · +{atk} ATK / +{defense} DEF · {reason}",
            "sprite": "card-back.jpg", "main": [code], "extra": [],
            "plan": {**target, "atk": atk, "def": defense},
        })
        used.add(code)
    return [*result, {"id": PASS, "name": "Keep deck unchanged", "sprite": "card-back.jpg", "main": [], "extra": []}]


def install(game):
    import relic_affinity
    import reward_slots
    import run_timeline
    from tag_campaign import TagCampaign

    orig_prepare = reward_slots.prepare
    if getattr(orig_prepare, "_powered_evolution", False):
        return
    orig_accept = reward_slots.accept
    orig_take = reward_slots.take_deck
    orig_settle = reward_slots.settle
    orig_reroll = reward_slots.reroll
    orig_wait = TagCampaign.reward_waiting

    @wraps(orig_prepare)
    def prepare(run, source, start):
        orig_prepare(run, source, start)
        duel = run.get("duel") or {}
        finished = duel.get("round", run["round"] - 1)
        run.pop(PENDING, None)
        if (duel.get("id") and not run.get("secret_challenge") and run.get("challenge_level", 0) >= 0
                and 0 <= finished < run_timeline.length(run) - 1 and run_timeline.is_boss(run, finished)
                and _choices(run, game)):
            run[PENDING] = {"duel": duel["id"]}

    @wraps(orig_accept)
    def accept(run, *args, **kwargs):
        result = orig_accept(run, *args, **kwargs)
        if (run.get("reward_slots") or {}).get("pending"):
            return result
        pending = run.pop(PENDING, None)
        if pending and pending["duel"] == (run.get("duel") or {}).get("id"):
            choices = _choices(run, game)
            if choices:
                run["reward_slots"] = {"kind": "deck", "duel": pending["duel"], "source": choices,
                                       "choices": choices, "pending": True, CHOICE: True}
        return result

    @wraps(orig_take)
    def take(run, picked):
        if not (run.get("reward_slots") or {}).get(CHOICE):
            return orig_take(run, picked)
        if picked["id"] == PASS:
            return None
        plan = picked["plan"]
        partner = relic_affinity.TAG_PARTNER or {}
        valid = card_work.targets(run, card_work.UPGRADE, game, partner.get(card_work.UPGRADES, ()))
        if not any(row["from"] == plan["from"] for row in valid):
            raise ValueError("This monster is no longer eligible for evolution. Choose another option or pass.")
        card_work.apply(run, card_work.UPGRADE, plan)
        return None

    @wraps(orig_settle)
    def settle(run):
        offer = run.get("reward_slots") or {}
        if run.get(PENDING) or (offer.get("pending") and offer.get(CHOICE)):
            raise ValueError("Choose a deck evolution or pass before the next duel.")
        return orig_settle(run)

    @wraps(orig_reroll)
    def reroll(run, *args, **kwargs):
        if (run.get("reward_slots") or {}).get(CHOICE):
            raise ValueError("Deck evolution is free. Pick a specialization or pass.")
        return orig_reroll(run, *args, **kwargs)

    @wraps(orig_wait)
    def waiting(room, seat):
        return orig_wait(room, seat) or bool(room.players[seat].get(PENDING))

    prepare._powered_evolution = True
    reward_slots.prepare = prepare
    reward_slots.accept = accept
    reward_slots.take_deck = take
    reward_slots.settle = settle
    reward_slots.reroll = reroll
    TagCampaign.reward_waiting = waiting
