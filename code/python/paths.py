"""Run paths, chosen through the campaign's persisted starter choice flow."""

from functools import wraps
import re

MOD_ID = "powered-runs"
STATE = "powered_path"
PENDING = "powered_path_pending"
TITLE = "Choose a progression path"
UPGRADE_TITLE = "Upgrade or switch your progression path"
LABEL = " · Path: "
FORGE_PERK = {
    2: " · Forge: bonus fitting card on normal rewards",
    3: " · Forge: bonus fitting card and monster tempering on boss wins",
}
CHOICES = {
    "powered_path_forge": "forge",
    "powered_path_merchant": "merchant",
    "powered_path_rival": "rival",
}


def strength():
    import mod_events

    options = mod_events.options().get(MOD_ID, {})
    _, _, setting = options.get("mastery_pace", "generous").removesuffix("_no_bargains").partition("_paths_")
    return {"off": 0, "standard": 1}.get(setting, 2)


def rank(run, path):
    state = run.get(STATE) or {}
    return state.get("rank", 0) if state.get("key") == path and strength() else 0


def merchant_interest(run):
    level = rank(run, "merchant")
    return (5 if strength() == 2 else 3) * level


def label_routes(run, rewards):
    for row in rewards.values():
        if isinstance(row.get("label"), str):
            label = re.sub(r" · Path: (?:Forge|Merchant|Rival Hunter) [1-3]", "", row["label"])
            for perk in FORGE_PERK.values():
                label = label.replace(perk, "")
            row["label"] = label
    state = run.get(STATE) or {}
    route = next(iter(run.get("routes") or ()), None)
    row = rewards.get(str(route), {})
    if state and strength() and row.get("label"):
        name = {"forge": "Forge", "merchant": "Merchant", "rival": "Rival Hunter"}[state["key"]]
        row["label"] += f"{LABEL}{name} {state['rank']}"
        if state["key"] == "forge":
            row["label"] += FORGE_PERK.get(state["rank"], "")


def _queue(run):
    if not run.get(PENDING) or run.get("relic_offer"):
        return
    run["relic_offer"] = {
        "title": UPGRADE_TITLE if run.get(STATE) else TITLE,
        "options": list(CHOICES),
        "rerolls_left": 0,
    }
    run["relic_picks"] = 1


def _clear(run):
    run.pop(PENDING, None)
    if (run.get("relic_offer") or {}).get("title") in (TITLE, UPGRADE_TITLE):
        run["relic_offer"] = None
        run["relic_picks"] = 0


def require_idle_trade(room):
    if room.trade["status"] != "idle":
        raise ValueError("Finish the card trade before continuing.")


def install(game):
    import choice_relics
    import content
    import mod_hooks
    import random_cards
    import run_timeline
    from tag_campaign import TagCampaign

    original_start = mod_hooks.run_started
    if getattr(original_start, "_powered_paths", False):
        return
    original_choose = choice_relics.choose_relic
    original_ended = mod_hooks.duel_ended
    original_tag_action = TagCampaign.apply
    original_tag_finish = TagCampaign.finish
    original_tag_init = TagCampaign.__init__
    original_random_relic = random_cards.relic_allowed

    @wraps(original_random_relic)
    def random_relic(run, key):
        return key not in CHOICES and original_random_relic(run, key)

    @wraps(original_start)
    def start(run, rng=None):
        original_start(run, rng)
        if strength() and run.get("challenge_level", 0) >= 0:
            run[PENDING] = True
            _queue(run)

    @wraps(original_choose)
    def choose(run, key, *args, **kwargs):
        if key not in CHOICES:
            picked = original_choose(run, key, *args, **kwargs)
            _queue(run)
            return picked
        offer = run.get("relic_offer") or {}
        if not run.get(PENDING) or key not in offer.get("options", ()) or offer.get("title") not in (TITLE, UPGRADE_TITLE):
            raise ValueError("That progression path is no longer on offer.")
        previous = run.get(STATE) or {}
        path = CHOICES[key]
        run[STATE] = {
            "key": path,
            "rank": min(3, previous.get("rank", 0) + 1) if previous.get("key") == path else 1,
        }
        _clear(run)
        if run.get("history_mode") != "tag":
            label_routes(run, run.get("route_rewards") or {})
        return key

    @wraps(original_ended)
    def ended(run, won, boss, *args, **kwargs):
        result = original_ended(run, won, boss, *args, **kwargs)
        if won:
            if run.get("history_mode") != "tag":
                bonus = (10 if strength() == 2 else 5) * rank(run, "merchant")
                if run.get("powered_rival_duel"):
                    bonus += (15 if strength() == 2 else 10) * rank(run, "rival")
                run["gold"] += min(bonus, max(0, content.MAX_COINS - run["gold"]))
            if (
                boss and strength() and run.get("challenge_level", 0) >= 0
                and run["round"] + 1 < run_timeline.length(run) and not run.get("secret_challenge")
            ):
                run[PENDING] = True
                _queue(run)
        return result

    @wraps(original_tag_action)
    def tag_action(room, seat, action, value):
        if action != "relic-pick" or not isinstance(value, str) or value not in CHOICES:
            return original_tag_action(room, seat, action, value)
        if room.phase not in ("draft", "shop"):
            raise ValueError("Choose a progression path before the next duel.")
        require_idle_trade(room)
        run = room.players[seat]
        choose(run, value)
        other = room.players[1 - seat]
        other[STATE] = dict(run[STATE])
        _clear(other)
        room.sync()
        room.try_leave()

    @wraps(original_tag_init)
    def tag_init(room, *args, **kwargs):
        original_tag_init(room, *args, **kwargs)
        # The host confirms the team choice, so there is only one blocking dialog.
        _clear(room.players[1])

    @wraps(original_tag_finish)
    def tag_finish(room, winner, lp, events, reason=0):
        hunter = rank(room.players[0], "rival")
        paid_win = winner == 0 and (room.duel or {}).get("mode") != "pvp"
        bonus = 0
        if paid_win:
            bonus = (10 if strength() == 2 else 5) * rank(room.players[0], "merchant")
            if hunter and any(run.get("powered_rival_duel") for run in room.players):
                bonus += (15 if strength() == 2 else 10) * hunter
        result = original_tag_finish(room, winner, lp, events, reason)
        _clear(room.players[1])
        if bonus:
            gained = min(bonus, max(0, content.MAX_COINS - room.shared["gold"]))
            room.shared["gold"] += gained
            for run in room.players:
                run["last_gold"] += gained
                run.setdefault("last_rewards", {})["Progression path"] = gained
                run.setdefault("last_reward_notes", {})["powered_path_coins"] = gained
            room.sync()
        return result

    start._powered_paths = True
    mod_hooks.run_started = start
    choice_relics.choose_relic = choose
    mod_hooks.duel_ended = ended
    TagCampaign.apply = tag_action
    TagCampaign.finish = tag_finish
    TagCampaign.__init__ = tag_init
    random_cards.relic_allowed = random_relic
