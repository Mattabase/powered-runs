"""Disclosed scouting routes that carry two named encounters into the next draft."""

from functools import wraps
from random import Random

from . import elite, mystery, paths, piece_hunt, rival, tag_workshop

SCOUT = "powered_scout_route"
HUNT = "powered_hunter_scout_route"
TRAIL = "powered_scout_trail"
SCOUTED = "powered_scouted_opponents"
BADGE = "powered_scout_label"
SUPPLY = "powered_scout_supply"
BRANCHES = "powered_scout_branches"
PAID = "powered_scout_paid"
PENDING = "powered_scout_reward_pending"


def reward_level():
    import mod_events

    value = mod_events.options().get("powered-runs", {}).get("rival_rematches", "on")
    base, _, explicit = value.partition("_scout_")
    if explicit == "off":
        return 0
    return 1 if explicit == "standard" or base.endswith("_elites_standard") else 2


def _terms(level):
    return {0: (0, 0, 0), 1: (10, 20, 750), 2: (20, 35, 1500)}[level]


def is_supply(run, opponent):
    mark = run.get(SUPPLY) or {}
    return mark.get("visit") == elite._visit(run) and mark.get("opponent") == opponent



def _allowed(run, index):
    import mod_hooks
    import mod_modes
    import run_timeline

    future = dict(run, round=index)
    return (
        0 <= index < run_timeline.length(run) and not run_timeline.is_boss(run, index)
        and not run.get("secret_challenge") and run.get("challenge_level", 0) >= 0
        and not mod_modes.fixed_order(future)
        and mod_hooks.route_screen(future, False).get("fill", True)
        and not (mod_hooks.next_opponents(run) or {}).get("only")
    )


def eligible(players, index):
    import content
    import mod_hooks
    import stall_weights

    lead = players[0]
    future = dict(lead, round=index)
    candidates = content.eligible_opponents(content.deck_round(future), lead.get("loop", 0))
    allowed = set(mod_hooks.route_override(future, candidates, False))
    candidates = stall_weights.early_choices(future, mod_hooks.opponent_filter(future, candidates, False))
    absent = {player["character"] for player in players}
    for player in players:
        absent.update(player.get("defeated_opponents", ()))
        absent.add((player.get("next_boss") or {}).get("opponent"))
    return sorted((set(candidates) & allowed) - absent)


def _next_draft(run):
    import run_timeline

    current = run["round"]
    target = current + 1
    if run_timeline.is_boss(run, target):
        target += 1
    return target if _allowed(run, target) else None


def workshop_order(run, routes):
    # Reserve one scouted opponent for onward intel. Use the other for supplies
    # whenever both are still eligible in this draft.
    branches = run.get(BRANCHES) or {}
    intel, supply = branches.get("intel"), branches.get("supply")
    if supply not in routes:
        return [opponent for opponent in routes if opponent != intel]
    return [supply, *(opponent for opponent in routes if opponent not in (supply, intel))]


def mark(players, workshop=()):
    lead = players[0]
    for run in players:
        run.pop(SCOUT, None)
        run.pop(HUNT, None)
        run.pop(SUPPLY, None)
    current = lead["round"]
    target = _next_draft(lead)
    if not _allowed(lead, current):
        return
    elites = lead.get(elite.MARK) or {}
    reserved = {
        *elites.get("opponents", (elites.get("opponent"),)),
        (lead.get(rival.MARK) or {}).get("opponent"),
        (lead.get(mystery.MARK) or {}).get("opponent"),
        (lead.get(piece_hunt.MARK) or {}).get("opponent"),
        *(lead.get("fallen_routes") or ()),
    }
    drafted = lead.get("routes") or ()
    scouted = lead.get(SCOUTED) or ()
    ordinary = next((opponent for opponent in drafted if opponent not in scouted), None)
    routes = [opponent for opponent in drafted if opponent != ordinary and opponent not in reserved]
    level = reward_level()
    branches = lead.get(BRANCHES) or {}
    supply = branches.get("supply")
    if level and supply in drafted and supply not in reserved:
        for player in players:
            player[SUPPLY] = {"visit": elite._visit(lead), "opponent": supply, "heal": _terms(level)[2]}
    if target is None:
        return
    # Keep ordinary and Workshop choices distinct from paid scouting.
    available = [opponent for opponent in routes if opponent not in workshop and opponent != supply]
    if not available:
        available = [opponent for opponent in routes if opponent != supply]
    candidates = [opponent for opponent in eligible(players, target)
                  if opponent not in lead["routes"]]
    if len(candidates) < 2:
        return
    due = [lead.get("loop", 0), target]
    intel = branches.get("intel")
    onward = intel is not None and intel in available
    routes = {SCOUT: intel if onward else available[0]} if available else {}
    hunt = (lead.get(rival.MARK) or {}).get("opponent")
    if hunt is not None and paths.rank(lead, "rival") >= 2:
        routes[HUNT] = hunt
    for key, opponent in routes.items():
        seed = repr((lead.get("started_at"), due, lead["character"], opponent))
        following = sorted(Random(seed).sample(candidates, 2))
        for run in players:
            run[key] = {
                "visit": elite._visit(lead), "opponent": opponent, "due": due, "following": following,
                "onward": key == SCOUT and onward,
                "level": level,
            }


def label(run, rewards, persist=False):
    import content

    supply = run.get(SUPPLY) or {}
    if supply.get("visit") == elite._visit(run) and (row := rewards.get(str(supply["opponent"]))) and row.get("label"):
        badge = f" · Scout supplies: heal up to {supply['heal']:,} LP after a win"
        if badge not in row["label"]:
            row["label"] += badge
        if persist:
            row[BADGE] = badge
    for key, name in ((SCOUT, "Scout"), (HUNT, "Hunter intel")):
        mark = run.get(key) or {}
        if mark.get("visit") != elite._visit(run):
            continue
        row = rewards.get(str(mark["opponent"]))
        if row and row.get("label"):
            names = " or ".join(content.CHARACTERS[opponent]["name"] for opponent in mark["following"])
            if mark.get("onward"):
                name = "Onward intel"
            timing = "the first draft after the boss" if mark["due"][1] > run["round"] + 1 else "the next draft"
            badge = f" · {name} after a win: {names} on {timing}"
            level = mark.get("level", 0)
            if key == SCOUT and level:
                coins, onward_coins, healing = _terms(level)
                value = onward_coins if mark.get("onward") else coins
                badge += f" · +{value} {'team ' if run.get('history_mode') == 'tag' else ''}coins"
                badge += f" · Next lead: +{onward_coins} coins or supplies (up to {healing:,} LP) if available"
                if run.get("history_mode") == "tag":
                    badge += " · One shared scouting or Workshop reward, host priority"

            if badge not in row["label"]:
                row["label"] += badge
            if persist:
                row[BADGE] = badge


def _receipt(players):
    # A deliberate Hunter rematch takes precedence over an ordinary scout.
    for key in (HUNT, SCOUT):
        for run in players:
            mark = run.get(key) or {}
            if mark.get("visit") == elite._visit(run) and mark.get("opponent") == run.get("opponent"):
                return {"due": mark["due"], "following": mark["following"]}
    return None


def seed(players, shared=None):
    import shop_rewards

    lead = players[0]
    trail = (shared if shared is not None else lead).get(TRAIL) or {}
    for run in players:
        run.pop(SCOUTED, None)
        run.pop(BRANCHES, None)
    if trail.get("due") != elite._visit(lead) or not _allowed(lead, lead["round"]):
        return
    legal = set(eligible(players, lead["round"]))
    wanted = [opponent for opponent in trail["following"] if opponent in legal]
    if not wanted or len(lead.get("routes") or ()) <= len(players):
        return
    routes = lead["routes"][:]
    keep = set(wanted)
    keep.update(lead.get("fallen_routes") or ())
    keep.update((lead.get("mod_next_opponents") or {}).get("opponents", ()))
    replaceable = iter(opponent for opponent in reversed(routes[1:]) if opponent not in keep)
    for opponent in wanted:
        if opponent not in routes:
            old = next(replaceable, None)
            if old is not None:
                routes[routes.index(old)] = opponent
    revealed = [opponent for opponent in wanted if opponent in routes]
    current = set(routes)
    leader_rewards = dict(lead.get("route_rewards") or {})
    for run in players:
        before = set(run["routes"])
        run["routes"] = routes[:]
        rewards = run.setdefault("route_rewards", {})
        for old in before - current:
            rewards.pop(str(old), None)
            run.get("route_curses", {}).pop(str(old), None)
        for opponent in routes:
            key = str(opponent)
            if key not in rewards:
                rewards[key] = dict(leader_rewards[key]) if key in leader_rewards else shop_rewards.reward_for(opponent)
        run["revealed_opponents"] = list(dict.fromkeys(
            [opponent for opponent in run.get("revealed_opponents", ()) if opponent in routes] + revealed))
        run[SCOUTED] = revealed[:]
        run[BRANCHES] = {role: opponent for role, opponent in zip(("intel", "supply"), trail["following"])
                         if opponent in revealed}
    if shared is not None:
        shared["revealed_opponents"] = list(dict.fromkeys([*shared.get("revealed_opponents", ()), *revealed]))


def replaces_workshop(run, opponent):
    mark = run.get(SCOUT) or {}
    return is_supply(run, opponent) or bool(mark.get("level") and
        mark.get("visit") == elite._visit(run) and mark.get("opponent") == opponent)


def reward_offer(players, workshops=()):
    """At most one cash or supplies route bonus, in native seat order."""
    if any(_matches(run, HUNT) for run in players):
        return None
    for run in players:
        route = run.get("opponent")
        if is_supply(run, route):
            return {"visit": elite._visit(run), "heal": run[SUPPLY]["heal"]}
        mark = _matches(run, SCOUT)
        if mark and mark.get("level"):
            coins, onward, _ = _terms(mark["level"])
            return {"visit": elite._visit(run), "coins": onward if mark.get("onward") else coins}
        if route in workshops:
            return None
    return None


def _matches(run, key):
    mark = run.get(key) or {}
    if mark.get("visit") == elite._visit(run) and mark.get("opponent") == run.get("opponent"):
        return mark
    return None


def _pay(shared, players, terms):
    import content
    from . import rest

    if shared.get(PAID) == terms["visit"]:
        return
    shared[PAID] = terms["visit"]
    if "coins" in terms:
        gain = min(terms["coins"], max(0, content.MAX_COINS - shared["gold"]))
        shared["gold"] += gain
        for run in players:
            run["last_gold"] = run.get("last_gold", 0) + gain
            run.setdefault("last_rewards", {})["Scouting victory"] = gain
    else:
        heal = rest._heal(players[0], terms["heal"])
        shared["lp"] += heal
        for run in players:
            run.setdefault("last_reward_notes", {})["powered_scout_supplies_heal"] = heal


def install():
    import mod_hooks
    import shop_rewards
    import reward_slots
    from tag_campaign import TagCampaign

    original_ended = mod_hooks.duel_ended
    if getattr(original_ended, "_powered_scout", False):
        return
    original_routes = TagCampaign.routes
    original_finish = TagCampaign.finish
    original_view = TagCampaign.view
    original_normalize = shop_rewards.normalize_reward
    original_prepare = reward_slots.prepare

    @wraps(original_ended)
    def ended(run, won, *args, **kwargs):
        receipt = _receipt([run]) if won and run.get("history_mode") != "tag" else None
        if won and run.get("history_mode") != "tag":
            terms = reward_offer([run])
            if terms:
                run[PENDING] = terms
        result = original_ended(run, won, *args, **kwargs)
        if receipt:
            run[TRAIL] = receipt
        return result

    @wraps(original_prepare)
    def prepare(run, *args, **kwargs):
        terms = run.pop(PENDING, None)
        if terms:
            _pay(run, [run], terms)
        return original_prepare(run, *args, **kwargs)

    @wraps(original_routes)
    def routes(room, *args, **kwargs):
        outcome = original_routes(room, *args, **kwargs)
        mark(room.players, tag_workshop._current(room).get("opponents", ()))
        return outcome

    @wraps(original_finish)
    def finish(room, winner, lp, events, reason=0):
        receipt = (_receipt(room.players) if winner == 0 and room.phase == "duel"
                   and (room.duel or {}).get("mode") != "pvp" else None)
        eligible_win = winner == 0 and room.phase == "duel" and (room.duel or {}).get("mode") != "pvp"
        rewards = reward_offer(room.players, tag_workshop._current(room).get("opponents", ())) if eligible_win else None
        outcome = original_finish(room, winner, lp, events, reason)
        if receipt and room.phase == "shop":
            room.shared[TRAIL] = receipt
        if rewards and room.phase in ("shop", "victory", "gameover"):
            _pay(room.shared, room.players, rewards)
            room.sync()
        return outcome

    @wraps(original_view)
    def view(room, seat):
        result = original_view(room, seat)
        run = result["run"]
        label(run, run.get("route_rewards") or {})
        return result

    @wraps(original_normalize)
    def normalize(reward):
        result = original_normalize(reward)
        badge = result.get(BADGE)
        if badge and badge not in result["label"]:
            result["label"] += badge
        return result

    ended._powered_scout = True
    mod_hooks.duel_ended = ended
    TagCampaign.routes = routes
    TagCampaign.view = view
    TagCampaign.finish = finish
    shop_rewards.normalize_reward = normalize
    reward_slots.prepare = prepare
