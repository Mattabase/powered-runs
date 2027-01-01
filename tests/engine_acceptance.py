"""Validate Bank receipts and payout reporting in the installed campaign engine."""
from pathlib import Path
from random import Random
from copy import deepcopy
import sys

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import campaign
import choice_relics
import mod_events
import storage
from mods.m_powered_runs import bank
from tag_campaign import TagCampaign

cfg = mod_events.options()["powered-runs"]
cfg.update(starting_relics="off", millennium_starters="off", mastery_pace="generous_paths_off",
           victory_coins="30", boss_coins="40", bank_cap="150", bank_tag="off")
profile_path = storage.ROOT / "profile.json"
profile = storage.profile()
profile.pop(bank.BANK, None)
storage.write(profile_path, profile)

original = {"stage":"shop", "gold":123, "lp":8000, "started_at":111, "character":0, "_save_slot":1}
request = {"ref":"menu:powered-runs:bank:2", "action":0}
interrupted = deepcopy(original)
assert mod_events.reward(interrupted, request, Random(1))["banked"] == 50
assert interrupted["gold"] == 73
resumed = deepcopy(original)
mod_events.reward(resumed, request, Random(1))
assert resumed["gold"] == 73 and bank._account(storage.profile())["coins"] == 50

# The run file exists but record_run_start had not yet committed the claim.
candidate = campaign.new_run(0, Random(30), easy=True)
candidate["_save_slot"] = 1
campaign.save(candidate)
assert bank._account(storage.profile())["coins"] == 50
resumed = campaign.load_run(1)
assert resumed["gold"] == candidate["gold"]
assert bank._account(storage.profile())["coins"] == 0
assert campaign.load_run(1)["gold"] == candidate["gold"]
storage.record_run_start(resumed)
assert bank._account(storage.profile())["coins"] == 0

for mode in ("solo", "tag"):
    if mode == "solo":
        run = campaign.new_run(0, Random(120), easy=True)
        campaign.fill_picks(run)
        run.update(stage="duel", opponent=run["routes"][0], duel={"id":"settlement-solo"})
        before = run["gold"]
        campaign.finish_duel(run, {"protocol":1,"id":"settlement-solo","winner":0,"lp":8000}, Random(10))
        assert run["last_rewards"]["Campaign rule bonuses"] == 30
        assert run["last_gold"] == run["gold"] - before
    else:
        profile = storage.profile()
        room = TagCampaign([0,1], [profile,profile], seed=649, easy=True)
        before = room.shared["gold"]
        room.phase = "duel"
        for seat, run in enumerate(room.players):
            campaign.fill_picks(run)
            run.update(stage="duel", opponent=run["routes"][seat], duel={"id":f"settlement-tag-{seat}"})
        room.finish(0, 8000, [])
        assert all(run["last_rewards"]["Campaign rule bonuses"] == 30 for run in room.players)
        assert all(run["last_gold"] == room.shared["gold"] - before for run in room.players)

print("Solo interrupted deposit/claim recovery, replay handling, and Solo/Tag coin scorecards passed.")

import reward_slots
from mods.m_powered_runs import card_work, forge_rewards, paths, rest, rival

cfg.update(mastery_pace="generous", deck_fit_slots="3", rival_rematches="on",
           tag_workshop="off", tag_workshop_service="rich_mystery_off")
mage = campaign.BY_NAME["Dark Magician"]["id"]
support = campaign.BY_NAME["Dark Magic Attack"]["id"]
other = campaign.BY_NAME["Thousand Knives"]["id"]
for rank, index, count in ((1, 0, 1), (2, 0, 2), (3, 2, 3)):
    solo = campaign.new_run(0, Random(120), easy=True)
    solo.update(round=index, relic_offer=None, relic_picks=0)
    solo.pop(paths.PENDING, None)
    solo[paths.STATE] = {"key":"forge","rank":rank}
    campaign.routes(solo, Random(10))
    solo["pool"].append(mage)
    solo["selected"].append(len(solo["pool"])-1)
    solo.update(stage="duel", opponent=solo["routes"][0],
                duel={"id":f"forge-{rank}","round":index,"enemy_deck":[support,other]})
    campaign.finish_duel(solo, {"protocol":1,"id":f"forge-{rank}","winner":0,"lp":8000}, Random(11))
    if solo.get(forge_rewards.PENDING):
        reward_slots.accept(solo)
        reward_slots.accept(solo, 0)
    assert len(solo["last_reward_cards"]) == count, (rank, solo["last_reward_cards"])
    assert not solo["reward_slots"].get("pending") or len(solo["reward_slots"]["indices"]) == count
    assert bool(solo.get(card_work.UPGRADES)) == (rank == 3)

profile = storage.profile()
for rival_seat in (0, 1):
    tag = TagCampaign([0,1], [profile,profile], seed=649, easy=True)
    tag.shared["round"] = 1
    tag.sync()
    tag.routes()
    tag.phase = "duel"
    for seat, run in enumerate(tag.players):
        campaign.fill_picks(run)
        run.update(stage="duel", opponent=run["routes"][seat], relic_offer=None, relic_picks=0,
                   duel={"id":f"rival-{seat}","round":1,"enemy_deck":[support,other]})
        run.pop(paths.PENDING, None)
        if seat == rival_seat:
            run[rival.ACTIVE] = {"lp":1000,"choices":6,"loop":0,"round":1,"opponent":run["opponent"]}
    tag.finish(0, 8000, [])
    assert tag.players[rival_seat]["reward_slots"]["pending"]
    assert not tag.players[0].get("relic_offer")
    assert tag.players[0][rest.STATE]["pending"]
    tag = TagCampaign.restore(tag.checkpoint())
    before = len(tag.players[rival_seat]["pool"])
    tag.apply(rival_seat, "reward-accept", 0)
    assert len(tag.players[rival_seat]["pool"]) == before + 1
    assert tag.players[0]["relic_offer"]["title"] == rest.TITLE
    cfg["mastery_pace"] = "generous_paths_off"
    tag.apply(0, "relic-pick", rest.HEAL)
    assert not tag.players[0][rest.STATE]["pending"]
    cfg["mastery_pace"] = "generous"

print("Forge rank bonuses and queued Rival Rematch/Rest continuity passed for both Tag seats.")

for rank, index, count in ((2, 0, 2), (3, 2, 3)):
    cfg["mastery_pace"] = "generous"
    team = TagCampaign([0,1], [profile,profile], seed=649, easy=True)
    team.shared["round"] = index
    team.sync()
    team.routes()
    team.phase = "duel"
    for seat, run in enumerate(team.players):
        campaign.fill_picks(run)
        run["pool"].append(mage)
        run["selected"].append(len(run["pool"])-1)
        run[paths.STATE] = {"key":"forge","rank":rank}
        run.update(stage="duel", opponent=run["routes"][min(seat,len(run["routes"])-1)],
                   duel={"id":f"forge-tag-{seat}","round":index,"enemy_deck":[support,other]})
    team.finish(0, 8000, [])
    for seat, run in enumerate(team.players):
        if run.get(forge_rewards.PENDING):
            team.apply(seat, "reward-accept", None)
            team.apply(seat, "reward-accept", 0)
    assert all(len(run["last_reward_cards"]) == count for run in team.players)
    if rank == 3:
        first, second = (set(run.get(card_work.UPGRADES, ())) for run in team.players)
        assert first and second and first.isdisjoint(second), (first, second)

print("Both Tag decks receive distinct Forge boss upgrades and legal fitting cards.")

# A reopened Solo Rest choice may predate the release that is loading it.
for separator in ("\u00b7", "\u00c2\u00b7"):
    solo = campaign.new_run(0, Random(172), easy=True)
    solo.update(stage="shop", round=2, lp=5000, relic_picks=1,
                relic_offer={"title": f"Rest stop {separator} Choose one", "options": [rest.HEAL]})
    solo[rest.STATE] = {"visit": [0, 2], "pending": True}
    choice_relics.choose_relic(solo, rest.HEAL)
    assert not solo[rest.STATE]["pending"] and solo["lp"] > 5000
    try:
        choice_relics.choose_relic(solo, rest.HEAL)
    except ValueError:
        pass
    else:
        raise AssertionError("The reopened Solo Rest choice was accepted twice")
print("Reopened Solo rest offers recognize both saved titles and settle exactly once.")
