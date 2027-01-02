"""Native replay of a milestone with one optional permanent evolution per seat."""
from pathlib import Path
from random import Random
import sys
root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import campaign
import reward_slots
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import evolution, card_work, paths

def boss(run, key, opponent=None):
    run.pop(paths.STATE, None)
    run.update(round=2)
    if opponent is None:
        campaign.routes(run, Random(54))
        opponent = run["routes"][0]
    run.update(stage="duel", opponent=opponent, duel={"id": key, "round": 2})

def index(run, role):
    return next(i for i, row in enumerate(run["reward_slots"]["choices"]) if row["id"] == role)

solo = campaign.new_run(0, Random(152), easy=True)
campaign.fill_picks(solo)
boss(solo, "evolution-solo")
campaign.finish_duel(solo, {"protocol":1,"id":"evolution-solo","winner":0,"lp":8000}, Random(14))
assert solo[evolution.PENDING]["duel"] == "evolution-solo"
reward_slots.accept(solo)
assert solo["reward_slots"][evolution.CHOICE]
target = index(solo, evolution.STRIKE)
card = solo["reward_slots"]["choices"][target]["plan"]["from"]
pool = solo["pool"][:]
gold = solo["gold"]
reward_slots.accept(solo, target)
assert solo["pool"] == pool and solo["gold"] == gold
assert solo[card_work.UPGRADES][str(card)] == [500, 100]
reward_slots.accept(solo, target)
assert len(solo[card_work.UPGRADES]) == 1

profile = storage.profile()
room = TagCampaign([0, 1], [profile, profile], seed=649, easy=True)
for player in room.players:
    campaign.fill_picks(player)
room.shared["round"] = 2
room.sync()
room.routes()
room.phase = "duel"
for seat, player in enumerate(room.players):
    boss(player, f"evolution-tag-{seat}", player["routes"][seat])
room.finish(0,8000,[])
for seat in (0,1):
    assert room.players[seat][evolution.PENDING]
    room.apply(seat, "reward-accept", None)
    assert room.players[seat]["reward_slots"][evolution.CHOICE]
room = TagCampaign.restore(room.checkpoint())
room.apply(0, "reward-accept", index(room.players[0], evolution.PASS))
room.apply(1, "reward-accept", index(room.players[1], evolution.WARD))
assert not room.players[0].get(card_work.UPGRADES)
assert list(room.players[1][card_work.UPGRADES].values()) == [[150,650]]
print("PASS post-boss Solo evolution, separate Tag choice and pass, restore and replay")
