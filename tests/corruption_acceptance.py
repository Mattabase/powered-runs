"""Native rest choice, curse terms, and purification for Solo and Tag."""
from pathlib import Path
import sys
root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import campaign
import choice_relics
import mod_hooks
import storage
from random import Random
from tag_campaign import TagCampaign
from mods.m_powered_runs import corruption, paths, rest

def open_rest(team):
    run = team[0]
    run.update(stage="shop", round=2, relic_offer=None, relic_picks=0)
    run[rest.STATE] = {"pending": True, "visit": [0, 2]}
    rest._queue(run, team)

solo = campaign.new_run(0, Random(17), easy=True)
campaign.fill_picks(solo)
open_rest([solo])
choice_relics.choose_relic(solo, corruption.TAKE)
choice_relics.choose_relic(solo, corruption.APPROVE)
assert corruption.active(solo)["purified"] is False
assert not (solo.get("relic_offer") or {}).get("title", "").startswith(corruption.TITLE)
state = solo[corruption.STATE]
assert corruption._penalty(solo) == state["enemy_lp"]
without = {key: value for key, value in solo.items() if key != corruption.STATE}
normal = mod_hooks.duel_setup(without, 8000, 8000, 5, 5, Random(3))
cursed = mod_hooks.duel_setup(solo, 8000, 8000, 5, 5, Random(3))
assert cursed == (normal[0], normal[1] + state["enemy_lp"], *normal[2:])
before = solo["gold"]
solo.update(last_gold=0, last_rewards={})
corruption._settle(solo, [solo], [0, 2], 3999)
assert solo["gold"] == before + state["coins"]
assert not corruption.active(solo)["qualified"]
corruption._settle(solo, [solo], [0, 2], 8000)
assert solo["gold"] == before + state["coins"]
assert not corruption.active(solo)["qualified"]
corruption._settle(solo, [solo], [0, 3], 4000)
assert corruption.active(solo)["qualified"]
open_rest([solo])
choice_relics.choose_relic(solo, corruption.PURIFY)
choice_relics.choose_relic(solo, corruption.APPROVE)
assert corruption._penalty(solo) == 0
assert corruption.active(solo)["coins"] == state["coins"]
campaign.routes(solo, Random(19))
solo.update(stage="duel", opponent=solo["routes"][0], duel={"id": "purified-normal-finish"})
campaign.finish_duel(solo, {"protocol": 1, "id": "purified-normal-finish", "winner": 0, "lp": 7100}, Random(18))
import reward_slots
while (offer := solo.get("reward_slots") or {}).get("pending"):
    reward_slots.accept(solo, len(offer["choices"]) - 1 if offer.get("kind") == "deck" else None)
assert solo["last_rewards"]["Ember Reliquary"] == state["coins"]

profile = storage.profile()
tag = TagCampaign([0, 1], [profile, profile], seed=17, easy=True)
for player in tag.players:
    campaign.fill_picks(player)
tag.phase = "shop"
tag.shared["round"] = 2
tag.sync()
open_rest(tag.players)
tag.apply(0, "relic-pick", corruption.TAKE)
tag.apply(0, "relic-pick", corruption.APPROVE)
tag = TagCampaign.restore(tag.checkpoint())
assert not any(corruption.active(player) for player in tag.players)
tag.apply(1, "relic-pick", corruption.DECLINE)
assert not any(corruption.active(player) for player in tag.players)
tag.apply(0, "relic-pick", corruption.TAKE)
tag.apply(0, "relic-pick", corruption.APPROVE)
tag.apply(1, "relic-pick", corruption.APPROVE)
assert all(corruption.active(player) for player in tag.players)
gold = tag.shared["gold"]
for player in tag.players:
    player.update(last_gold=0, last_rewards={})
corruption._settle(tag.shared, tag.players, [0, 2], 4000)
corruption._settle(tag.shared, tag.players, [0, 2], 4000)
assert tag.shared["gold"] == gold + corruption.active(tag.players[0])["coins"]
assert all(player["last_rewards"]["Ember Reliquary"] == tag.shared["gold"] - gold for player in tag.players)

tag = TagCampaign([0, 1], [profile, profile], seed=639, easy=True)
for player in tag.players:
    campaign.fill_picks(player)
    player.update(relic_offer=None, relic_picks=0)
    player[paths.STATE] = {"key": "merchant", "rank": 1}
    player.pop(paths.PENDING, None)
tag.shared["round"] = 1
tag.sync()
tag.routes()
corruption.accept(tag.players, corruption.TAKE, corruption.terms(tag.players[0], corruption.TAKE))
tag.phase = "duel"
for seat, player in enumerate(tag.players):
    player.update(stage="duel", opponent=player["routes"][seat], duel={"id":f"reliquary-qualify-{seat}"})
tag.finish(0, 5000, [])
assert tag.players[0][corruption.STATE]["qualified"]
assert corruption.PURIFY in tag.players[0]["relic_offer"]["options"]
print("PASS corrupted rest choice, recorded purity trial, Tag consent and once-only reward")
