import copy
import random
import sys

sys.path[:0] = ["/game/game", "/game", "/"]
import game_path
game_path.install()

import archetype_relics
import campaign as game
import choice_relics
import content
import deck_slots
import mod_events
import mod_hooks
import reward_slots
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import card_work, mastery, mystery, paths, piece_hunt, rest, tag_workshop


def rejects(call, text):
    try:
        call()
    except ValueError as exc:
        assert text in str(exc), str(exc)
    else:
        raise AssertionError("Expected refusal: " + text)


def new_run():
    run = game.new_run(0, random.Random(145))
    game.auto_deck(run)
    run["stage"] = "shop"
    run["card_marks"] = {}
    return run


def new_tag():
    p = storage.profile()
    p["unlocked"] = list(content.PLAYABLE_IDS)
    room = TagCampaign([0, 1], [copy.deepcopy(p), copy.deepcopy(p)], seed=145)
    room.phase = "shop"
    room.shared["round"] = 2
    room.sync()
    for run in room.players:
        run.update(stage="shop", relic_offer=None, relic_picks=0)
        for key in (mastery.PENDING_ITEM, paths.PENDING, mystery.PENDING, piece_hunt.PENDING, rest.STATE):
            run.pop(key, None)
    return room


def test_transform():
    r = new_run()
    # Use a native card that can be transformed by this deck's real affinity.
    r["selected"] = list(range(len(r["pool"])))
    r["reward_slots"] = {}
    cid = game.BY_NAME["3-Hump Lacooda"]["id"]
    assert cid not in r["guaranteed"]
    index = len(r["pool"])
    r["pool"].append(cid)
    change = card_work.plan(r, card_work.TRANSFORM, game)
    assert change and change["index"] == index
    for field, value in (
        ("golden_cards", [cid]), ("golden_card", cid),
        ("deck_slots", [[[index, cid]], None, None]),
        ("card_marks", {str(cid): 1}), ("guaranteed", [cid]),
        ("card_mods", {str(index): [100, 0]}),
        ("reward_slots", {"pending": True, "indices": [index]}),
    ):
        protected = copy.deepcopy(r)
        protected[field] = value
        assert card_work.plan(protected, card_work.TRANSFORM, game) is None, field
        rejects(lambda: card_work.apply(protected, card_work.TRANSFORM, change), "no longer an eligible spare")
        assert protected["pool"][index] == cid
    card_work.apply(r, card_work.TRANSFORM, change)
    assert r["pool"][index] == change["to"]
    print("PASS transformation protects active/saved/signature/golden/favourite/modified/pending reward cards")


def test_salvage():
    r = new_run()
    r.update(mod_vars={"powered-runs:workshop_pass": 1}, gold=100, pack_ids=[])
    cards = [card for card in game.BY_ID if card not in r["pool"]][:3]
    index = len(r["pool"])
    r["pool"].extend(cards)
    r["deck_slots"] = [[[index + 1, cards[1]]], None, None]
    r["golden_cards"] = [cards[0]]
    r["duel"] = {"id": "workshop-test"}
    r["reward_slots"] = {"pending": True, "indices": [index + 2], "source": [cards[2]], "duel": "workshop-test"}
    r["last_reward_cards"] = [cards[2]]
    r["last_reward_card"] = cards[2]

    def sell(i):
        return mod_events.reward(r, {"ref": "menu:powered-runs:workshop:1", "action": 0, "cards": [i]}, random.Random(1))

    for i in (index, index + 1, index + 2):
        before = copy.deepcopy(r)
        rejects(lambda: sell(i), "cannot be salvaged")
        assert r == before
    r["golden_cards"] = []
    assert sell(index)["traded"] == [cards[0]]
    assert r["gold"] == 125
    assert deck_slots.clean(r, r["deck_slots"]) == [[[index, cards[1]]], None, None]
    assert r["reward_slots"]["indices"] == [index + 1]
    assert reward_slots.reroll(r, 0, random.Random(1)) == cards[2]
    print("PASS protected Workshop sales rejected; real salvage preserves saved deck and reward reroll")


def test_rest_queue_and_trade():
    room = new_tag()
    host = room.players[0]
    host[rest.STATE] = {"pending": True, "visit": [0, 2]}
    key = next(k for k in mastery._regular_pool(host) if k == "urn")
    host["relic_offer"] = {"options": [key], "rerolls_left": 1}
    host["relic_picks"] = 1
    room.shopping["locks"] = ["next", "next"]
    room.apply(0, "relic-pick", key)
    assert room.phase == "shop" and host["relic_offer"]["title"] == rest.TITLE
    assert room.choice_waiting(0)

    room.trade["status"] = "select"
    for pick in (rest.HEAL, next(iter(paths.CHOICES)), mystery.SAFE):
        before = copy.deepcopy(room.players)
        rejects(lambda: room.apply(0, "relic-pick", pick), "Finish the card trade")
        assert room.players == before
    room.trade["status"] = "idle"
    # Older/native rooms can carry null here after a relic pick.
    room.shared["relic_locks"] = None
    room.sync()
    room.apply(0, "relic-pick", rest.HEAL)
    assert room.shared["relic_locks"] == []
    assert not host[rest.STATE]["pending"] and room.phase == "draft"
    stale = copy.deepcopy(host)
    stale[rest.STATE] = {"pending": True, "visit": [0, 1]}
    stale["relic_offer"] = None
    rest._queue(stale)
    assert not stale[rest.STATE]["pending"] and stale["relic_offer"] is None
    print("PASS pending rest prevents early leaving; all custom choices honour native trade lock")


def test_healing():
    room = new_tag()
    if "relic_atlas_heart_reservoir" in content.ARTIFACTS:
        room.shared.update(artifacts=["relic_atlas_heart_reservoir"], lp=8000)
        room.sync()
        assert archetype_relics.healing_limit(room.players[0]) == 12000
        assert rest._heal(room.players[0], 2000) == 2000
        tag_workshop._pay(room, {"heal": 1500})
        assert room.shared["lp"] == 9500
    else:
        original = archetype_relics.healing_limit
        try:
            archetype_relics.healing_limit = lambda run: 12000
            room.shared.update(artifacts=[], lp=8000)
            room.sync()
            assert rest._heal(room.players[0], 2000) == 2000
            tag_workshop._pay(room, {"heal": 1500})
            assert room.shared["lp"] == 9500
        finally:
            archetype_relics.healing_limit = original
    print("PASS rest and Workshop use native extensible healing cap")


def test_starters():
    r = new_run()
    pool = mastery._regular_pool(r)
    assert len(pool) > 24
    def draw(seed):
        x = copy.deepcopy(r)
        assert mastery._offer(x, mastery.REGULAR_TITLE, pool, 24, random.Random(seed))
        shown = x["relic_offer"]["options"]
        assert len(shown) == len(set(shown)) == 24
        assert set(shown) <= set(pool) and not set(shown) & set(mastery.ITEMS)
        return shown
    a, b = draw(1), draw(2)
    assert a == draw(1) and a != b
    assert a != pool[:24]
    mastery._offer(r, mastery.REGULAR_TITLE, pool, 24, random.Random(1))
    r["relic_picks"] = 1
    taken = r["relic_offer"]["options"][0]
    r["artifacts"].append(taken)
    choice_relics.relic_gained(r, taken, random.Random(3))
    after = r["relic_offer"]["options"]
    assert taken not in after and set(a[1:]) <= set(after) and len(after) == 24
    print("PASS seeded weighted legal relic offers; teammate acquisition replaces only invalid choices")


assert not mod_hooks.problems, mod_hooks.problems
test_transform()
test_salvage()
test_rest_queue_and_trade()
test_healing()
test_starters()
print("PASS all native regression groups")
def test_manual_rest_targets():
    room = new_tag()
    host, guest = room.players
    for player in room.players:
        game.fill_picks(player)
        game.auto_deck(player)
    host[rest.STATE] = {"pending": True, "visit": [0, 2]}
    rest._queue(host, room.players)
    room.apply(0, "relic-pick", card_work.UPGRADE)
    assert card_work.CONFIRM in guest["relic_offer"]["options"]
    default = host[rest.STATE]["preview"]["plans"][1]
    room.apply(1, "relic-pick", card_work.NEXT)
    chosen = host[rest.STATE]["preview"]["plans"][1]
    assert chosen != default
    room.apply(0, "relic-pick", card_work.PASS)
    assert room.phase == "shop" and not host.get(card_work.UPGRADES)
    room = TagCampaign.restore(room.checkpoint())
    host, guest = room.players
    assert host[rest.STATE]["preview"]["ready"] == [True, False]
    assert not guest.get(card_work.UPGRADES)
    room.apply(1, "relic-pick", card_work.CONFIRM)
    assert host[rest.STATE]["card_work"] is None
    assert guest[rest.STATE]["card_work"] == chosen
    assert str(chosen["from"]) in guest[card_work.UPGRADES]
    rejects(lambda: room.apply(1, "relic-pick", card_work.CONFIRM), "already closed")
    print("PASS guest changes own target, host passes, checkpoint preserves consent and reward settles once")


test_manual_rest_targets()

def test_cancel_manual_rest():
    room = new_tag()
    host, guest = room.players
    for player in room.players:
        game.fill_picks(player)
        game.auto_deck(player)
    host[rest.STATE] = {"pending": True, "visit": [0, 2]}
    rest._queue(host, room.players)
    room.apply(0, "relic-pick", card_work.UPGRADE)
    room.apply(1, "relic-pick", card_work.CONFIRM)
    room.apply(0, "relic-pick", card_work.CANCEL)
    assert host["relic_offer"]["title"] == rest.TITLE and not guest["relic_offer"]
    assert all(not run.get(card_work.UPGRADES) for run in room.players)
    room.apply(0, "relic-pick", card_work.UPGRADE)
    room.apply(1, "relic-pick", card_work.PASS)
    room.apply(0, "relic-pick", card_work.PASS)
    assert host["relic_offer"]["title"] == rest.TITLE and not guest["relic_offer"]
    assert host[rest.STATE]["pending"] and all(not run.get(card_work.UPGRADES) for run in room.players)
    print("PASS cancel drops an already approved target; double pass keeps the stop available")


test_cancel_manual_rest()

def test_tag_bargain_consent():
    from mods.m_powered_runs import bargains
    room = new_tag()
    host, guest = room.players
    host[rest.STATE] = {"pending": True, "visit": [0, 2]}
    starting = room.shared["gold"]
    rest._queue(host, room.players)
    room.apply(0, "relic-pick", bargains.BLOOD)
    proposal = host[rest.STATE]["bargain"]
    assert host["relic_offer"]["title"] == bargains.offer_title(proposal) + " · Host review"
    assert not guest["relic_offer"]
    room.apply(0, "relic-pick", bargains.AGREE)
    assert guest["relic_offer"]["title"] == bargains.offer_title(proposal) + " · Teammate review"
    assert not host["relic_offer"]
    assert room.shared["gold"] == starting and all(bargains.STATE not in run for run in room.players)
    rejects(lambda: room.apply(0, "relic-pick", bargains.AGREE), "already closed")
    room.apply(1, "relic-pick", bargains.DECLINE)
    assert room.shared["gold"] == starting and host["relic_offer"]["title"] == rest.TITLE
    room.apply(0, "relic-pick", bargains.BLOOD)
    room.apply(0, "relic-pick", bargains.AGREE)
    room = TagCampaign.restore(room.checkpoint())
    room.apply(1, "relic-pick", bargains.AGREE)
    assert room.shared["gold"] == starting + proposal["terms"][0]
    assert all(run[bargains.STATE]["player_lp"] == proposal["terms"][1] for run in room.players)
    rejects(lambda: room.apply(1, "relic-pick", bargains.AGREE), "already closed")
    print("PASS shared bargain waits for consent, discloses terms, survives restore and pays once")


test_tag_bargain_consent()

def test_shared_assault():
    from mods.m_powered_runs import relay
    contract = {"mode": "shared_assault", "coins": 50}
    own = [{"kind": relay.OWN_ATTACK, "attack_seat": seat} for seat in (0, 1)]
    handoff = {"kind": relay.EVENT, "setup_seat": 0, "attack_seat": 1}
    assert relay.reward(contract, own) == 0
    assert relay.reward(contract, [handoff, handoff, own[1]]) == 0
    assert relay.reward(contract, [handoff, own[0], own[0]]) == 50
    assert relay.reward({"mode": "round_trip", "coins": 50}, [handoff, *own]) == 0
    print("PASS Shared Assault requires a handoff and a valid attack from both players")


test_shared_assault()

def test_team_mystery_veto():
    for reply, multiplier in ((mystery.VETO_RISK, 1), (mystery.ACCEPT_RISK, 2)):
        room = new_tag()
        starting = room.shared["gold"]
        for seat, player in enumerate(room.players):
            player.update(last_gold=0, last_rewards={}, last_reward_notes={})
            player[mystery.PENDING] = {
                "event": "Hidden Treasury", "source": [], "duel_id": "consent",
                "high": True, "power": 2, "pay": seat == 0,
            }
        mystery._queue(room.players[0])
        room.apply(0, "relic-pick", mystery.RISK)
        assert room.shared["gold"] == starting
        room = TagCampaign.restore(room.checkpoint())
        assert not room.players[0]["relic_offer"]
        room.apply(1, "relic-pick", reply)
        assert room.shared["gold"] == starting + 70 * multiplier
        assert all(not player.get(mystery.PENDING) and not player["relic_offer"] for player in room.players)
        rejects(lambda: room.apply(1, "relic-pick", reply), "already closed")
    print("PASS a Tag mystery gamble waits for the guest and pays the accepted reward once")


test_team_mystery_veto()

def test_signature_quick_start():
    run = new_run()
    mage, fissure, support = [game.BY_NAME[name]["id"] for name in (
        "Dark Magician", "Fissure", "Dark Magic Attack"
    )]
    run["guaranteed"] = [mage]
    run["pool"] = [mage] + [card for card in run["pool"] if card not in (mage, fissure, support)]
    game.auto_deck(run)
    index = len(run["pool"])
    run["pool"].extend([fissure, support])
    run["selected"].append(index)
    before = list(run["pool"])
    assert game.validate(run) is None
    assert mastery._signature_deck(game, run)
    assert game.validate(run) is None and 0 in run["selected"]
    assert index + 1 in run["selected"] and run["pool"] == before
    print("PASS Signature Quick Start prefers an owned named-support card without adding cards")


test_signature_quick_start()

def test_signature_mode_entry_points():
    profile = storage.profile()
    try:
        updated = copy.deepcopy(profile)
        updated[mastery.PROFILE_KEY] = {mastery._key(seat): {"quick-start-unlock": 2} for seat in (0, 1)}
        storage.write(storage.ROOT / "profile.json", updated)
        options = mod_events.options()["powered-runs"]
        previous_mode = options["mastery_quick_start"]
        options["mastery_quick_start"] = "signature"
        try:
            solo = game.new_run(0, random.Random(103))
            assert solo[mastery.RUN_KEY]["quick"] and "signature_support" in solo[mastery.RUN_KEY]
            room = TagCampaign([0, 1], [updated, updated], seed=104)
            assert all(run[mastery.RUN_KEY]["quick"] and "signature_support" in run[mastery.RUN_KEY]
                       and game.validate(run) is None for run in room.players)
        finally:
            options["mastery_quick_start"] = previous_mode
    finally:
        storage.write(storage.ROOT / "profile.json", profile)
    print("PASS Signature Quick Start runs from Solo and both Tag new-run entry points")


test_signature_mode_entry_points()

def test_tag_bank_consent():
    from mods.m_powered_runs import bank
    cfg = mod_events.options()["powered-runs"]
    before = dict(cfg)
    cfg.update(bank_tag="25", bank_cap="150")
    local = storage.profile()
    try:
        for agree in (False, True):
            room = new_tag()
            room.shared["gold"] = 120
            room.sync()
            for profile in room.profiles:
                profile.pop(bank.BANK, None)
            host, guest = room.players
            room.shopping["locks"] = ["next", "next"]
            room.try_leave()
            assert room.phase == "shop" and room.shared["gold"] == 120
            assert "Spend 50 team coins" in guest["relic_offer"]["title"]
            room.apply(0, "relic-pick", bank.AGREE)
            assert room.shared["gold"] == 120 and all(p.get(bank.BANK) is None for p in room.profiles)
            room = TagCampaign.restore(room.checkpoint())
            room.apply(1, "relic-pick", bank.AGREE if agree else bank.DECLINE)
            assert room.phase == "draft"
            assert room.shared["gold"] == (70 if agree else 120)
            for seat, profile in enumerate(room.profiles):
                summary = bank._account(profile)
                assert summary["coins"] == (25 if agree else 0), summary
                for receipt in bank._ledger(profile)["deposits"]:
                    assert receipt.endswith(f":{seat}")
            rejects(lambda: room.apply(1, "relic-pick", bank.AGREE), "already closed")
            if agree:
                for seat in (0, 1):
                    with room.scope(seat):
                        upcoming = game.new_run(seat, random.Random(510 + seat))
                        assert upcoming[bank.PAYOUT]["coins"] == 25
                        storage.record_run_start(upcoming)
                        storage.record_run_start(upcoming)
                        assert bank.PAYOUT not in game.new_run(seat, random.Random(530 + seat))
                    if seat == 0:
                        assert bank._account(room.profiles[1])["coins"] == 25
            assert storage.profile().get(bank.BANK) == local.get(bank.BANK)
    finally:
        cfg.clear()
        cfg.update(before)
    print("PASS Tag Bank consent persists, spends once and isolates both accounts")


test_tag_bank_consent()

def test_alchemist_cash():
    for team, veto in ((False, False), (True, False), (True, True)):
        room = new_tag() if team else None
        players = room.players if team else [new_run()]
        start_gold = players[0]["gold"]
        originals = [run["pool"][:] for run in players]
        for seat, player in enumerate(players):
            player.update(last_gold=0, last_rewards={}, last_reward_notes={}, relic_offer=None)
            player[mystery.PENDING] = {
                "event": mystery.ALCHEMIST, "source": [], "duel_id": "cash",
                "high": True, "power": 2, "pay": seat == 0,
            }
        mystery._queue(players[0])
        if team:
            room.apply(0, "relic-pick", mystery.CASH)
            assert room.shared["gold"] == start_gold
            room.apply(1, "relic-pick", mystery.DECLINE_CASH if veto else mystery.ACCEPT_CASH)
        else:
            choice_relics.choose_relic(players[0], mystery.CASH)
        assert players[0]["gold"] == start_gold + (32 if veto else 72)
        assert originals == [run["pool"] for run in players]
        assert all(mystery.PENDING not in player for player in players)
    print("PASS Alchemist cash trades away transforms for one wallet award in Solo and Tag")


test_alchemist_cash()

def test_toolbox_quick_start():
    run = new_run()
    fissure, alternative = [game.BY_NAME[name]["id"] for name in ("Fissure", "Smashing Ground")]
    run["pool"] = [run["pool"][i] for i in run["selected"] if run["pool"][i] not in (fissure, alternative)]
    run["pool"].extend((fissure, fissure, alternative))
    run["selected"] = list(range(len(run["pool"]) - 1))
    before = run["pool"][:]
    assert game.validate(run) is None
    assert mastery._toolbox_deck(game, run) == 1
    assert game.validate(run) is None and run["pool"] == before
    assert len([i for i in run["selected"] if run["pool"][i] == fissure]) == 1
    assert len(before) - 1 in run["selected"]
    profile = storage.profile()
    options = mod_events.options()["powered-runs"]
    previous = options["mastery_quick_start"]
    try:
        updated = copy.deepcopy(profile)
        updated[mastery.PROFILE_KEY] = {mastery._key(seat): {"toolbox-unlock": 2} for seat in (0, 1)}
        storage.write(storage.ROOT / "profile.json", updated)
        options["mastery_quick_start"] = "toolbox"
        solo = game.new_run(0, random.Random(105))
        room = TagCampaign([0, 1], [updated, updated], seed=106)
        assert all(run[mastery.RUN_KEY]["quick"] and "toolbox_swaps" in run[mastery.RUN_KEY]
                   and game.validate(run) is None for run in [solo, *room.players])
    finally:
        options["mastery_quick_start"] = previous
        storage.write(storage.ROOT / "profile.json", profile)
    print("PASS Toolbox swaps one duplicate for a different owned card and runs in Solo and Tag")


test_toolbox_quick_start()

def test_paid_deck_fit_reroll():
    mage, support, ordinary = [game.BY_NAME[name]["id"] for name in (
        "Dark Magician", "Dark Magic Attack", "Fissure"
    )]
    cfg = mod_events.options()["powered-runs"]
    previous = cfg["deck_fit_slots"]
    def stage(run, source):
        run.update(pool=[mage, ordinary], selected=[0], pack_ids=[], stage="shop",
                   duel={"id":"fit-reroll"}, last_reward_cards=[ordinary], last_reward_card=ordinary)
        run["reward_slots"] = {"duel":"fit-reroll", "indices":[1], "source":source, "pending":True}
    try:
        cfg["deck_fit_slots"] = "3"
        solo = new_run()
        solo["gold"] = 30
        stage(solo, [ordinary, support])
        assert reward_slots.reroll(solo, 0, random.Random(1)) == support
        assert solo["gold"] == 15 and solo["pool"] == [mage, support]
        assert solo["reward_slots"]["source"] == [ordinary, support]
        assert reward_slots.reroll(solo, 0, random.Random(1)) == ordinary
        assert solo["gold"] == 0
        before = copy.deepcopy(solo)
        rejects(lambda: reward_slots.reroll(solo, 0, random.Random(1)), "Not enough coins")
        assert solo == before

        room = new_tag()
        room.shared["gold"] = 70
        room.sync()
        for run in room.players:
            stage(run, [ordinary, support])
        assert room.apply(1, "reward-reroll", 0) == support
        assert room.shared["gold"] == 55 and room.players[0]["pool"] == [mage, ordinary]
        room = TagCampaign.restore(room.checkpoint())
        assert room.players[1]["pool"] == [mage, support]
        assert room.apply(0, "reward-reroll", 0) == support and room.shared["gold"] == 40

        cfg["deck_fit_slots"] = "0"
        stage(solo, [ordinary, support])
        solo["gold"] = 30
        assert reward_slots.reroll(solo, 0, random.Random(1)) == ordinary
        assert solo["gold"] == 15
    finally:
        cfg["deck_fit_slots"] = previous
    print("PASS paid rerolls prefer legal support, keep native charges and fallback, and isolate Tag cards")


test_paid_deck_fit_reroll()

def test_forge_rechecks_after_paid_reroll():
    import approved_relics
    from mods.m_powered_runs import forge_rewards, rival
    mage, support, alternative, ordinary = [game.BY_NAME[name]["id"] for name in (
        "Dark Magician", "Dark Magic Attack", "Thousand Knives", "Fissure"
    )]
    run = new_run()
    run.update(pool=[mage, ordinary], selected=[0], pack_ids=[], stage="shop", gold=40,
               duel={"id":"forge-refresh"}, last_reward_cards=[ordinary], last_reward_card=ordinary)
    run["reward_slots"] = {"duel":"forge-refresh", "indices":[1], "source":[support], "pending":True}
    original_limit = approved_relics.card_limit
    try:
        approved_relics.card_limit = lambda run, card: 1 if card == support else original_limit(run, card)
        run[forge_rewards.PENDING], _ = rival._choices(game, run, [support, alternative], None)
        assert reward_slots.reroll(run, 0, random.Random(5)) == support
        reward_slots.accept(run)
        shown = run["reward_slots"]["choices"]
        assert [choice[rival.PRIZE] for choice in shown[:-1]] == [alternative]
        assert shown[-1]["id"] == forge_rewards.SKIP
        reward_slots.accept(run, 0)
        assert run["pool"] == [mage, support, alternative] and run["gold"] == 25
    finally:
        approved_relics.card_limit = original_limit
    print("PASS Forge picker revalidates copy limits changed by a paid reroll")


test_forge_rechecks_after_paid_reroll()

def test_mastery_opening_choice():
    profile = storage.profile()
    config = mod_events.options()["powered-runs"]
    defaults = dict(config)
    try:
        mastered = copy.deepcopy(profile)
        mastered[mastery.PROFILE_KEY] = {mastery._key(seat): {"opening-unlock": 2} for seat in (0, 1)}
        storage.write(storage.ROOT / "profile.json", mastered)
        config.update(mastery_quick_start="choose_style", starting_relics="choose_one",
                      millennium_starters="mixed", mastery_pace="generous_paths_off")
        solo = game.new_run(0, random.Random(152))
        assert solo["relic_offer"]["title"] == mastery.REGULAR_TITLE
        choice_relics.choose_relic(solo, solo["relic_offer"]["options"][0])
        assert solo["relic_offer"]["title"] == mastery.ITEM_TITLE
        choice_relics.choose_relic(solo, solo["relic_offer"]["options"][0])
        assert solo["relic_offer"]["title"] == mastery.QUICK_TITLE
        relics = solo["artifacts"][:]
        pool = solo["pool"][:]
        choice_relics.choose_relic(solo, "powered_quick_signature")
        assert solo[mastery.RUN_KEY]["opening_style"] == "signature"
        assert solo["artifacts"] == relics and solo["pool"] == pool and game.validate(solo) is None

        config.update(starting_relics="off", millennium_starters="off")
        room = TagCampaign([0, 1], [mastered, mastered], seed=155)
        assert all(player["relic_offer"]["title"] == mastery.QUICK_TITLE for player in room.players)
        room.apply(0, "relic-pick", "powered_quick_signature")
        room = TagCampaign.restore(room.checkpoint())
        assert "powered_quick_signature" in room.players[1]["relic_offer"]["options"]
        room.apply(1, "relic-pick", "powered_quick_toolbox")
        assert [player[mastery.RUN_KEY]["opening_style"] for player in room.players] == ["signature", "toolbox"]
        assert all(not player["relic_offer"] and game.validate(player) is None for player in room.players)
    finally:
        config.clear()
        config.update(defaults)
        storage.write(storage.ROOT / "profile.json", profile)
    print("PASS mastery style follows starter relic and Millennium picks and each Tag seat can choose independently after restore")


test_mastery_opening_choice()


def test_tablet():
    from mods.m_powered_runs import tablet, millennium_settings

    assert millennium_settings.parse("items_combos_off_caches_off") == ("items", 0, 0, "freeform")
    assert millennium_settings.parse("mixed_combos_standard_fusion_fixed") == ("mixed", 1, 1, "fixed")
    opts = mod_events.options()["powered-runs"]
    old = opts["millennium_starters"]
    try:
        opts["millennium_starters"] = "mixed"
        run = new_run()
        run["artifacts"] = list(mastery.ITEMS)
        run["relic_offer"] = None
        assert len(tablet.candidates(run)) == 21
        rejects(lambda: tablet.preview({**run, "artifacts": [mastery.ITEMS[0]]}, tablet.PREFIX + "pair_01"),
                "unavailable")
        tablet.queue([run])
        recipes = ["pair_01", "bind_2", "bind_3", "bind_4", "bind_5", "bind_6"]
        for recipe in recipes:
            choice_relics.choose_relic(run, tablet.PREFIX + recipe)
            choice_relics.choose_relic(run, tablet.APPROVE_PREFIX + recipe)
            choice_relics.choose_relic(run, tablet.APPROVE_PREFIX + recipe)
        assert not tablet.candidates(run)
        assert [entry["id"] for entry in run[tablet.RESULTS]] == list(tablet.FREE_RESULTS)
        assert len(run[tablet.STATE]["steps"]) == 6 and run["artifacts"] == list(mastery.ITEMS)
        assert tablet._setup(run, 5000, 8000, 5, 5) == (5900, 6900, 7, 5)
        run.update(gold=100, lp=1000)
        tablet._settle(run, True, True)
        after = run["gold"], run["lp"]
        assert after[0] == 128 and after[1] > 1000
        tablet._settle(run, True, True)
        assert (run["gold"], run["lp"]) == after

        opts["millennium_starters"] = "mixed_fusion_fixed"
        room = new_tag()
        room.shared["artifacts"] = list(mastery.ITEMS)
        room.sync()
        for player in room.players:
            player["relic_offer"] = None
        tablet.queue(room.players)
        assert tablet.PREFIX + "crown" not in tablet.candidates(room.players[0])
        deferred = TagCampaign.restore(room.checkpoint())
        deferred.apply(0, "relic-pick", tablet.PREFIX + "arsenal")
        declined = TagCampaign.restore(deferred.checkpoint())
        declined.apply(1, "relic-pick", tablet.CANCEL)
        declined.apply(1, "relic-pick", tablet.APPROVE_PREFIX + "arsenal")
        assert not declined.players[0][tablet.STATE]["steps"]
        assert tablet.PROPOSAL not in declined.players[0] and not declined.players[1]["relic_offer"]
        assert declined.players[0][tablet.VISIT] == tablet._visit(declined.players[0])
        for recipe in ("oath", "fortune", "arsenal", "crown", "sanctuary", "eye"):
            room.apply(0, "relic-pick", tablet.PREFIX + recipe)
            room.apply(0, "relic-pick", tablet.APPROVE_PREFIX + recipe)
            assert room.players[0][tablet.PROPOSAL]["recipe"] == tablet.PREFIX + recipe
            room = TagCampaign.restore(room.checkpoint())
            room.apply(1, "relic-pick", tablet.APPROVE_PREFIX + recipe)
            room.apply(1, "relic-pick", tablet.APPROVE_PREFIX + recipe)
        assert len(room.players[0][tablet.STATE]["steps"]) == 6
        assert tablet.STATE not in room.players[1]
        assert room.shared["artifacts"] == list(mastery.ITEMS)
        assert not tablet.candidates(room.players[0])
        expected = [tablet.FIXED_RESULTS[tablet.PREFIX + recipe] for recipe in ("oath", "fortune", "arsenal", "crown", "sanctuary", "eye")]
        assert [entry["id"] for entry in room.view(0)["run"][tablet.RESULTS]] == expected
        assert [entry["id"] for entry in room.view(1)["run"][tablet.RESULTS]] == expected
    finally:
        opts["millennium_starters"] = old
    print("PASS Tablet six freeform powers, fixed out-of-order recipes, exact consent across restore, replay, and capstone")


test_tablet()
