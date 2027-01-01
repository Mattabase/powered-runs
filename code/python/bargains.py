"""Optional pre-boss bargains with a shared payout and a one-duel penalty."""

from functools import wraps
import re

from . import paths

STATE = "powered_curse_bargain"
BLOOD = "powered_bargain_blood"
RIVAL = "powered_bargain_rival"
CHOICES = (BLOOD, RIVAL)
AGREE = "powered_bargain_agree"
DECLINE = "powered_bargain_decline"
RESPONSES = (AGREE, DECLINE)
PREVIEW = "Tag curse bargain"
TERMS = {
    1: {BLOOD: (60, 1000, 0), RIVAL: (80, 0, 1800)},
    2: {BLOOD: (90, 1500, 0), RIVAL: (120, 0, 2500)},
}
_installed = False


def _strength():
    import mod_events

    pace = mod_events.options().get(paths.MOD_ID, {}).get("mastery_pace", "generous")
    return 0 if not _installed or pace.endswith("_no_bargains") else paths.strength()


def offers(run):
    import content

    return [
        key for key, (coins, _, _) in TERMS.get(_strength(), {}).items()
        if run["gold"] + coins <= content.MAX_COINS
    ] if not run.get(STATE) else []


def _due(run):
    return [run.get("loop", 0), run["round"]]


def terms(key):
    return TERMS.get(_strength(), {}).get(key)


def offer_title(proposal):
    coins, player_lp, enemy_lp = proposal["terms"]
    penalty = f"team starts with {player_lp:,} fewer LP" if player_lp else f"enemy starts with {enemy_lp:,} extra LP"
    return f"{PREVIEW} · +{coins} team coins · Next duel: {penalty}"


def accept(team, key):
    import content

    strength = _strength()
    if not strength or key not in CHOICES:
        raise ValueError("This curse bargain is unavailable.")
    leader = team[0]
    if leader.get(STATE):
        raise ValueError("A curse bargain is already active.")
    reward, player_lp, enemy_lp = TERMS[strength][key]
    if leader["gold"] + reward > content.MAX_COINS:
        raise ValueError("Spend some coins before taking this bargain.")
    contract = {"key": key, "coins": reward, "player_lp": player_lp, "enemy_lp": enemy_lp, "due": _due(leader)}
    gold = leader["gold"] + reward
    for player in team:
        player["gold"] = gold
        player[STATE] = dict(contract)
    return reward


def label_routes(run, rewards):
    contract = run.get(STATE)
    for row in rewards.values():
        if not isinstance(row.get("label"), str):
            continue
        label = re.sub(r" · Bargain: (?:lose [0-9,]+ starting LP|enemy gains [0-9,]+ LP)", "", row["label"])
        if contract and contract["due"] == _due(run):
            if contract["player_lp"]:
                label += f" · Bargain: lose {contract['player_lp']:,} starting LP"
            else:
                label += f" · Bargain: enemy gains {contract['enemy_lp']:,} LP"
        row["label"] = label


def install():
    import mod_hooks

    global _installed
    _installed = True
    original_setup = mod_hooks.duel_setup
    if getattr(original_setup, "_powered_bargains", False):
        return
    original_ended = mod_hooks.duel_ended

    @wraps(original_setup)
    def setup(run, lp, enemy_lp, hand0, hand1, rng=None):
        lp, enemy_lp, hand0, hand1 = original_setup(run, lp, enemy_lp, hand0, hand1, rng)
        contract = run.get(STATE)
        if contract and contract["due"] == _due(run):
            lp = max(1, lp - contract["player_lp"])
            enemy_lp = min(1000000, enemy_lp + contract["enemy_lp"])
        return lp, enemy_lp, hand0, hand1

    @wraps(original_ended)
    def ended(run, *args, **kwargs):
        result = original_ended(run, *args, **kwargs)
        contract = run.get(STATE)
        if contract and contract["due"] == _due(run):
            run.pop(STATE)
        return result

    setup._powered_bargains = True
    mod_hooks.duel_setup = setup
    mod_hooks.duel_ended = ended
