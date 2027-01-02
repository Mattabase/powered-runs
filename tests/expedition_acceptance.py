"""Exercise expedition decisions with the disposable native campaign."""
from pathlib import Path
from random import Random
import sys

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import campaign
import choice_relics
import mod_events
import reward_slots
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import expedition

opts = mod_events.options()["powered-runs"]
opts.update(starting_relics="off", millennium_starters="off_combos_off_caches_off",
            mastery_quick_start="off", mastery_pace="generous_paths_off", tag_workshop="off")
profile = storage.profile()


def pick(run, name):
    return next(int(opponent) for opponent, (action, _) in run[expedition.MARK]["choices"].items()
                if action == name)


def accept_rewards(run, accept):
    while (offer := run.get("reward_slots") or {}).get("pending"):
        slot = None
        if offer.get("kind") == "deck":
            slot = len(offer["choices"]) - 1 if (offer.get("powered_forge_pick") or offer.get("powered_evolution_pick")) else 0
        accept(slot)


def finish_solo(run, action):
    opponent = pick(run, action) if action else run["routes"][0]
    key = "expedition-solo-" + str(run["round"])
    run.update(stage="duel", opponent=opponent, duel={"id": key})
    campaign.finish_duel(run, {"protocol":1,"id":key,"winner":0,"lp":8000}, Random(14))
    accept_rewards(run, lambda slot: reward_slots.accept(run, slot))
    campaign.routes(run, Random(52))


solo = campaign.new_run(0, Random(152), easy=True)
campaign.fill_picks(solo)
campaign.routes(solo, Random(52))
finish_solo(solo, "start")
assert solo[expedition.STATE]["step"] == 1
finish_solo(solo, "relic")
assert solo[expedition.STATE]["step"] == 2
assert expedition.MARK not in solo
finish_solo(solo, None)
assert solo[expedition.STATE]["step"] == 2
opponent = pick(solo, "finish")
key = "expedition-solo-claim"
solo.update(stage="duel", opponent=opponent, duel={"id":key})
campaign.finish_duel(solo, {"protocol":1,"id":key,"winner":0,"lp":8000}, Random(17))
accept_rewards(solo, lambda slot: reward_slots.accept(solo, slot))
assert solo["relic_offer"]["title"] == expedition.TITLE
choice_relics.choose_relic(solo, solo["relic_offer"]["options"][0])
assert solo[expedition.STATE]["step"] == 3 and not solo[expedition.STATE]["pending"]


def native_tag():
    room = TagCampaign([0, 1], [profile, profile], seed=649, easy=True)
    for run in room.players:
        campaign.fill_picks(run)
    return room


def finish_tag(room, action, seat=0):
    room.phase = "duel"
    for index, run in enumerate(room.players):
        opponent = pick(run, action) if action and index == seat else run["routes"][1]
        run.update(stage="duel", opponent=opponent, duel={"id":f"expedition-{room.shared['round']}-{index}"})
    room.finish(0, 8000, [])
    for seat, player in enumerate(room.players):
        accept_rewards(player, lambda slot: room.apply(seat, "reward-accept", slot))
    return TagCampaign.restore(room.checkpoint())


tag = native_tag()
tag = finish_tag(tag, "start", 1)
assert tag.players[0][expedition.STATE]["step"] == 1
tag.leave_shop()
tag = finish_tag(tag, "coins", 0)
assert tag.players[0][expedition.STATE]["payoff"] == "coins"
tag.leave_shop()
tag = finish_tag(tag, None)
assert tag.players[0][expedition.STATE]["step"] == 2
tag.leave_shop()
before = tag.shared["gold"]
tag = finish_tag(tag, "finish", 1)
assert tag.shared["gold"] > before
assert all(p["last_rewards"]["Expedition complete"] == 65 for p in tag.players)
assert all(p["last_gold"] == tag.shared["gold"] - before for p in tag.players)
assert all(p["timeline"][-1]["coins"] == p["last_gold"] for p in tag.players)
wallet = tag.shared["gold"]
expedition._coins(tag.shared, tag.players)
assert tag.shared["gold"] == wallet
assert not tag.players[0][expedition.STATE]["pending"]

tag = finish_tag(native_tag(), "start")
tag.leave_shop()
tag = finish_tag(tag, "abandon")
assert tag.players[0][expedition.STATE]["abandoned"]
assert not tag.players[0][expedition.STATE].get("pending")
print("PASS expedition relic and shared cash branches, boss passage, restored state, abandon, and duplicate payout guard")
