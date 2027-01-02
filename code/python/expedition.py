"""Three optional route decisions with a saved choice of expedition payoff."""

from functools import wraps
from random import Random

from . import elite, mastery, scout

STATE = "powered_expedition"
MARK = "powered_expedition_routes"
TITLE = "Expedition reward · Choose a relic"
COINS = 65


def enabled():
    import mod_events

    return not mod_events.options().get("powered-runs", {}).get("tag_workshop_service", "rich").endswith("_expeditions_off")


def _payoff(state):
    return "choose a relic" if state.get("payoff") == "relic" else f"take {COINS} coins"


def _mark(run, carried=None):
    import run_timeline

    run.pop(MARK, None)
    if not enabled() or not scout._allowed(run, run["round"]):
        return
    state = carried if carried is not None else run.get(STATE)
    loop, index = elite._visit(run)
    if state and state.get("loop") != loop:
        state = None
    step = (state or {}).get("step", 0)
    if step >= 3 or (state or {}).get("abandoned"):
        return
    routes = list(dict.fromkeys(run.get("routes") or ()))
    if len(routes) < 3:
        return
    remaining = run_timeline.length(run) - index
    if step == 0:
        options = ({routes[-1]: ("start", "Expedition: chart an optional three-stop route after a win")}
                   if remaining >= 5 else {})
    elif step == 1:
        options = {
            routes[-2]: ("relic", "Expedition 2/3: recover a relic map after a win"),
            routes[-1]: ("coins", f"Expedition 2/3: find a supply chest worth {COINS} coins at the finish"),
        }
    else:
        options = {routes[-1]: ("finish", f"Expedition 3/3: {_payoff(state)} after a win")}
        # Only promise a relic when a subsequent selection can be opened.
        if state.get("payoff") == "relic" and remaining <= 1:
            options.clear()
    if state and options:
        options[routes[0]] = ("abandon", "Abandon the current expedition")
    if options:
        run[MARK] = {"visit": [loop, index], "choices": {str(k): list(v) for k, v in options.items()}}


def _label(run, rewards, persist=False):
    mark = run.get(MARK) or {}
    if mark.get("visit") != elite._visit(run):
        return
    for key, (_, label) in mark["choices"].items():
        row = rewards.get(key) or {}
        if not row.get("label"):
            continue
        badge = " · " + label
        if badge not in row["label"]:
            row["label"] += badge
        if persist:
            row["powered_expedition_badge"] = badge


def preview(run, rewards):
    _mark(run)
    _label(run, rewards, persist=True)


def _selection(players):
    for run in players:
        mark = run.get(MARK) or {}
        option = (mark.get("choices") or {}).get(str(run.get("opponent")))
        if option and mark.get("visit") == elite._visit(run):
            return option[0]
    return None


def _advance(run, selection, visit):
    current = run.get(STATE) or {}
    if current.get("visit") == visit:
        return
    saved = {**current, "loop": visit[0], "visit": visit}
    if selection == "start":
        saved = {"loop": visit[0], "visit": visit, "step": 1}
    elif selection == "abandon":
        saved["abandoned"] = True
    elif selection in ("relic", "coins"):
        saved.update(step=2, payoff=selection)
    elif selection == "finish":
        saved.update(step=3, pending=True)
    run[STATE] = saved


def queue(lead):
    state = lead.get(STATE) or {}
    if not state.get("pending") or state.get("payoff") != "relic" or lead.get("relic_offer"):
        return
    pool = list(dict.fromkeys(mastery._regular_pool(lead)))
    if not pool:
        state["payoff"] = "coins"
        return
    keys = Random(repr((lead.get("started_at"), state["visit"]))).sample(pool, min(3, len(pool)))
    lead["relic_offer"] = {"title": TITLE, "options": keys, "rerolls_left": 0}
    lead["relic_picks"] = 1


def _coins(shared, players):
    import content

    state = players[0].get(STATE) or {}
    if not state.get("pending") or state.get("payoff") != "coins":
        return
    state["pending"] = False
    gain = min(COINS, max(0, content.MAX_COINS - shared["gold"]))
    shared["gold"] += gain
    for player in players:
        player["last_gold"] += gain
        player["last_rewards"]["Expedition complete"] = gain


def install():
    import choice_relics
    import mod_hooks
    import reward_slots
    import shop_rewards
    from tag_campaign import TagCampaign

    original_ended = mod_hooks.duel_ended
    if getattr(original_ended, "_powered_expedition", False):
        return
    original_prepare = reward_slots.prepare
    original_choose = choice_relics.choose_relic
    original_routes = TagCampaign.routes
    original_finish = TagCampaign.finish
    original_view = TagCampaign.view
    original_normal = shop_rewards.normalize_reward

    @wraps(original_ended)
    def ended(run, won, *args, **kwargs):
        if won and run.get("history_mode") != "tag" and (choice := _selection([run])):
            _advance(run, choice, elite._visit(run))
        return original_ended(run, won, *args, **kwargs)

    @wraps(original_prepare)
    def prepare(run, *args, **kwargs):
        if run.get("history_mode") != "tag":
            queue(run)
            _coins(run, [run])
        return original_prepare(run, *args, **kwargs)

    @wraps(original_choose)
    def choose(run, *args, **kwargs):
        claim = (run.get("relic_offer") or {}).get("title") == TITLE
        result = original_choose(run, *args, **kwargs)
        if claim:
            state = run.get(STATE) or {}
            state["pending"] = False
        return result

    @wraps(original_routes)
    def routes(room, *args, **kwargs):
        result = original_routes(room, *args, **kwargs)
        lead = room.players[0]
        _mark(lead)
        for run in room.players[1:]:
            run.pop(MARK, None)
            if lead.get(MARK):
                run[MARK] = lead[MARK]
        return result

    @wraps(original_finish)
    def finish(room, winner, lp, events, reason=0):
        visit = elite._visit(room.players[0])
        choice = (_selection(room.players) if winner == 0 and room.phase == "duel"
                  and (room.duel or {}).get("mode") != "pvp" else None)
        result = original_finish(room, winner, lp, events, reason)
        if choice:
            _advance(room.players[0], choice, visit)
            if room.phase == "shop":
                queue(room.players[0])
            _coins(room.shared, room.players)
            room.sync()
        return result

    @wraps(original_view)
    def view(room, seat):
        result = original_view(room, seat)
        run = result["run"]
        if state := room.players[0].get(STATE):
            run[STATE] = dict(state)
        _label(run, run.get("route_rewards") or {})
        return result

    @wraps(original_normal)
    def normalize(reward):
        result = original_normal(reward)
        badge = reward.get("powered_expedition_badge")
        if badge and badge not in result["label"]:
            result["label"] += badge
        return result

    ended._powered_expedition = True
    mod_hooks.duel_ended = ended
    reward_slots.prepare = prepare
    choice_relics.choose_relic = choose
    TagCampaign.routes = routes
    TagCampaign.finish = finish
    TagCampaign.view = view
    shop_rewards.normalize_reward = normalize
