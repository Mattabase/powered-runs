"""Missing Millennium Pieces from boss caches and optional route leads."""

from functools import wraps

from . import mastery, millennium_combos

MOD_ID = "powered-runs"
TITLE = "Choose a missing Millennium Piece"
LABEL = " · Millennium lead after win"
MARK = "powered_millennium_lead"
PENDING = "powered_millennium_cache"
CLAIMED = "powered_millennium_cache_claimed"


def preference():
    import mod_events

    value = mod_events.options().get(MOD_ID, {}).get("millennium_starters", "mixed")
    if value.endswith("_caches_off"):
        return 0
    return 1 if value.endswith("_combos_standard") else 2


def _missing(run):
    import content

    owned = set(run.get("artifacts") or ())
    missing = [piece for piece in mastery.ITEMS if piece not in owned and piece in content.ARTIFACTS]
    partners = {
        piece for combo in millennium_combos.COMBOS.values()
        if len(set(combo) - owned) == 1
        for piece in set(combo) - owned
    }
    return sorted(missing, key=lambda piece: piece not in partners)


def _visit(run):
    return [run.get("loop", 0), run["round"]]


def _queue(run):
    if not run.get(PENDING) or run.get("relic_offer"):
        return
    options = _missing(run)[:3]
    if not options:
        run.pop(PENDING, None)
        return
    run["relic_offer"] = {"title": TITLE, "options": options, "rerolls_left": 0}
    run["relic_picks"] = 1


def _grant(run, visit):
    if run.get(CLAIMED) == visit or not _missing(run):
        return
    run[PENDING] = visit
    _queue(run)


def _mark(run):
    import run_timeline

    from . import scout

    run.pop(MARK, None)
    round_index = run["round"]
    routes = run.get("routes") or ()
    if (
        preference() != 2 or run.get("challenge_level", 0) < 0 or run.get("secret_challenge")
        or len(routes) < 3 or run_timeline.is_boss(run)
        or not run_timeline.is_boss(run, round_index + 1) or not _missing(run)
    ):
        return
    eligible = [opponent for opponent in reversed(routes[1:-1])
                if opponent not in (run.get(scout.SCOUTED) or ())]
    if eligible:
        run[MARK] = {"visit": _visit(run), "opponent": eligible[0]}


def _earned(run, boss):
    enabled = preference()
    mark = run.get(MARK) or {}
    return bool(
        enabled and run.get("challenge_level", 0) >= 0 and not run.get("secret_challenge")
        and (boss or (enabled == 2 and mark.get("visit") == _visit(run)
                      and mark.get("opponent") == run.get("opponent")))
    )


def _label(run, rewards):
    mark = run.get(MARK) or {}
    for reward in rewards.values():
        if isinstance(reward.get("label"), str):
            reward["label"] = reward["label"].removesuffix(LABEL)
    if mark.get("visit") == _visit(run):
        reward = rewards.get(str(mark["opponent"]))
        if reward and reward.get("label"):
            reward["label"] += LABEL


def preview_solo(run, rewards):
    if run.get("history_mode") != "tag":
        _mark(run)
        _label(run, rewards)


def install():
    import choice_relics
    import mod_hooks
    import run_timeline
    from tag_campaign import TagCampaign

    original_ended = mod_hooks.duel_ended
    if getattr(original_ended, "_powered_piece_hunt", False):
        return
    original_choose = choice_relics.choose_relic
    original_gained = choice_relics.relic_gained
    original_routes = TagCampaign.routes
    original_view = TagCampaign.view
    original_finish = TagCampaign.finish
    original_action = TagCampaign.apply
    original_waiting = TagCampaign.choice_waiting

    @wraps(original_choose)
    def choose(run, key, *args, **kwargs):
        cache = (run.get("relic_offer") or {}).get("title") == TITLE
        result = original_choose(run, key, *args, **kwargs)
        if cache:
            run[CLAIMED] = run.pop(PENDING, None)
        _queue(run)
        return result

    @wraps(original_gained)
    def gained(run, key, *args, **kwargs):
        offer = run.get("relic_offer") or {}
        if offer.get("title") == TITLE:
            offer["options"] = [piece for piece in _missing(run) if piece != key][:3]
            if not offer["options"]:
                run["relic_offer"] = None
                run["relic_picks"] = 0
                run.pop(PENDING, None)
            return
        return original_gained(run, key, *args, **kwargs)

    @wraps(original_ended)
    def ended(run, won, boss, *args, **kwargs):
        result = original_ended(run, won, boss, *args, **kwargs)
        if (won and run.get("history_mode") != "tag" and _earned(run, boss)
                and run["round"] + 1 < run_timeline.length(run)):
            _grant(run, _visit(run))
        return result

    @wraps(original_routes)
    def routes(room, *args, **kwargs):
        result = original_routes(room, *args, **kwargs)
        _mark(room.players[0])
        mark = room.players[0].get(MARK)
        if mark:
            room.players[1][MARK] = dict(mark)
        else:
            room.players[1].pop(MARK, None)
        return result

    @wraps(original_view)
    def view(room, seat):
        result = original_view(room, seat)
        _label(result["run"], result["run"].get("route_rewards") or {})
        return result

    @wraps(original_finish)
    def finish(room, winner, lp, events, reason=0):
        leader = room.players[0]
        visit = _visit(leader)
        boss = run_timeline.is_boss(leader)
        eligible = winner == 0 and (room.duel or {}).get("mode") != "pvp" and any(
            _earned(player, boss) for player in room.players
        )
        result = original_finish(room, winner, lp, events, reason)
        if eligible and room.phase == "shop":
            _grant(leader, visit)
        return result

    @wraps(original_waiting)
    def waiting(room, seat):
        return original_waiting(room, seat) or (seat == 0 and bool(room.players[0].get(PENDING)))

    @wraps(original_action)
    def action(room, seat, name, value):
        result = original_action(room, seat, name, value)
        if seat == 0 and name == "relic-pick" and room.phase == "shop":
            _queue(room.players[0])
            room.try_leave()
        return result

    ended._powered_piece_hunt = True
    mod_hooks.duel_ended = ended
    choice_relics.choose_relic = choose
    choice_relics.relic_gained = gained
    TagCampaign.routes = routes
    TagCampaign.view = view
    TagCampaign.finish = finish
    TagCampaign.choice_waiting = waiting
    TagCampaign.apply = action
