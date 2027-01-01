"""Bonuses for owned Millennium Pieces. The pieces remain equipped."""

from functools import wraps
import re

MOD_ID = "powered-runs"
COMBOS = {
    "Pharaoh's Arsenal": ("powered_millennium_puzzle", "powered_millennium_rod"),
    "Royal Fortune": ("powered_millennium_necklace", "powered_millennium_ring"),
    "Guardian's Oath": ("powered_millennium_scales", "powered_millennium_key"),
    "Seer's Insight": ("eye", "powered_millennium_necklace"),
}
PREFIX = " · Millennium combos: "
_installed = False


def strength():
    import mod_events

    options = mod_events.options().get(MOD_ID, {})
    _, _, mode = options.get("millennium_starters", "mixed").removesuffix("_caches_off").partition("_combos_")
    return {"off": 0, "standard": 1}.get(mode, 2) if _installed else 0


def active(run):
    if run.get("challenge_level", 0) < 0 or not strength():
        return ()
    owned = set(run.get("artifacts") or ())
    return tuple(name for name, pieces in COMBOS.items() if owned.issuperset(pieces))


def fit_bonus(run):
    return strength() if "Pharaoh's Arsenal" in active(run) else 0


def label_routes(run, rewards):
    for row in rewards.values():
        if isinstance(row.get("label"), str):
            row["label"] = re.sub(r" · Millennium combos: [^.]*\.", "", row["label"])
    combos = active(run)
    route = next(iter(run.get("routes") or ()), None)
    row = rewards.get(str(route), {})
    if combos and row.get("label"):
        row["label"] += PREFIX + ", ".join(combos) + "."


def install():
    import content
    import mod_hooks
    from tag_campaign import TagCampaign
    from . import rest

    global _installed
    _installed = True
    original_setup = mod_hooks.duel_setup
    if getattr(original_setup, "_powered_combos", False):
        return
    original_ended = mod_hooks.duel_ended
    original_view = TagCampaign.view

    @wraps(original_setup)
    def setup(run, lp, enemy_lp, hand0, hand1, rng=None):
        lp, enemy_lp, hand0, hand1 = original_setup(run, lp, enemy_lp, hand0, hand1, rng)
        if hand0 < 10 and "Seer's Insight" in active(run) and (strength() == 2 or run["round"] % 3 == 0):
            hand0 += 1
        return lp, enemy_lp, hand0, hand1

    @wraps(original_ended)
    def ended(run, won, *args, **kwargs):
        result = original_ended(run, won, *args, **kwargs)
        if won:
            combos = active(run)
            if "Royal Fortune" in combos:
                run["gold"] += min(15 * strength(), max(0, content.MAX_COINS - run["gold"]))
            if "Guardian's Oath" in combos:
                run["lp"] += rest._heal(run, 600 * strength())
        return result

    @wraps(original_view)
    def view(room, seat):
        result = original_view(room, seat)
        label_routes(result["run"], result["run"].get("route_rewards") or {})
        return result

    setup._powered_combos = True
    mod_hooks.duel_setup = setup
    mod_hooks.duel_ended = ended
    TagCampaign.view = view
