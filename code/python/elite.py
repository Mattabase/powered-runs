"""Optional elite opponents in solo and Tag."""
from functools import wraps

from . import piece_hunt, rival, tag_workshop

MARK = "powered_elite_route"
ACTIVE = "powered_elite_duel"
TEAM = "powered_elite_team"


def _visit(run):
    return [run.get("loop", 0), run["round"]]


def _mark(run, rewards, workshop=(), count=1):
    import content
    import mod_events
    import mod_modes
    import run_timeline

    from . import scout

    run.pop(MARK, None)
    mode = mod_events.options().get("powered-runs", {}).get("rival_rematches", "on")
    varied = mode.endswith("_elites_varied")
    routes = run.get("routes") or ()
    if (
        mode.endswith("_elites_off") or len(routes) < 2 or run_timeline.is_boss(run)
        or run.get("challenge_level", 0) < 0 or run.get("secret_challenge")
        or mod_modes.fixed_order(run) or content.CHARACTERS[run["character"]].get("engine_deck")
    ):
        return
    reserved = {
        (run.get(rival.MARK) or {}).get("opponent"),
        (run.get(piece_hunt.MARK) or {}).get("opponent"),
        *workshop,
        *(run.get(scout.SCOUTED) or ()),
    }
    choices = [
        opponent for opponent in reversed(routes[1:])
        if opponent not in reserved and opponent not in (run.get("fallen_routes") or ())
        and str(opponent) in rewards
    ][:count]
    if choices:
        lp, coins = (1000, 30) if mode.endswith("_elites_standard") else (2000, 50)
        run[MARK] = dict(visit=_visit(run), opponent=choices[0], opponents=choices, lp=lp, coins=coins)
        if varied:
            run[MARK]["terms"] = {
                str(opponent): dict(lp=1000, enemy_hand=1, player_hand=0) if (i + run["round"]) % 2 == 0
                else dict(lp=1000, enemy_hand=0, player_hand=-1)
                for i, opponent in enumerate(choices)
            }


def _terms(mark, opponent):
    return (mark.get("terms") or {}).get(str(opponent), {})


def _label(run, rewards, persist=False):
    mark = run.get(MARK) or {}
    if mark.get("visit") != _visit(run):
        return
    for opponent in mark.get("opponents", [mark["opponent"]]):
        reward = rewards.get(str(opponent))
        if reward and reward.get("label"):
            terms = _terms(mark, opponent)
            lp = terms.get("lp", mark["lp"])
            risk = (" and +1 enemy opening card" if terms.get("enemy_hand") else
                    " and −1 team opening card" if terms.get("player_hand") else "")
            label = f" · Elite: +{lp:,} enemy LP{risk} · +{mark['coins']} coins and a bonus card on victory"
            if terms and run.get("history_mode") == "tag":
                label += " (host elite sets the risk if both pick elite)"
            if persist:
                reward["powered_elite_label"] = label
            if label not in reward["label"]:
                reward["label"] += label


def preview_solo(run, rewards):
    if run.get("history_mode") != "tag":
        _mark(run, rewards)
        _label(run, rewards, persist=True)


def _selected(run):
    mark = run.get(MARK) or {}
    if mark.get("visit") == _visit(run) and run.get("opponent") in mark.get("opponents", [mark.get("opponent")]):
        return dict(mark, **_terms(mark, run["opponent"]), opponent=run["opponent"])
    return None


def install(game):
    import content
    import mod_hooks
    import reward_slots
    import shop_rewards
    from tag_campaign import TagCampaign

    original_setup = mod_hooks.duel_setup
    if getattr(original_setup, "_powered_elite", False):
        return
    original_reward = reward_slots.prepare
    original_normalize = shop_rewards.normalize_reward
    original_routes = TagCampaign.routes
    original_view = TagCampaign.view
    original_prepare = TagCampaign.prepare

    @wraps(original_normalize)
    def normalize(reward):
        result = original_normalize(reward)
        badge = result.get("powered_elite_label")
        if badge and not result["label"].endswith(badge):
            result["label"] += badge
        return result

    @wraps(original_setup)
    def setup(run, lp, enemy_lp, hand0, hand1, rng=None):
        lp, enemy_lp, hand0, hand1 = original_setup(run, lp, enemy_lp, hand0, hand1, rng)
        active = run.get(TEAM) if run.get("history_mode") == "tag" else _selected(run)
        if active:
            run[ACTIVE] = dict(active)
            enemy_lp = min(1000000, enemy_lp + active["lp"])
            hand0 = max(0, hand0 + active.get("player_hand", 0))
            hand1 = min(mod_hooks.MAX_OPENING_HAND, hand1 + active.get("enemy_hand", 0))
        else:
            run.pop(ACTIVE, None)
        return lp, enemy_lp, hand0, hand1

    @wraps(original_reward)
    def reward(run, source, start):
        active = run.pop(ACTIVE, None)
        if active:
            if active.get("pay", True):
                coins = min(active["coins"], max(0, content.MAX_COINS - run["gold"]))
                run["gold"] += coins
                run["last_gold"] += coins
                run["last_rewards"]["Elite victory"] = coins
            if source:
                _, choices = rival._choices(game, run, source, 1)
                if choices:
                    card = choices[0][rival.PRIZE]
                    run["pool"].append(card)
                    run["last_reward_cards"].append(card)
                    run["last_reward_card"] = run["last_reward_cards"][0]
        return original_reward(run, source, start)

    @wraps(original_routes)
    def routes(room, *args, **kwargs):
        result = original_routes(room, *args, **kwargs)
        host, guest = room.players
        _mark(host, host.get("route_rewards") or {},
              tag_workshop._current(room).get("opponents", ()), count=2)
        guest.pop(MARK, None)
        if host.get(MARK):
            guest[MARK] = dict(host[MARK])
        return result

    @wraps(original_view)
    def view(room, seat):
        result = original_view(room, seat)
        _label(result["run"], result["run"].get("route_rewards") or {})
        return result

    @wraps(original_prepare)
    def prepare(room):
        selected = next((mark for run in room.players if (mark := _selected(run))), None)
        if selected:
            for seat, run in enumerate(room.players):
                run[TEAM] = dict(selected, pay=seat == 0)
        try:
            return original_prepare(room)
        finally:
            for run in room.players:
                run.pop(TEAM, None)

    setup._powered_elite = True
    mod_hooks.duel_setup = setup
    reward_slots.prepare = reward
    shop_rewards.normalize_reward = normalize
    TagCampaign.routes = routes
    TagCampaign.view = view
    TagCampaign.prepare = prepare
