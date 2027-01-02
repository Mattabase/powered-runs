"""Rival routes, their stronger rematches and a one-card victory pick."""

from collections import Counter
from functools import wraps
from random import Random
from . import paths

MOD_ID = "powered-runs"
MARK = "powered_rival_route"
ACTIVE = "powered_rival_duel"
BEATEN = "powered_rival_wins"
PRIZE = "powered_rival_card"


def route_mode():
    import mod_events

    value = mod_events.options().get(MOD_ID, {}).get("rival_rematches", "on")
    return value.partition("_scout_")[0]


def settings():
    import mod_events

    options = mod_events.options().get(MOD_ID, {})
    return {
        "enabled": route_mode().split("_elites_", 1)[0] != "off",
        "lp": {"0": 0, "1000": 1000, "2000": 2000}.get(options.get("rival_lp", "1000"), 1000),
        "choices": {"3": 3, "6": 6, "all": None}.get(options.get("rival_cards", "6"), 6),
    }


def _loop(run):
    return run.get("loop", 0)


def _candidates(run, players):
    import content
    import mod_hooks

    candidates = set.intersection(*(set(seat.get("defeated_opponents", ())) for seat in players))
    candidates -= {seat["character"] for seat in players}
    candidates -= {
        opponent for seat in players
        for opponent in seat.get(BEATEN, {}).get(str(_loop(run)), ())
    }
    candidates -= {
        (seat.get("next_boss") or {}).get("opponent") for seat in players
    }
    eligible = content.eligible_opponents(content.deck_round(run), _loop(run))
    return sorted(candidates.intersection(mod_hooks.opponent_filter(run, eligible, False)))


def routes(players, rng, shared=None):
    import mod_hooks
    import mod_modes
    import run_timeline
    import content

    for run in players:
        run.pop(MARK, None)
    lead = players[0]
    config = settings()
    route_ids = lead.get("routes") or []
    if (
        not config["enabled"] or lead["round"] == 0 or len(route_ids) <= len(players)
        or run_timeline.is_boss(lead) or mod_modes.fixed_order(lead)
        or (mod_hooks.route_screen(lead, False).get("fill") is False)
        or any(content.CHARACTERS[run["character"]].get("engine_deck") for run in players)
    ):
        return

    eligible = [opponent for opponent in _candidates(lead, players) if opponent not in route_ids]
    replaceable = [
        opponent for opponent in reversed(route_ids)
        if opponent not in (lead.get("fallen_routes") or ())
        and opponent not in (lead.get("powered_scouted_opponents") or ())
        and opponent != lead.get("opponent")
    ]
    if not eligible or not replaceable:
        return

    hunter = paths.rank(lead, "rival")
    if hunter:
        config["lp"] += 500 * hunter
        if config["choices"] is not None:
            config["choices"] += hunter * (2 if paths.strength() == 2 else 1)

    rival = rng.choice(eligible)
    old = replaceable[0]
    penalty = f" · +{config['lp']:,} enemy LP" if config["lp"] else ""
    bonus = f" · Hunter: +{(15 if paths.strength() == 2 else 10) * hunter} coins" if hunter else ""
    badge = f" · Rival rematch{penalty} · Pick a card from their deck on a win{bonus}"
    marker = dict(config, opponent=rival, round=lead["round"], loop=_loop(lead))
    for run in players:
        run["routes"] = [rival if opponent == old else opponent for opponent in run["routes"]]
        reward = run["route_rewards"].pop(str(old))
        reward["label"] += badge
        reward["powered_rival_label"] = badge
        run["route_rewards"][str(rival)] = reward
        run.get("route_curses", {}).pop(str(old), None)
        revealed = [opponent for opponent in run.get("revealed_opponents", ()) if opponent != old]
        run["revealed_opponents"] = [*revealed, rival]
        run[MARK] = dict(marker)
    if shared is not None:
        shared["revealed_opponents"] = [*shared.get("revealed_opponents", ()), rival]
        shared.get("route_curses", {}).pop(str(old), None)


def _mark_duel(run):
    mark = run.get(MARK) or {}
    if (
        mark.get("opponent") == run.get("opponent")
        and mark.get("round") == run.get("round")
        and mark.get("loop") == _loop(run)
    ):
        run[ACTIVE] = dict(mark)
        return mark["lp"]
    run.pop(ACTIVE, None)
    return 0


def _choices(game, run, source, count):
    import approved_relics
    import custom_cards
    import random_cards

    owned = Counter(game.limit_identity(card) for card in run["pool"] if card in game.BY_ID)
    candidates = {}
    for card in dict.fromkeys(source):
        if card not in game.BY_ID or card in custom_cards.IDS or random_cards.is_random(card):
            continue
        if game.BY_ID[card].get("data", {}).get("type", 0) & 0x4000:
            continue
        identity = game.limit_identity(card)
        limit = approved_relics.card_limit(run, card)
        if limit is None or owned[identity] < limit:
            candidates.setdefault(identity, card)
    available = list(candidates.values())
    if count is not None and len(available) > count:
        shown = Random(f"powered-rival:{run['duel']['id']}").sample(available, count)
    else:
        shown = available

    def entry(card):
        extra = game.is_extra(card)
        return {
            "id": f"powered-rival-{card}",
            "name": "Rival prize · " + game.BY_ID[card]["name"],
            "sprite": f"cards/{card}.jpg",
            "main": [] if extra else [card],
            "extra": [card] if extra else [],
            PRIZE: card,
        }

    return [entry(card) for card in available], [entry(card) for card in shown]


def install(game):
    import mod_hooks
    import reward_slots
    import shop_rewards

    original_prepare = reward_slots.prepare
    if getattr(original_prepare, "_powered_rival", False):
        return
    original_setup = mod_hooks.duel_setup
    original_take = reward_slots.take_deck
    original_ended = mod_hooks.duel_ended
    original_normalize = shop_rewards.normalize_reward

    @wraps(original_setup)
    def setup(run, lp, enemy_lp, hand0, hand1, rng=None):
        lp, enemy_lp, hand0, hand1 = original_setup(run, lp, enemy_lp, hand0, hand1, rng)
        return lp, min(1000000, enemy_lp + _mark_duel(run)), hand0, hand1

    @wraps(original_prepare)
    def prepare(run, source, start):
        original_prepare(run, source, start)
        active = run.get(ACTIVE)
        if not active or not source:
            return
        available, shown = _choices(game, run, source, active["choices"])
        if shown:
            run["reward_slots"] = {
                "kind": "deck", "duel": run["duel"]["id"], "source": available,
                "choices": shown, "pending": True, "powered_rival": True,
            }

    @wraps(original_take)
    def take(run, chosen):
        card = chosen.get(PRIZE)
        if card is None or not (run.get("reward_slots") or {}).get("powered_rival"):
            return original_take(run, chosen)
        run["pool"].append(card)
        run.setdefault("last_reward_cards", []).append(card)
        run["last_reward_card"] = card

    @wraps(original_ended)
    def ended(run, won, *args, **kwargs):
        outcome = original_ended(run, won, *args, **kwargs)
        active = run.get(ACTIVE)
        if active and won:
            beaten = run.setdefault(BEATEN, {}).setdefault(str(active["loop"]), [])
            if active["opponent"] not in beaten:
                beaten.append(active["opponent"])
        return outcome

    @wraps(original_normalize)
    def normalize(reward):
        result = original_normalize(reward)
        badge = result.get("powered_rival_label")
        if badge and not result["label"].endswith(badge):
            result["label"] += badge
        return result

    prepare._powered_rival = True
    mod_hooks.duel_setup = setup
    reward_slots.prepare = prepare
    reward_slots.take_deck = take
    mod_hooks.duel_ended = ended
    shop_rewards.normalize_reward = normalize
