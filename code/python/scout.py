"""Disclosed scouting routes that carry two named encounters into the next draft."""

from functools import wraps
from random import Random

from . import elite, mystery, paths, piece_hunt, rival, tag_workshop

SCOUT = "powered_scout_route"
HUNT = "powered_hunter_scout_route"
TRAIL = "powered_scout_trail"
SCOUTED = "powered_scouted_opponents"
BADGE = "powered_scout_label"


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


def mark(players, workshop=()):
    lead = players[0]
    for run in players:
        run.pop(SCOUT, None)
        run.pop(HUNT, None)
    current = lead["round"]
    if not _allowed(lead, current) or not _allowed(lead, current + 1):
        return
    elites = lead.get(elite.MARK) or {}
    reserved = {
        *elites.get("opponents", (elites.get("opponent"),)),
        (lead.get(rival.MARK) or {}).get("opponent"),
        (lead.get(mystery.MARK) or {}).get("opponent"),
        (lead.get(piece_hunt.MARK) or {}).get("opponent"),
        *(lead.get("fallen_routes") or ()),
    }
    routes = [opponent for opponent in (lead.get("routes") or ())[1:] if opponent not in reserved]
    # Keep the first option free of scouting. A Workshop can also carry the
    # scouting lead when the remaining choices are already special encounters.
    available = [opponent for opponent in routes if opponent not in workshop] or routes
    candidates = [opponent for opponent in eligible(players, current + 1)
                  if opponent not in lead["routes"]]
    if len(candidates) < 2:
        return
    due = [lead.get("loop", 0), current + 1]
    routes = {SCOUT: available[0]} if available else {}
    hunt = (lead.get(rival.MARK) or {}).get("opponent")
    if hunt is not None and paths.rank(lead, "rival") >= 2:
        routes[HUNT] = hunt
    for key, opponent in routes.items():
        seed = repr((lead.get("started_at"), due, lead["character"], opponent))
        following = sorted(Random(seed).sample(candidates, 2))
        for run in players:
            run[key] = {"visit": elite._visit(lead), "opponent": opponent, "due": due, "following": following}


def label(run, rewards, persist=False):
    import content

    for key, name in ((SCOUT, "Scout"), (HUNT, "Hunter intel")):
        mark = run.get(key) or {}
        if mark.get("visit") != elite._visit(run):
            continue
        row = rewards.get(str(mark["opponent"]))
        if row and row.get("label"):
            names = " or ".join(content.CHARACTERS[opponent]["name"] for opponent in mark["following"])
            badge = f" · {name} after a win: {names} on the next draft"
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
    replacements = {}
    for opponent in wanted:
        if opponent not in routes:
            old = next(replaceable, None)
            if old is not None:
                replacements[old] = opponent
                routes[routes.index(old)] = opponent
    revealed = [opponent for opponent in wanted if opponent in routes]
    for run in players:
        run["routes"] = routes[:]
        for old, opponent in replacements.items():
            run["route_rewards"].pop(str(old), None)
            run["route_rewards"][str(opponent)] = shop_rewards.reward_for(opponent)
            run.get("route_curses", {}).pop(str(old), None)
        run["revealed_opponents"] = list(dict.fromkeys(
            [opponent for opponent in run.get("revealed_opponents", ()) if opponent in routes] + revealed))
        run[SCOUTED] = revealed[:]
    if shared is not None:
        shared["revealed_opponents"] = list(dict.fromkeys([*shared.get("revealed_opponents", ()), *revealed]))


def install():
    import mod_hooks
    import shop_rewards
    from tag_campaign import TagCampaign

    original_ended = mod_hooks.duel_ended
    if getattr(original_ended, "_powered_scout", False):
        return
    original_routes = TagCampaign.routes
    original_finish = TagCampaign.finish
    original_view = TagCampaign.view
    original_normalize = shop_rewards.normalize_reward

    @wraps(original_ended)
    def ended(run, won, *args, **kwargs):
        receipt = _receipt([run]) if won and run.get("history_mode") != "tag" else None
        result = original_ended(run, won, *args, **kwargs)
        if receipt:
            run[TRAIL] = receipt
        return result

    @wraps(original_routes)
    def routes(room, *args, **kwargs):
        outcome = original_routes(room, *args, **kwargs)
        mark(room.players, tag_workshop._current(room).get("opponents", ()))
        return outcome

    @wraps(original_finish)
    def finish(room, winner, lp, events, reason=0):
        receipt = (_receipt(room.players) if winner == 0 and room.phase == "duel"
                   and (room.duel or {}).get("mode") != "pvp" else None)
        outcome = original_finish(room, winner, lp, events, reason)
        if receipt and room.phase == "shop":
            room.shared[TRAIL] = receipt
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
