"""One heal-or-refit choice at the shop before each boss."""

from functools import wraps

from . import bargains, card_work, deck_fit, paths, pending_choices

TITLE = "Rest stop · Choose one"
HEAL = "powered_rest_heal"
REFIT = "powered_rest_refit"
CHOICES = (HEAL, REFIT)
STATE = "powered_rest"
LABEL = " · Rest stop after win"


def _is_rest(offer):
    title = (offer or {}).get("title", "").replace("\u00c2\u00b7", "\u00b7")
    return title == TITLE or title.startswith(card_work.PREVIEW)


def label_routes(run, rewards):
    import run_timeline

    upcoming = run["round"] + 1
    show = (
        paths.strength() and run.get("challenge_level", 0) >= 0
        and not run.get("secret_challenge") and not run_timeline.is_boss(run)
        and upcoming < run_timeline.length(run) and run_timeline.is_boss(run, upcoming)
        and (run_timeline.duel(run, upcoming) or {}).get("shop", True)
    )
    for row in rewards.values():
        if isinstance(row.get("label"), str):
            label = row["label"].removesuffix(LABEL)
            row["label"] = label + LABEL if show and label else label
    bargains.label_routes(run, rewards)


def _clear(run):
    if _is_rest(run.get("relic_offer")):
        run["relic_offer"] = None
        run["relic_picks"] = 0


def _pending(run):
    state = run.get(STATE) or {}
    return bool(state.get("pending") and state.get("visit") == [run.get("loop", 0), run["round"]])


def _queue(run, team=None):
    import campaign

    if not _pending(run):
        # Older saves can retain a skipped rest stop from a preceding visit.
        if (run.get(STATE) or {}).get("pending"):
            run[STATE]["pending"] = False
            _clear(run)
        return
    if run.get("relic_offer"):
        return
    players = team or [run]
    if pending_choices.native_choice_pending(players):
        return
    options = [HEAL]
    if any(deck_fit.refit_card(player, campaign) is not None for player in players):
        options.append(REFIT)
    for key in card_work.SERVICES:
        if any(card_work.team_plans(players, key, campaign)):
            options.append(key)
    options.extend(bargains.offers(run))
    run["relic_offer"] = {"title": TITLE, "options": options, "rerolls_left": 0}
    run["relic_picks"] = 1


def _heal(run, amount=None):
    import approved_relics as ar
    import archetype_relics
    import campaign

    if not ar.can_heal(run, between=True):
        return 0
    cap = archetype_relics.healing_limit(run)
    fixed = campaign.fixed_start_lp(run)
    if fixed is not None and ar.has(run, "chalice"):
        cap = min(cap, fixed)
    if amount is None:
        amount = 2000 if paths.strength() == 2 else 1000
    return min(int(amount * ar.heal_scale(run)), max(0, cap - run["lp"]))


def _settle(run, key, team):
    import campaign

    offer = run.get("relic_offer") or {}
    if not _pending(run) or not _is_rest(offer) or key not in offer.get("options", ()):
        raise ValueError("This rest stop choice has already closed.")
    if key == card_work.CANCEL:
        run[STATE].pop("preview", None)
        _clear(run)
        _queue(run, team)
        return
    if key in card_work.SERVICES or key == card_work.CONFIRM:
        current = run[STATE].get("preview") or {}
        service = current.get("key") if key == card_work.CONFIRM else key
        plans = card_work.team_plans(team, service, campaign)
        if not any(plans):
            run[STATE].pop("preview", None)
            _clear(run)
            _queue(run, team)
            return
        if key != card_work.CONFIRM or plans != current.get("plans"):
            card_work.preview(run, service, plans, team, campaign)
            return
        run[STATE].pop("preview", None)
        for player, change in zip(team, plans):
            if change:
                card_work.apply(player, service, change)
            player[STATE] = {**run[STATE], "pending": False, "choice": service, "card_work": change}
    elif key in bargains.CHOICES:
        paid = bargains.accept(team, key)
        for player in team:
            player[STATE] = {**run[STATE], "pending": False, "choice": key, "coins": paid}
    elif key == HEAL:
        healed = _heal(run)
        for player in team:
            player["lp"] += healed
            player[STATE] = {**run[STATE], "pending": False, "choice": key, "healed": healed}
    else:
        cards = [deck_fit.refit_card(player, campaign) for player in team]
        if not any(card is not None for card in cards):
            raise ValueError("There are no eligible fitting cards for this rest stop.")
        for player, card in zip(team, cards):
            if card is not None:
                player["pool"].append(card)
            player[STATE] = {**run[STATE], "pending": False, "choice": key, "card": card}
    _clear(run)
    if key in bargains.CHOICES and run.get("history_mode") != "tag":
        bargains.label_routes(run, run.get("route_rewards") or {})


def install():
    import choice_relics
    import mod_hooks
    import random_cards
    import run_timeline
    from tag_campaign import TagCampaign

    original_moment = mod_hooks.relic_moment
    if getattr(original_moment, "_powered_rest", False):
        return
    original_choose = choice_relics.choose_relic
    original_apply = TagCampaign.apply
    original_finish = TagCampaign.finish
    original_view = TagCampaign.view
    original_random = random_cards.relic_allowed
    original_waiting = TagCampaign.choice_waiting
    original_try_leave = TagCampaign.try_leave

    @wraps(original_moment)
    def moment(run, when, *args, **kwargs):
        result = original_moment(run, when, *args, **kwargs)
        if when == "shop_opened" and paths.strength() and run.get("challenge_level", 0) >= 0 and run_timeline.is_boss(run):
            visit = [run.get("loop", 0), run["round"]]
            if (run.get(STATE) or {}).get("visit") != visit:
                run[STATE] = {"visit": visit, "pending": True}
            if run.get("history_mode") != "tag":
                _queue(run)
        return result

    @wraps(original_choose)
    def choose(run, key, *args, **kwargs):
        if key in CHOICES + bargains.CHOICES + card_work.CHOICES:
            _settle(run, key, [run])
            return key
        picked = original_choose(run, key, *args, **kwargs)
        if run.get("history_mode") != "tag":
            _queue(run)
        return picked

    @wraps(original_finish)
    def finish(room, *args, **kwargs):
        result = original_finish(room, *args, **kwargs)
        guest = room.players[1]
        _clear(guest)
        if guest.get(STATE):
            guest[STATE]["pending"] = False
        if room.phase == "shop":
            _queue(room.players[0], room.players)
        return result

    @wraps(original_waiting)
    def waiting(room, seat):
        return original_waiting(room, seat) or (
            seat == 0 and room.phase == "shop" and _pending(room.players[0])
        )

    @wraps(original_try_leave)
    def try_leave(room):
        # A regular relic pick can be completed while both players are ready.
        # Queue the rest stop before native code is allowed to change phase.
        if room.phase == "shop":
            _queue(room.players[0], room.players)
        return original_try_leave(room)

    @wraps(original_apply)
    def action(room, seat, name, value):
        if name == "relic-pick" and value in CHOICES + bargains.CHOICES + card_work.CHOICES:
            if seat != 0 or room.phase != "shop":
                raise ValueError("The host confirms the team's rest stop choice.")
            paths.require_idle_trade(room)
            _settle(room.players[0], value, room.players)
            room.shared["lp"] = room.players[0]["lp"]
            room.shared["gold"] = room.players[0]["gold"]
            room.sync()
            room.try_leave()
            return
        result = original_apply(room, seat, name, value)
        if seat == 0 and name == "relic-pick" and room.phase == "shop":
            _queue(room.players[0], room.players)
        return result

    @wraps(original_random)
    def random_relic(run, key):
        return key not in CHOICES + bargains.CHOICES + card_work.CHOICES and original_random(run, key)

    @wraps(original_view)
    def view(room, seat):
        result = original_view(room, seat)
        run = result["run"]
        label_routes(run, run.get("route_rewards") or {})
        return result

    moment._powered_rest = True
    mod_hooks.relic_moment = moment
    choice_relics.choose_relic = choose
    TagCampaign.finish = finish
    TagCampaign.apply = action
    TagCampaign.view = view
    TagCampaign.choice_waiting = waiting
    TagCampaign.try_leave = try_leave
    random_cards.relic_allowed = random_relic
