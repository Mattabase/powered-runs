"""An optional persistent relic with a disclosed purification trial."""

from functools import wraps

from . import paths

STATE = "powered_ember_reliquary"
NAME = "Ember Reliquary"
TITLE = "Ember Reliquary · "
TAKE = "powered_corruption_take"
PURIFY = "powered_corruption_purify"
APPROVE = "powered_corruption_approve"
DECLINE = "powered_corruption_decline"
RELIC = "powered_ember_reliquary_owned"
SERVICES = (TAKE, PURIFY)
RESPONSES = (APPROVE, DECLINE)
CHOICES = SERVICES + RESPONSES


def active(run):
    return run.get(STATE)


def terms(run, key):
    state = active(run)
    if key == PURIFY:
        if state and state.get("qualified") and not state["purified"]:
            return [state["coins"], 0]
        return None
    if key == TAKE and not state and (strength := paths.strength()):
        import mod_events
        import run_timeline

        setting = mod_events.options().get("powered-runs", {}).get("tag_workshop_service", "rich")
        if "_reliquary_off" not in setting and run["round"] + 1 < run_timeline.length(run):
            return [30, 1800] if strength == 2 else [15, 1000]
    return None


def offer_title(proposal):
    coins, penalty = proposal["terms"]
    if proposal["key"] == PURIFY:
        return TITLE + f"Remove the enemy LP bonus and keep +{coins} coins per win"
    return TITLE + f"+{coins} coins per win · Opponents start with +{penalty:,} LP · Win at 4,000+ LP to unlock purification"


def accept(team, key, offered):
    if terms(team[0], key) != offered:
        raise ValueError("The Reliquary terms changed. Return to the rest stop and review them again.")
    state = active(team[0])
    if key == PURIFY:
        state = {**state, "purified": True}
    else:
        state = {"coins": offered[0], "enemy_lp": offered[1], "purified": False, "qualified": False}
    for player in team:
        player[STATE] = state.copy()


def _penalty(run):
    state = active(run)
    return state["enemy_lp"] if state and not state["purified"] else 0


def label_routes(run, rewards):
    state = active(run)
    if not state:
        return
    detail = f" · {NAME}: +{state['coins']} coins on win"
    if penalty := _penalty(run):
        detail += f", enemy +{penalty:,} LP"
        if state.get("qualified"):
            detail += ", purification ready at rest"
    for reward in rewards.values():
        label = reward.get("label")
        if isinstance(label, str) and detail not in label:
            reward["label"] += detail


def _settle(wallet, team, visit, lp):
    import content

    state = active(team[0])
    if not state or state.get("paid") == visit:
        return
    qualified = state["qualified"] or (not state["purified"] and type(lp) is int and lp >= 4000)
    state = {**state, "paid": visit, "qualified": qualified}
    gain = min(state["coins"], max(0, content.MAX_COINS - wallet["gold"]))
    wallet["gold"] += gain
    for player in team:
        player[STATE] = state.copy()
        player["last_gold"] += gain
        player["last_rewards"][NAME] = gain


def install():
    import character_progression
    import mod_hooks
    import reward_slots
    from tag_campaign import TagCampaign

    orig_setup = mod_hooks.duel_setup
    if getattr(orig_setup, "_powered_corruption", False):
        return
    orig_duel = character_progression.duel
    orig_prepare = reward_slots.prepare
    orig_finish = TagCampaign.finish

    @wraps(orig_setup)
    def setup(run, lp, enemy_lp, hand0, hand1, rng=None):
        lp, enemy_lp, hand0, hand1 = orig_setup(run, lp, enemy_lp, hand0, hand1, rng)
        return lp, min(1000000, enemy_lp + _penalty(run)), hand0, hand1

    @wraps(orig_duel)
    def duel(game, run, result, won, boss):
        if won and run.get("history_mode") != "tag" and active(run):
            run[STATE]["victory"] = [[run.get("loop", 0), run["round"]], result.get("lp")]
        return orig_duel(game, run, result, won, boss)

    @wraps(orig_prepare)
    def prepare(run, *args, **kwargs):
        victory = (active(run) or {}).pop("victory", None)
        if victory and run.get("history_mode") != "tag":
            _settle(run, [run], *victory)
        return orig_prepare(run, *args, **kwargs)

    @wraps(orig_finish)
    def finish(room, winner, lp, events, reason=0):
        qualifies = winner == 0 and room.phase == "duel" and (room.duel or {}).get("mode") != "pvp"
        visit = [room.players[0].get("loop", 0), room.shared["round"]]
        output = orig_finish(room, winner, lp, events, reason)
        if qualifies and active(room.players[0]):
            _settle(room.shared, room.players, visit, lp)
            from . import rest

            host = room.players[0]
            offer = host.get("relic_offer") or {}
            # Rest can queue inside the native finish before this wrapper
            # records the victory that qualifies the Reliquary.
            if (offer.get("title") == rest.TITLE and terms(host, PURIFY)
                    and PURIFY not in offer["options"]):
                offer["options"].append(PURIFY)
            room.sync()
        return output

    setup._powered_corruption = True
    mod_hooks.duel_setup = setup
    character_progression.duel = duel
    reward_slots.prepare = prepare
    TagCampaign.finish = finish
