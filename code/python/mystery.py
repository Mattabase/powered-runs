"""Mystery events attached to optional non-boss encounter routes."""
from functools import wraps
from random import Random

from . import card_work, deck_fit, elite, paths, piece_hunt, rest, rival, tag_workshop

MARK = "powered_mystery_route"
TEAM = "powered_mystery_team"
ACTIVE = "powered_mystery_duel"
PENDING = "powered_mystery_reward"
SAFE = "powered_mystery_safe"
RISK = "powered_mystery_risk"
CASH = "powered_mystery_alchemist_cash"
CHOICES = (SAFE, RISK, CASH)
ACCEPT_RISK = "powered_mystery_accept_risk"
VETO_RISK = "powered_mystery_veto_risk"
ACCEPT_CASH = "powered_mystery_accept_cash"
DECLINE_CASH = "powered_mystery_decline_cash"
RISK_RESPONSES = (ACCEPT_RISK, VETO_RISK, ACCEPT_CASH, DECLINE_CASH)
RISK_TITLE = "Team gamble · "
TITLE = "Mystery reward · "
LABEL = " · Mystery event after win (coins, healing or bonus cards)"
EVENTS = ("Hidden Treasury", "Healing Spring", "Wandering Collector")
SMITH = "Traveling Smith"
ARCHIVE = "Sealed Archive"
MORE_EVENTS = (SMITH, ARCHIVE)
TIMEKEEPER = "Timekeeper's Gift"
ALCHEMIST = "Alchemist's Lab"
NEXT_HAND = "powered_mystery_next_hand"
ALCHEMY_MATERIALS = 20
EVENT_COINS = {"Hidden Treasury": 35, SMITH: 10, ARCHIVE: 19, TIMEKEEPER: 12, ALCHEMIST: 16}


def _mark(run, rewards, workshop=()):
    import content
    import mod_events
    import mod_modes
    import run_timeline

    from . import scout

    run.pop(MARK, None)
    option = mod_events.options().get("powered-runs", {}).get("tag_workshop_service", "varied")
    option = option.removesuffix("_reliquary_off").removesuffix("_expeditions_off")
    if (
        option.endswith("_mystery_off") or run_timeline.is_boss(run)
        or run.get("challenge_level", 0) < 0 or run.get("secret_challenge")
        or mod_modes.fixed_order(run) or content.CHARACTERS[run["character"]].get("engine_deck")
    ):
        return
    elite_mark = run.get(elite.MARK) or {}
    excluded = {
        *workshop,
        *(run.get(scout.SCOUTED) or ()),
        *elite_mark.get("opponents", [elite_mark.get("opponent")]),
        *(run.get("fallen_routes") or ()),
        (run.get(rival.MARK) or {}).get("opponent"),
        (run.get(piece_hunt.MARK) or {}).get("opponent"),
    }
    for opponent in (run.get("routes") or ())[1:]:
        if opponent not in excluded and str(opponent) in rewards:
            run[MARK] = {
                "opponent": opponent, "visit": elite._visit(run),
                "power": 1 if option.endswith("_mystery_standard") else 2,
            }
            return


def _selected(run):
    mark = run.get(MARK) or {}
    if mark.get("visit") == elite._visit(run) and mark["opponent"] == run.get("opponent"):
        return mark
    return None


def _event(run, mark, expanded=False, extra_events=False):
    seed = (run.get("started_at"), mark["visit"], run.get("routes"), mark["opponent"])
    events = EVENTS
    if expanded:
        events += MORE_EVENTS if card_work.strength() else (ARCHIVE,)
    if extra_events:
        events += (TIMEKEEPER, ALCHEMIST) if card_work.strength() else (TIMEKEEPER,)
    return dict(mark, event=Random(repr(seed)).choice(events))


def _label(run, rewards, persist=False, expanded=False, extra_events=False):
    mark = run.get(MARK) or {}
    if mark.get("visit") == elite._visit(run):
        row = rewards.get(str(mark["opponent"]))
        badge = " · Mystery event after win (coins, healing, cards or upgrades)" if expanded else LABEL
        if extra_events:
            badge = " · Mystery event after win (coins, healing, card work or a next-duel bonus)"
        if row and row.get("label") and badge not in row["label"]:
            row["label"] += badge
            if persist:
                row["powered_mystery_label"] = badge


def preview_solo(run, rewards, expanded=False, extra_events=False):
    if run.get("history_mode") != "tag":
        _mark(run, rewards)
        _label(run, rewards, persist=True, expanded=expanded, extra_events=extra_events)


def _award(game, run, active, source, numerator=1, denominator=1, immediate=True, extra_coins=0):
    import content

    event = active["event"]
    power = active["power"]
    notes = {"event": event, "coins": 0, "lp": 0}
    if active.get("pay", True):
        coins = EVENT_COINS.get(event, 15)
        if event == "Healing Spring":
            healed = rest._heal(run, 1100 * power * numerator // denominator)
            run["lp"] += healed
            notes["lp"] = healed
            coins = 10 if healed else 20
        gained = min(coins * power * numerator // denominator + extra_coins,
                     max(0, content.MAX_COINS - run["gold"]))
        run["gold"] += gained
        run["last_gold"] += gained
        run["last_rewards"]["Mystery · " + event] = gained
        notes["coins"] = gained
        if not immediate:
            stats = run.setdefault("stats", {})
            stats["coins_earned"] = stats.get("coins_earned", 0) + gained
    count = numerator // denominator
    if event == ARCHIVE and count:
        _, _, ranked = deck_fit._ranked_cards(run, source or (), len(run["pool"]), game)
        source = [card for _, card, _, _ in sorted(ranked, key=lambda row: -row[0])]
    if event in ("Wandering Collector", ARCHIVE) and source and count:
        if immediate:
            _, choices = rival._choices(game, run, source, count)
        else:
            choices, _ = rival._choices(game, run, source, None)
            if event == ARCHIVE:
                choices = choices[:count]
            else:
                choices = Random(active["duel_id"]).sample(choices, min(count, len(choices)))
        added = [choice[rival.PRIZE] for choice in choices]
        run["pool"].extend(added)
        if immediate and added:
            run["last_reward_cards"].extend(added)
            run["last_reward_card"] = run["last_reward_cards"][0]
        if not immediate:
            notes["cards"] = added
    run.setdefault("last_reward_notes", {})["powered_mystery"] = notes
    return notes


def _queue(run):
    pending = run.get(PENDING)
    if pending and not pending.get("awaiting_teammate") and not run.get("relic_offer"):
        options = [SAFE, RISK]
        if pending["event"] == ALCHEMIST:
            options.append(CASH)
        run["relic_offer"] = {
            "title": TITLE + pending["event"], "options": options, "rerolls_left": 0,
        }
        run["relic_picks"] = 1


def _alchemy(game, player, count, power):
    mode = min(card_work.strength(), power)
    changes = []
    indexes = set()
    if mode:
        for _ in range(count):
            change = card_work._transform(player, game, card_work._legal(player, game), mode, indexes)
            if not change:
                break
            card_work.apply(player, card_work.TRANSFORM, change)
            changes.append(change)
            indexes.add(change["index"])
    return changes


def _current_offer(run, key=None):
    pending = run.get(PENDING)
    offer = run.get("relic_offer") or {}
    return (pending and offer.get("title") == TITLE + pending["event"]
            and (key is None or key in offer.get("options", ())))


def _propose_risk(host, guest, key):
    import content

    if not _current_offer(host, key) or guest.get("relic_offer"):
        raise ValueError("Resolve the queued rewards before proposing a mystery gamble.")
    pending = host[PENDING]
    pending["awaiting_teammate"] = key
    coins = min((EVENT_COINS[ALCHEMIST] + ALCHEMY_MATERIALS) * pending["power"],
                max(0, content.MAX_COINS - host["gold"]))
    host["relic_offer"] = None
    host["relic_picks"] = 0
    guest["relic_offer"] = {
        "title": (RISK_TITLE + pending["event"] if key == RISK
                  else f"Alchemist trade · +{coins} team coins · No transforms"),
        "options": [ACCEPT_RISK, VETO_RISK] if key == RISK else [ACCEPT_CASH, DECLINE_CASH],
        "rerolls_left": 0,
    }
    guest["relic_picks"] = 1


def _claim(game, players, key):
    lead = players[0]
    pending = lead.get(PENDING)
    if not _current_offer(lead, key) and not (pending or {}).get("awaiting_teammate"):
        raise ValueError("This mystery reward has already closed.")
    ratio = (1, 1) if key in (SAFE, CASH, DECLINE_CASH) else (2, 1) if pending["high"] else (1, 2)
    upgrades = (
        card_work.team_plans(players, card_work.UPGRADE, game)
        if pending["event"] == SMITH else [None] * len(players)
    )
    lead["relic_offer"] = None
    lead["relic_picks"] = 0
    for player, upgrade in zip(players, upgrades):
        award = player.pop(PENDING, None)
        if award:
            extra_coins = ALCHEMY_MATERIALS * award["power"] if key == CASH else 0
            notes = _award(game, player, award, award["source"], *ratio, immediate=False, extra_coins=extra_coins)
            notes["choice"] = key
            notes["multiplier"] = ratio[0] / ratio[1]
            if upgrade:
                scale = award["power"] * ratio[0]
                upgrade["atk"] = 100 * scale // ratio[1]
                upgrade["def"] = 75 * scale // ratio[1]
                card_work.apply(player, card_work.UPGRADE, upgrade)
                notes["upgrade"] = {key: upgrade[key] for key in ("from", "atk", "def")}
            if award["event"] == TIMEKEEPER:
                amount = award["power"] * ratio[0] // ratio[1]
                if amount:
                    player[NEXT_HAND] = {"visit": elite._visit(player), "cards": amount}
                notes["opening_cards"] = amount
            if award["event"] == ALCHEMIST and key not in (CASH, DECLINE_CASH):
                notes["transforms"] = _alchemy(game, player, ratio[0] // ratio[1], award["power"])
    for player in players[1:]:
        lead_notes = lead["last_reward_notes"]["powered_mystery"]
        player_notes = player["last_reward_notes"].setdefault("powered_mystery", {})
        player_notes.update(coins=lead_notes["coins"], lp=lead_notes["lp"])
        player["last_gold"] = lead["last_gold"]
        player["last_rewards"] = dict(lead["last_rewards"])


def install(game, choose_rewards=False, expanded_events=False, extra_events=False):
    import approved_relics
    import choice_relics
    import mod_hooks
    import random_cards
    import reward_slots
    import shop_rewards
    from tag_campaign import TagCampaign

    original_setup = mod_hooks.duel_setup
    if getattr(original_setup, "_powered_mystery", False):
        return
    original_reward = reward_slots.prepare
    original_ended = mod_hooks.duel_ended
    original_normalize = shop_rewards.normalize_reward
    original_routes = TagCampaign.routes
    original_view = TagCampaign.view
    original_prepare = TagCampaign.prepare
    original_finish = TagCampaign.finish
    original_choose = choice_relics.choose_relic
    original_moment = mod_hooks.relic_moment
    original_action = TagCampaign.apply
    original_waiting = TagCampaign.choice_waiting
    original_random = random_cards.relic_allowed

    @wraps(original_normalize)
    def normalize(reward):
        result = original_normalize(reward)
        badge = result.get("powered_mystery_label")
        if badge and badge not in result["label"]:
            result["label"] += badge
        return result

    @wraps(original_setup)
    def setup(run, lp, enemy_lp, hand0, hand1, rng=None):
        result = original_setup(run, lp, enemy_lp, hand0, hand1, rng)
        mark = run.get(TEAM) if run.get("history_mode") == "tag" else _selected(run)
        if mark:
            run[ACTIVE] = dict(mark) if "event" in mark else _event(run, mark, expanded_events, extra_events)
        else:
            run.pop(ACTIVE, None)
        opening = run.get(NEXT_HAND) or {}
        if opening.get("visit") == elite._visit(run) and not approved_relics.has(run, "rulebook"):
            own_lp, other_lp, own_hand, enemy_hand = result
            result = own_lp, other_lp, min(mod_hooks.MAX_OPENING_HAND, own_hand + opening["cards"]), enemy_hand
        return result

    @wraps(original_ended)
    def ended(run, *args, **kwargs):
        result = original_ended(run, *args, **kwargs)
        if (run.get(NEXT_HAND) or {}).get("visit") == elite._visit(run):
            run.pop(NEXT_HAND)
        return result

    @wraps(original_reward)
    def reward(run, source, start):
        active = run.pop(ACTIVE, None)
        if active:
            if choose_rewards:
                duel_id = run["duel"]["id"]
                high = Random(f"mystery-reward:{duel_id}").randrange(2) == 1
                run[PENDING] = dict(active, source=list(source or ()), duel_id=duel_id, high=high)
            else:
                _award(game, run, active, source)
        return original_reward(run, source, start)

    @wraps(original_moment)
    def moment(run, when, *args, **kwargs):
        result = original_moment(run, when, *args, **kwargs)
        if when == "shop_opened" and run.get("history_mode") != "tag":
            _queue(run)
        return result

    @wraps(original_choose)
    def choose(run, key, *args, **kwargs):
        if key in CHOICES:
            _claim(game, [run], key)
            return key
        result = original_choose(run, key, *args, **kwargs)
        if run.get("history_mode") != "tag":
            _queue(run)
        return result

    @wraps(original_finish)
    def finish(room, *args, **kwargs):
        result = original_finish(room, *args, **kwargs)
        if room.phase == "shop":
            _queue(room.players[0])
        return result

    @wraps(original_action)
    def action(room, seat, name, value):
        if name == "relic-pick" and value in CHOICES + RISK_RESPONSES:
            if room.phase != "shop" or (seat == 0) != (value in CHOICES):
                raise ValueError("The host chooses the team's mystery reward.")
            paths.require_idle_trade(room)
            host, guest = room.players
            if value in (RISK, CASH):
                _propose_risk(host, guest, value)
                room.try_leave()
                return
            if value in RISK_RESPONSES:
                pending = host.get(PENDING) or {}
                if (not pending.get("awaiting_teammate")
                        or value not in (guest.get("relic_offer") or {}).get("options", ())):
                    raise ValueError("This mystery gamble has already closed.")
                choice = {ACCEPT_RISK: RISK, ACCEPT_CASH: CASH, VETO_RISK: SAFE,
                          DECLINE_CASH: DECLINE_CASH}[value]
                _claim(game, room.players, choice)
                guest["relic_offer"] = None
                guest["relic_picks"] = 0
            else:
                if not _current_offer(host):
                    raise ValueError("This mystery reward has already closed.")
                _claim(game, room.players, value)
            room.shared.update(lp=room.players[0]["lp"], gold=room.players[0]["gold"])
            room.sync()
            room.try_leave()
            return
        result = original_action(room, seat, name, value)
        if seat == 0 and name == "relic-pick" and room.phase == "shop":
            _queue(room.players[0])
        return result

    @wraps(original_waiting)
    def waiting(room, seat):
        return original_waiting(room, seat) or (seat == 0 and bool(room.players[0].get(PENDING)))

    @wraps(original_random)
    def random_relic(run, key):
        return key not in CHOICES + RISK_RESPONSES and original_random(run, key)

    @wraps(original_routes)
    def routes(room, *args, **kwargs):
        result = original_routes(room, *args, **kwargs)
        host, guest = room.players
        _mark(host, host.get("route_rewards") or {}, tag_workshop._current(room).get("opponents", ()))
        guest.pop(MARK, None)
        if host.get(MARK):
            guest[MARK] = dict(host[MARK])
        return result

    @wraps(original_view)
    def view(room, seat):
        result = original_view(room, seat)
        _label(result["run"], result["run"].get("route_rewards") or {},
               expanded=expanded_events, extra_events=extra_events)
        return result

    @wraps(original_prepare)
    def prepare(room):
        selected = next(((run, mark) for run in room.players if (mark := _selected(run))), None)
        if selected:
            event = _event(*selected, expanded_events, extra_events)
            for seat, run in enumerate(room.players):
                run[TEAM] = dict(event, pay=seat == 0)
        try:
            return original_prepare(room)
        finally:
            for run in room.players:
                run.pop(TEAM, None)

    setup._powered_mystery = True
    mod_hooks.duel_setup = setup
    if extra_events:
        mod_hooks.duel_ended = ended
    reward_slots.prepare = reward
    shop_rewards.normalize_reward = normalize
    TagCampaign.routes = routes
    TagCampaign.view = view
    TagCampaign.prepare = prepare
    if choose_rewards:
        mod_hooks.relic_moment = moment
        choice_relics.choose_relic = choose
        TagCampaign.finish = finish
        TagCampaign.apply = action
        TagCampaign.choice_waiting = waiting
        random_cards.relic_allowed = random_relic
