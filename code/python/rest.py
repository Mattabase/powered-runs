"""One heal-or-refit choice at the shop before each boss."""

from functools import wraps

from . import bargains, card_work, corruption, deck_fit, paths, pending_choices

TITLE = "Rest stop · Choose one"
HEAL = "powered_rest_heal"
REFIT = "powered_rest_refit"
CHOICES = (HEAL, REFIT)
STATE = "powered_rest"
LABEL = " · Rest stop after win"


def _is_rest(offer):
    title = (offer or {}).get("title", "").replace("\u00c2\u00b7", "\u00b7")
    return title == TITLE or title.startswith((card_work.PREVIEW, bargains.PREVIEW, corruption.TITLE))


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
    corruption.label_routes(run, rewards)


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
    if run.get("relic_offer") or any((run.get(STATE) or {}).get(key) for key in ("preview", "bargain")):
        return
    players = team or [run]
    if pending_choices.native_choice_pending(players) or pending_choices.mystery_gamble_pending(run):
        return
    options = [HEAL]
    if any(deck_fit.refit_card(player, campaign) is not None for player in players):
        options.append(REFIT)
    for key in card_work.SERVICES:
        if any(card_work.team_plans(players, key, campaign)):
            options.append(key)
    options.extend(bargains.offers(run))
    options.extend(key for key in corruption.SERVICES if corruption.terms(run, key))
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


def _targets(team, preview, seat, game):
    blocked = {code for player in team for code in (player.get(card_work.UPGRADES) or {})}
    if preview["key"] == card_work.UPGRADE:
        blocked.update(str(plan["from"]) for index, plan in enumerate(preview["plans"]) if index != seat and plan)
    return list(card_work.targets(team[seat], preview["key"], game, blocked))


def _show_targets(team, preview, game):
    for seat, player in enumerate(team):
        if preview["ready"][seat]:
            _clear(player)
            continue
        plans = _targets(team, preview, seat, game)
        change = preview["plans"][seat]
        options = [card_work.CONFIRM] if change in plans else []
        if plans and (len(plans) > 1 or not options):
            options.append(card_work.NEXT)
        options.extend((card_work.PASS, card_work.CANCEL))
        card_work.preview(player, change, options, game)


def _start_targets(team, service, game):
    preview = {"key": service, "plans": card_work.team_plans(team, service, game), "ready": [False] * len(team)}
    team[0][STATE]["preview"] = preview
    _show_targets(team, preview, game)


def _choose_target(team, seat, key, game):
    run = team[0]
    preview = run[STATE]["preview"]
    if key == card_work.NEXT:
        plans = _targets(team, preview, seat, game)
        current = preview["plans"][seat]
        if plans:
            index = (plans.index(current) + 1) % len(plans) if current in plans else 0
            preview["plans"][seat] = plans[index]
    elif key == card_work.PASS:
        preview["plans"][seat] = None
        preview["ready"][seat] = True
    else:
        change = preview["plans"][seat]
        if change in _targets(team, preview, seat, game):
            preview["ready"][seat] = True

    if not all(preview["ready"]):
        _show_targets(team, preview, game)
        return
    for index, change in enumerate(preview["plans"]):
        if change and change not in _targets(team, preview, index, game):
            _start_targets(team, preview["key"], game)
            return

    run[STATE].pop("preview", None)
    if not any(preview["plans"]):
        for player in team:
            _clear(player)
        _queue(run, team)
        return
    for player, change in zip(team, preview["plans"]):
        if change:
            card_work.apply(player, preview["key"], change)
        player[STATE] = {**run[STATE], "pending": False, "choice": preview["key"], "card_work": change}
        _clear(player)


def _propose_bargain(team, key):
    host = team[0]
    terms = bargains.terms(key)
    if terms is None or key not in bargains.offers(host):
        raise ValueError("This curse bargain is unavailable.")
    proposal = {"key": key, "terms": list(terms)}
    host[STATE]["bargain"] = proposal
    host["relic_offer"] = {
        "title": bargains.offer_title(proposal) + " · Host review",
        "options": list(bargains.RESPONSES), "rerolls_left": 0,
    }
    host["relic_picks"] = 1


def _reply_bargain(run, team, seat, key):
    proposal = run[STATE].get("bargain") or {}
    if not proposal:
        raise ValueError("This curse bargain is no longer pending.")
    if seat == 0 and key == bargains.AGREE:
        if proposal.get("host_approved"):
            raise ValueError("The teammate still needs to approve this bargain.")
        proposal["host_approved"] = True
        _clear(run)
        guest = team[1]
        guest["relic_offer"] = {
            "title": bargains.offer_title(proposal) + " · Teammate review",
            "options": list(bargains.RESPONSES), "rerolls_left": 0,
        }
        guest["relic_picks"] = 1
        return
    if key == bargains.AGREE:
        if not proposal.get("host_approved"):
            raise ValueError("The host still needs to approve this bargain.")
        service = proposal["key"]
        if list(bargains.terms(service) or ()) != proposal["terms"]:
            raise ValueError("The terms changed. Decline and reopen the rest stop to see the new offer.")
        paid = bargains.accept(team, service)
        run[STATE].pop("bargain")
        for player in team:
            player[STATE] = {**run[STATE], "pending": False, "choice": service, "coins": paid}
            _clear(player)
    else:
        run[STATE].pop("bargain")
        for player in team:
            _clear(player)
        _queue(run, team)


def _review_corruption(team, seat, key):
    lead = team[0]
    state = lead[STATE]
    if key in corruption.SERVICES:
        terms = corruption.terms(lead, key)
        if terms is None:
            raise ValueError("The Reliquary is unavailable.")
        proposal = state["bargain"] = {"key": key, "terms": terms, "host_approved": False}
        recipient = lead
    else:
        proposal = state.get("bargain") or {}
        if proposal.get("key") not in corruption.SERVICES or seat != int(proposal["host_approved"]):
            raise ValueError("The Reliquary review has already closed.")
        if key == corruption.DECLINE:
            _clear(team[seat])
            state.pop("bargain")
            _queue(lead, team)
            return
        if seat == 0 and len(team) == 2:
            _clear(lead)
            proposal["host_approved"] = True
            recipient = team[1]
        else:
            corruption.accept(team, proposal["key"], proposal["terms"])
            state.pop("bargain")
            for player in team:
                player[STATE] = {**state, "pending": False, "choice": proposal["key"]}
                _clear(player)
                label_routes(player, player.get("route_rewards") or {})
            return
    suffix = (" · Host review" if recipient is lead else " · Teammate review") if len(team) == 2 else ""
    recipient["relic_offer"] = {"title": corruption.offer_title(proposal) + suffix,
                                "options": list(corruption.RESPONSES), "rerolls_left": 0}
    recipient["relic_picks"] = 1


def _settle(run, key, team, seat=0):
    import campaign

    player = team[seat]
    offer = player.get("relic_offer") or {}
    if not _pending(run) or not _is_rest(offer) or key not in offer.get("options", ()):
        raise ValueError("This rest stop choice has already closed.")
    if key in corruption.CHOICES:
        _review_corruption(team, seat, key)
        return
    if key == card_work.CANCEL:
        run[STATE].pop("preview", None)
        for member in team:
            _clear(member)
        _queue(run, team)
        return
    if key in card_work.SERVICES:
        _start_targets(team, key, campaign)
        return
    if key in card_work.CHOICES:
        preview = run[STATE].get("preview") or {}
        if "ready" not in preview:
            _start_targets(team, preview.get("key"), campaign)
            return
        _choose_target(team, seat, key, campaign)
        return
    if key in bargains.RESPONSES:
        _reply_bargain(run, team, seat, key)
        return
    if key in bargains.CHOICES:
        if len(team) > 1:
            _propose_bargain(team, key)
            return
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
        if key in CHOICES + bargains.CHOICES + card_work.CHOICES + corruption.CHOICES:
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
        if name == "relic-pick" and value in CHOICES + bargains.CHOICES + bargains.RESPONSES + card_work.CHOICES + corruption.CHOICES:
            if room.phase != "shop" or (seat != 0 and value not in bargains.RESPONSES + corruption.RESPONSES + (card_work.CONFIRM, card_work.CANCEL, card_work.NEXT, card_work.PASS)):
                raise ValueError("The host confirms the team's rest stop choice.")
            paths.require_idle_trade(room)
            _settle(room.players[0], value, room.players, seat)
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
        return key not in CHOICES + bargains.CHOICES + bargains.RESPONSES + card_work.CHOICES + corruption.CHOICES and original_random(run, key)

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
