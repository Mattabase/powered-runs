"""Optional pre-duel objectives attached to an otherwise ordinary route."""

from functools import wraps

from . import elite, mystery, piece_hunt, rival, scout, tag_workshop

MARK = "powered_duel_contract"
PAID = "powered_duel_contract_paid"
PENDING = "powered_duel_contract_result"
NORMAL_SEAT = "powered_contract_normal_summon"
TERMS = {
    "hold": ("Win with at least 4,000 LP", 20),
    "normal": ("Win after at least two completed Normal Summons", 25),
    "dual_normal": ("Win after both teammates complete a Normal Summon", 30),
}


def strength():
    import mod_events

    value = mod_events.options().get("powered-runs", {}).get("relay_contract", "round_trip")
    _, _, choice = value.partition("_contracts_")
    return {"off": 0, "standard": 1}.get(choice, 2)


def _mark(players, workshops):
    host = players[0]
    for player in players:
        player.pop(MARK, None)
    level = strength()
    if not level or not scout._allowed(host, host["round"]):
        return
    reserved = {
        *workshops,
        *(host.get(elite.MARK) or {}).get("opponents", ()),
        *((host.get(key) or {}).get("opponent") for key in (
            scout.SCOUT, scout.SUPPLY, scout.HUNT, mystery.MARK, rival.MARK, piece_hunt.MARK,
        )),
        *(host.get("fallen_routes") or ()),
    }
    routes = [opponent for opponent in host.get("routes", ()) if opponent not in reserved]
    if len(routes) < 2:
        return
    types = ("hold", "normal", "dual_normal") if len(players) == 2 else ("hold", "normal")
    candidate = types[host["round"] % len(types)]
    if candidate == "hold" and host.get("lp", 0) < 4000:
        candidate = "normal"
    label, coins = TERMS[candidate]
    for player in players:
        player[MARK] = {"visit": elite._visit(host), "opponent": routes[1],
                        "type": candidate, "label": label, "coins": coins if level == 2 else coins // 2}


def preview(players, rewards, workshop=(), persist=False):
    _mark(players, workshop)
    _label(players[0], rewards, persist)


def _label(run, rewards, persist=False):
    mark = run.get(MARK) or {}
    if mark.get("visit") != elite._visit(run):
        return
    row = rewards.get(str(mark["opponent"])) or {}
    if not row.get("label"):
        return
    badge = (f" · Optional contract: {mark['label']} for +{mark['coins']} "
             f"{'team ' if run.get('history_mode') == 'tag' else ''}coins")
    if badge not in row["label"]:
        row["label"] += badge
    if persist:
        row["powered_duel_contract_badge"] = badge


def _selected(players):
    for run in players:
        mark = run.get(MARK) or {}
        if mark.get("visit") == elite._visit(run) and mark.get("opponent") == run.get("opponent"):
            return mark
    return None


def _qualified(mark, lp, events):
    events = [event for event in events or () if isinstance(event, dict)]
    if mark["type"] == "hold":
        return type(lp) is int and lp >= 4000
    if mark["type"] == "normal":
        return sum(e.get("kind") == "summon" and e.get("method") == "normal" for e in events) >= 2
    if mark["type"] == "dual_normal":
        return {e["seat"] for e in events if e.get("kind") == NORMAL_SEAT
                and type(e.get("seat")) is int and e["seat"] in (0, 1)} == {0, 1}
    return False


def _credit(shared, players, mark):
    import content

    if shared.get(PAID) == mark["visit"]:
        return
    shared[PAID] = mark["visit"]
    coins = min(mark["coins"], max(0, content.MAX_COINS - shared["gold"]))
    shared["gold"] += coins
    for run in players:
        run["last_gold"] += coins
        run["last_rewards"]["Duel contract"] = coins


def install():
    import character_progression
    import reward_slots
    import shop_rewards
    from tag_campaign import TagCampaign

    original_duel = character_progression.duel
    if getattr(original_duel, "_powered_duel_contract", False):
        return
    original_prepare = reward_slots.prepare
    original_routes = TagCampaign.routes
    original_view = TagCampaign.view
    original_finish = TagCampaign.finish
    original_normal = shop_rewards.normalize_reward

    @wraps(original_duel)
    def duel(game, run, result, won, boss):
        mark = _selected([run]) if won and run.get("history_mode") != "tag" else None
        if mark and _qualified(mark, result.get("lp"), result.get("events")):
            run[PENDING] = mark
        return original_duel(game, run, result, won, boss)

    @wraps(original_prepare)
    def prepare(run, *args, **kwargs):
        if terms := run.pop(PENDING, None):
            _credit(run, [run], terms)
        return original_prepare(run, *args, **kwargs)

    @wraps(original_routes)
    def routes(room, *args, **kwargs):
        outcome = original_routes(room, *args, **kwargs)
        _mark(room.players, tag_workshop._current(room).get("opponents", ()))
        return outcome

    @wraps(original_view)
    def view(room, seat):
        state = original_view(room, seat)
        _label(state["run"], state["run"].get("route_rewards") or {})
        return state

    @wraps(original_finish)
    def finish(room, winner, lp, events, reason=0):
        mark = (_selected(room.players) if winner == 0 and room.phase == "duel"
                and (room.duel or {}).get("mode") != "pvp" else None)
        result = original_finish(room, winner, lp, events, reason)
        if mark and _qualified(mark, lp, events):
            _credit(room.shared, room.players, mark)
            room.sync()
        return result

    @wraps(original_normal)
    def normalize(reward):
        result = original_normal(reward)
        badge = reward.get("powered_duel_contract_badge")
        if badge and badge not in result["label"]:
            result["label"] += badge
        return result

    duel._powered_duel_contract = True
    character_progression.duel = duel
    reward_slots.prepare = prepare
    TagCampaign.routes = routes
    TagCampaign.view = view
    TagCampaign.finish = finish
    shop_rewards.normalize_reward = normalize
