"""Run against a disposable game runtime merged with the candidate."""
from copy import deepcopy
from pathlib import Path
from random import Random
import sys

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import campaign
import mod_events
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import scout, tag_workshop

options = mod_events.options()["powered-runs"]
options.update(starting_relics="off", millennium_starters="off_combos_off_caches_off",
               mastery_pace="generous_paths_off", tag_workshop="off")
profile = storage.profile()


def mark_result(run, opponent, number):
    run.update(stage="duel", opponent=opponent, duel={"id": str(number)})


def settle_solo(run, opponent, winner, number):
    mark_result(run, opponent, number)
    campaign.finish_duel(run, {"protocol": 1, "id": str(number), "winner": winner, "lp": 4200}, Random(90))


solo = campaign.new_run(0, Random(227), easy=True)
campaign.fill_picks(solo)
campaign.routes(solo, Random(78))
offer = solo[scout.SCOUT]
opponent = offer["opponent"]
assert "+20 coins" in solo["route_rewards"][str(opponent)]["label"]
before = solo["gold"]
control = deepcopy(solo)
control[scout.SCOUT].pop("level")
lost = deepcopy(solo)
settle_solo(lost, opponent, 1, "lost")
assert scout.PAID not in lost and scout.TRAIL not in lost
settle_solo(control, opponent, 0, "old")
settle_solo(solo, opponent, 0, "new")
assert solo["gold"] - control["gold"] == 20
assert solo["last_gold"] == solo["gold"] - before
assert solo["last_rewards"]["Scouting victory"] == 20
assert "Scouting victory" not in control["last_rewards"]
assert scout.PAID in solo


def team(seed=649):
    room = TagCampaign([0, 1], [profile, profile], seed=seed, easy=True)
    for run in room.players:
        campaign.fill_picks(run)
    return room


def settle_team(room, opponents, winner=0):
    room.phase = "duel"
    for seat, (run, opponent) in enumerate(zip(room.players, opponents)):
        mark_result(run, opponent, f"team-{room.shared['round']}-{seat}")
    room.finish(winner, 4200, [])


for seat in (0, 1):
    room = team()
    before = room.shared["gold"]
    route = room.players[seat][scout.SCOUT]["opponent"]
    ordinary = next(opponent for opponent in room.players[0]["routes"] if opponent != route)
    pairs = [ordinary, ordinary]
    pairs[seat] = route
    room = TagCampaign.restore(room.checkpoint())
    settle_team(room, pairs)
    assert all(p["last_rewards"]["Scouting victory"] == 20 for p in room.players)
    assert all(p["last_gold"] == room.shared["gold"] - before for p in room.players)
    earned = room.shared["gold"]
    assert room.shared[scout.PAID] == [0, 0]
    saved = TagCampaign.restore(room.checkpoint())
    assert saved.shared["gold"] == earned and saved.shared[scout.PAID] == [0, 0]

room = team()
due = room.players[0][scout.SCOUT]
room.shared[scout.TRAIL] = {"due": due["due"], "following": due["following"]}
room.shared["round"] = due["due"][1]
room.sync()
room.routes()
leader = room.players[0]
named = leader[scout.BRANCHES]
assert scout.is_supply(leader, named["supply"])
assert leader[scout.SCOUT]["opponent"] == named["intel"] and leader[scout.SCOUT]["onward"]
for seat in (0, 1):
    rewards = room.view(seat)["run"]["route_rewards"]
    assert "+35 team coins" in rewards[str(named["intel"])]["label"]
    assert "1,500 LP" in rewards[str(named["supply"])]["label"]
room.shared[tag_workshop.MARK] = {
    "round": room.shared["round"], "loop": 0, "opponents": [named["supply"]], "service": "rich",
}
base = TagCampaign.restore(room.checkpoint())
for player in base.players:
    player.pop(scout.SUPPLY, None)
base.shared.pop(tag_workshop.MARK)
settle_team(base, [named["supply"], named["supply"]])
settle_team(room, [named["supply"], named["supply"]])
assert room.shared["lp"] == base.shared["lp"] + 1500
assert room.shared["gold"] == base.shared["gold"]
assert all(p["last_reward_notes"]["powered_scout_supplies_heal"] == 1500 for p in room.players)
assert all("Workshop" not in p["last_rewards"] for p in room.players)
options["rival_rematches"] = "on_elites_standard"
assert scout.reward_level() == 1
options["rival_rematches"] = "on_elites_varied_scout_off"
assert scout.reward_level() == 0
print("PASS scouting previews, pre-update markers, loss, single team payout from either seat, restore, distinct future rewards and Workshop suppression.")
