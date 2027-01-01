"""Disposable campaign-engine checks for the scouting and elite-risk milestone."""
import sys
from pathlib import Path
from random import Random

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import campaign
import mod_events
import storage
from mods.m_powered_runs import elite, scout
from tag_campaign import TagCampaign

opts = mod_events.options()["powered-runs"]
opts.update(starting_relics="off", millennium_starters="off", mastery_pace="generous_paths_off")
profile = storage.profile()


def ready_tag(seed=649):
    tag = TagCampaign([0, 1], [profile, profile], seed=seed, easy=True)
    for run in tag.players:
        campaign.fill_picks(run)
        campaign.auto_deck(run)
    return tag


def settle(run, opponent, key, winner=0):
    run.update(stage="duel", opponent=opponent, duel={"id":key})
    campaign.finish_duel(run, {"protocol":1, "id":key, "winner":winner, "lp":8000}, Random(12))


solo = campaign.new_run(0, Random(120), easy=True)
campaign.fill_picks(solo)
campaign.routes(solo, Random(13))
choice = solo[scout.SCOUT]
assert len(choice["following"]) == 2
assert "Scout after a win" in solo["route_rewards"][str(choice["opponent"])]["label"]
settle(solo, choice["opponent"], "scout-solo")
assert solo[scout.TRAIL]["following"] == choice["following"]
assert set(choice["following"]).issubset(solo["routes"])
assert set(choice["following"]).issubset(solo["revealed_opponents"])
campaign.routes(solo, Random(19))
assert set(choice["following"]).issubset(solo["routes"])

for scouting_seat in (0, 1):
    tag = ready_tag()
    m = tag.players[scouting_seat][scout.SCOUT]
    assert all("Scout after a win" in tag.view(seat)["run"]["route_rewards"][str(m["opponent"])]["label"] for seat in (0,1))
    assert all(name not in tag.players[0]["routes"] for name in m["following"])
    tag.phase = "duel"
    for seat, run in enumerate(tag.players):
        run.update(stage="duel", opponent=m["opponent"] if seat == scouting_seat else run["routes"][0],
                   duel={"id":f"scout-tag-{seat}"})
    tag.finish(0, 8000, [])
    assert tag.shared[scout.TRAIL]["following"] == m["following"]
    tag = TagCampaign.restore(tag.checkpoint())
    tag.leave_shop()
    assert all(set(m["following"]).issubset(run["routes"]) for run in tag.players)
    assert set(m["following"]).issubset(tag.shared["revealed_opponents"])
    tag.routes()
    assert all(set(m["following"]).issubset(run["routes"]) for run in tag.players)

opts["rival_rematches"] = "on_elites_varied"
tag = ready_tag()
terms = tag.players[0][elite.MARK]
routes = terms["opponents"]
assert len(routes) == 2
assert "enemy opening card" in tag.view(0)["run"]["route_rewards"][str(routes[0])]["label"]
assert "team opening card" in tag.view(1)["run"]["route_rewards"][str(routes[1])]["label"]
for first, second, own_bonus, enemy_bonus in ((routes[0], routes[1], 0, 1), (routes[1], routes[0], -1, 0)):
    room = TagCampaign.restore(tag.checkpoint())
    baseline = TagCampaign.restore(tag.checkpoint())
    for run, opponent in zip(baseline.players, (first, second)):
        run.pop(elite.MARK)
        run["opponent"] = opponent
    for run, opponent in zip(room.players, (first, second)):
        run["opponent"] = opponent
    baseline.prepare()
    room.prepare()
    assert room.duel["enemyLP"] - baseline.duel["enemyLP"] == 1000
    assert room.duel["draw"] - baseline.duel["draw"] == own_bonus
    assert room.duel["enemyDraw"] - baseline.duel["enemyDraw"] == enemy_bonus
    assert [run[elite.ACTIVE]["pay"] for run in room.players] == [True, False]

print("Solo and both Tag seats carried their two scouted opponents into the next draft. Both disclosed elite risks and host precedence passed.")

from mods.m_powered_runs import forge_rewards, path_perks, paths
import content
import reward_slots

opts.update(rival_rematches="on", mastery_pace="generous", deck_fit_slots="3")
mage = campaign.BY_NAME["Dark Magician"]["id"]
support = campaign.BY_NAME["Dark Magic Attack"]["id"]
knife = campaign.BY_NAME["Thousand Knives"]["id"]
packs = [next(pack["id"] for pack in content.PACK_BY_ID.values() if card in pack.get("common", ()) or card in pack.get("rare", ()))
         for card in (support, knife)]


def theme(run):
    run["pool"].append(mage)
    run["selected"].append(len(run["pool"]) - 1)
    run["pack_ids"] = list(dict.fromkeys(packs))


for seat_choosing in (0, 1):
    team = ready_tag()
    team.phase = "duel"
    for seat, run in enumerate(team.players):
        theme(run)
        run[paths.STATE] = {"key":"forge", "rank":2}
        run.update(stage="duel", opponent=run["routes"][seat], duel={"id":f"forge-{seat}", "enemy_deck":[support,knife]})
    team.finish(0, 8000, [])
    for run in team.players:
        assert run.get(forge_rewards.PENDING) and not run["reward_slots"].get("kind")
    for seat in (seat_choosing, 1-seat_choosing):
        team.apply(seat, "reward-accept", None)
        offer = team.players[seat]["reward_slots"]
        assert offer[forge_rewards.CHOICE] and offer["pending"]
        assert any("Named support" in choice["name"] for choice in offer["choices"][:-1])
        assert offer["choices"][-1]["id"] == forge_rewards.SKIP
        assert offer["source"] == offer["choices"], "Every native display slot needs a source entry"
        team = TagCampaign.restore(team.checkpoint())
        offer = team.players[seat]["reward_slots"]
        before = team.players[seat]["pool"][:]
        slot = 0 if seat == seat_choosing else len(offer["choices"]) - 1
        team.apply(seat, "reward-accept", slot)
        assert len(team.players[seat]["pool"]) - len(before) == (seat == seat_choosing)
        team.apply(seat, "reward-accept", slot)
        assert len(team.players[seat]["pool"]) - len(before) == (seat == seat_choosing)

merchant = campaign.new_run(0, Random(11), easy=True)
campaign.fill_picks(merchant)
theme(merchant)
merchant.update(stage="shop", relic_offer=None, relic_picks=0)
merchant[paths.STATE] = {"key":"merchant","rank":3}
items = []
path_perks.stock(campaign, merchant, items)
assert items and items[0]["price"] == 12
assert campaign.reroll_price(merchant) == 0
assert campaign.reroll_shop(merchant, Random(19)) == 0
assert campaign.reroll_price(merchant) > 0

team = ready_tag()
team.phase = "duel"
for seat, run in enumerate(team.players):
    theme(run)
    run[paths.STATE] = {"key":"merchant","rank":2}
    run.update(stage="duel", opponent=run["routes"][seat], duel={"id":f"merchant-{seat}"})
team.finish(0, 8000, [])
before = team.shared["gold"]
assert team.reroll_together()["price"] == 0
assert team.shared["gold"] == before and all(run[path_perks.REROLL_USED] == [0,1] for run in team.players)
team = TagCampaign.restore(team.checkpoint())
assert team.reroll_together()["price"] > 0

print("Both Tag seats chose or passed their own Forge prize. Ranked Merchant stock and first free restock passed, including checkpoint restore.")

# A deliberate scouting choice can pass over a mandatory boss without altering it.
from mods.m_powered_runs import tag_workshop
import run_timeline

opts.update(workshop="two", tag_workshop="two", tag_workshop_service="rich",
            mastery_pace="generous_paths_off", rival_rematches="on")
walk = campaign.new_run(0, Random(430), easy=True)
walk.update(round=1, relic_offer=None, relic_picks=0)
campaign.auto_deck(walk)
campaign.routes(walk, Random(73))
lead = walk[scout.SCOUT]
assert lead["due"] == [0, 3] and run_timeline.is_boss(walk, 2)
assert "first draft after the boss" in walk["route_rewards"][str(lead["opponent"])]["label"]
settle(walk, lead["opponent"], "solo-before-boss")
walk["_save_slot"] = 3
campaign.save(walk)
walk = campaign.load_run(3)
assert walk["round"] == 2 and run_timeline.is_boss(walk) and not walk.get(scout.SCOUTED)
assert walk[scout.TRAIL]["following"] == lead["following"]
settle(walk, walk["routes"][0], "solo-boss")
assert walk["round"] == 3 and walk[scout.SCOUTED] == lead["following"]
intel, supply = lead["following"]
assert walk[scout.SCOUT]["opponent"] == intel and walk[scout.SCOUT]["onward"]
assert str(supply) in walk["powered_workshop_routes"]["opponents"]
assert str(intel) not in walk["powered_workshop_routes"]["opponents"]
next_lead = walk[scout.SCOUT]
settle(walk, intel, "solo-onward")
assert walk[scout.TRAIL]["following"] == next_lead["following"]

for seat in (0, 1):
    team = ready_tag(649)
    team.shared["round"] = 1
    team.sync()
    team.routes()
    mark = team.players[seat][scout.SCOUT]
    assert mark["due"] == [0, 3]
    for index, run in enumerate(team.players):
        opponent = mark["opponent"] if index == seat else run["routes"][0]
        run.update(stage="duel", opponent=opponent, duel={"id": f"pre-boss-{index}"})
    team.phase = "duel"
    team.finish(0, 8000, [])
    team = TagCampaign.restore(team.checkpoint())
    team.leave_shop()
    assert team.shared["round"] == 2 and not team.players[0].get(scout.SCOUTED)
    assert team.shared[scout.TRAIL]["following"] == mark["following"]
    for index, run in enumerate(team.players):
        run.update(stage="duel", opponent=run["routes"][0], duel={"id": f"boss-{index}"})
    team.phase = "duel"
    team.finish(0, 8000, [])
    team = TagCampaign.restore(team.checkpoint())
    team.leave_shop()
    assert team.shared["round"] == 3
    intel, supply = mark["following"]
    assert all(run[scout.SCOUTED] == [intel, supply] for run in team.players)
    assert all(all(str(opponent) in run["route_rewards"] for opponent in run["routes"]) for run in team.players)
    assert team.players[0][scout.SCOUT]["opponent"] == intel
    assert supply in tag_workshop._current(team)["opponents"] and intel not in tag_workshop._current(team)["opponents"]

print("Campaign scouting crosses the boss in Solo and either Tag seat, then forks into onward intel and supplies.")
