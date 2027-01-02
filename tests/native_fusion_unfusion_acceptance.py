"""Exercise real shop acquisition and reversible stateless fusions."""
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
import mod_hooks
import relic_fusions
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import native_fusion as nf, unfusion

options = mod_events.options()["powered-runs"]
options.update(starting_relics="off", millennium_starters="off", mastery_quick_start="off",
               mastery_pace="generous_paths_off", bank_cap="0", bank_tag="off")

def stock(key):
    return {"kind":"artifact", "id":key, "price":10, "sold":False}

def shop(run, owned, buying):
    run.update(stage="shop", round=1, artifacts=list(owned), shop=[stock(buying)],
               gold=300, relic_offer=None, relic_picks=0)

def solo_case(result):
    parts = nf.RECIPES[result]
    run = campaign.new_run(0, Random(71), easy=True)
    shop(run, parts[:1], parts[1])
    campaign.buy_many(run, [0], Random(78))
    assert run["artifacts"] == [result], (result, run["artifacts"])
    receipt = run[nf.RECORDS][result]
    copy_ids = [row["copy"] for row in receipt["inputs"]]
    assert len(set(copy_ids)) == 2 and receipt["owner"] == "solo"
    duplicate = {**run, "artifacts":[*run["artifacts"], parts[0]]}
    assert result not in nf.choices(duplicate)
    assert nf.has_unsupported(duplicate)
    gold = run["gold"]
    for decision in (unfusion.CANCEL, unfusion.APPROVE):
        choice_relics.choose_relic(run, unfusion.OPEN)
        choice_relics.choose_relic(run, result)
        choice_relics.choose_relic(run, decision)
    assert run["artifacts"] == list(parts)
    assert run["gold"] == gold
    relic_fusions.fuse(run)
    assert run["artifacts"] == list(parts)
    choice_relics.choose_relic(run, unfusion.APPROVE)
    assert run["artifacts"] == list(parts)
    run["round"] += 1
    if result == "chaos_orb":
        run["artifacts"].append("amazoness_standard")
        run["shop"] = [stock("amazoness_hunters")]
        campaign.buy_many(run, [0], Random(78))
        assert set(run["artifacts"]) == {"light", "dark", "amazoness_village"}
        assert run["gold"] == gold - 10
        gold = run["gold"]
    choice_relics.choose_relic(run, unfusion.OPEN)
    choice_relics.choose_relic(run, result)
    choice_relics.choose_relic(run, unfusion.APPROVE)
    assert result in run["artifacts"] and not any(key in run["artifacts"] for key in parts)
    assert run["gold"] == gold
    assert [row["copy"] for row in run[nf.RECORDS][result]["inputs"]] == copy_ids
    legacy = {**run, nf.RECORDS:{}}
    assert nf.has_unsupported(legacy) and not nf.choices(legacy)
    campaign.sell_relic(run, result)
    assert result not in run[nf.RECORDS]
    print("PASS real Solo purchase, cancel, reverse, refusion and legacy guard", result)

solo_case("chaos_orb")
solo_case("relic_atlas_citadel_network")
nest = "tag_teamwork_unbreakable_bond"
components = relic_fusions.RECIPES[nest]
nested = campaign.new_run(0, Random(71), easy=True)
shop(nested, components[:-1], components[-1])
campaign.buy_many(nested, [0], Random(78))
assert nested["artifacts"] == [nest]
assert nf.has_unsupported(nested) and not nf.choices(nested)
try:
    choice_relics.choose_relic(nested, unfusion.OPEN)
except ValueError as exc:
    assert "No reversible fusion" in str(exc)
else:
    raise AssertionError("The shop offered an unsupported nested relic")
assert nested["artifacts"] == [nest]
print("PASS independently fused recipe and untracked nested result remain separate")
for seat in (0, 1):
    result = "tag_teamwork_coordinated_assault"
    parts = nf.RECIPES[result]
    profile = storage.profile()
    room = TagCampaign([0,1],[profile,profile], seed=713, easy=True)
    shop(room.shared, parts[:1], parts[1])
    for key in ("stage", "relic_offer", "relic_picks"):
        room.shared.pop(key)
    room.phase = "shop"
    room.sync()
    for player in room.players:
        player.update(stage="shop", relic_offer=None, relic_picks=0)
    room.shopping["carts"][seat] = [0]
    room.buy_carts()
    receipt = room.shared[nf.RECORDS][result]
    assert receipt["trigger_seat"] == seat and receipt["owner"] == "team"
    assert room.shared["artifacts"] == [result]
    gold = room.shared["gold"]
    room.apply(0,"relic-pick",unfusion.OPEN)
    room.apply(0,"relic-pick",result)
    room.apply(0,"relic-pick",unfusion.APPROVE)
    room = TagCampaign.restore(room.checkpoint())
    assert room.shared["artifacts"] == [result]
    room.apply(1,"relic-pick",unfusion.APPROVE)
    assert room.shared["artifacts"] == list(parts), room.shared["artifacts"]
    assert room.shared["gold"] == gold
    relic_fusions.fuse(room.shared)
    assert room.shared["artifacts"] == list(parts)
    assert all(r["artifacts"] == list(parts) for r in room.players)
    room.leave_shop()
    room.routes()
    room.phase = "duel"
    for index, player in enumerate(room.players):
        player.update(stage="duel", opponent=player["routes"][index],
                      duel={"id":f"separated-parts-duel-{seat}-{index}","round":room.shared["round"]})
    room.finish(0, 7000, [])
    room = TagCampaign.restore(room.checkpoint())
    assert room.shared["artifacts"] == list(parts)
    assert room.shared[nf.RECORDS][result]["active"] is False
    for player in room.players:
        player.update(relic_offer=None, relic_picks=0)
        (player.get("reward_slots") or {}).update(pending=False)
    balance = room.shared["gold"]
    room.apply(0,"relic-pick",unfusion.OPEN)
    room.apply(0,"relic-pick",result)
    room.apply(0,"relic-pick",unfusion.APPROVE)
    room.apply(1,"relic-pick",unfusion.APPROVE)
    assert room.shared["artifacts"] == [result]
    assert room.shared[nf.RECORDS][result]["inputs"] == receipt["inputs"]
    assert room.shared["gold"] == balance
    print("PASS actual Tag Teamwork shop purchase, restore and shared consent",seat)
assert not [issue for issue in mod_hooks.problems if "Powered Runs" in issue], mod_hooks.problems

from mods.m_rd_complete_collection import commands

commands._rd_install_fusion()
room = TagCampaign([0, 1], [storage.profile(), storage.profile()], seed=92, easy=True)
room.phase = "shop"
room.duel = None
room.shared.update(artifacts=["light", "dark", "amazoness_standard", "amazoness_hunters"], gold=295)
room.sync()
for member in room.players:
    member.update(stage="shop", relic_offer=None, relic_picks=0)
room.view(1)
value = {"key":"chaos_orb","pieces":["light","dark"],"accept":True,"started":room.players[1]["started_at"]}
assert room.apply(1,"rd-fusion",value)
assert set(room.shared["artifacts"]) == {"chaos_orb", "amazoness_standard", "amazoness_hunters"}
assert room.shared[nf.RECORDS]["chaos_orb"]["trigger_seat"] == 1
room.apply(0,"relic-pick",unfusion.OPEN)
room.apply(0,"relic-pick","chaos_orb")
room.apply(0,"relic-pick",unfusion.APPROVE)
room.apply(1,"relic-pick",unfusion.APPROVE)
assert room.shared["rd_deferred"]["chaos_orb"] == ["light","dark"]
assert not room.apply(1,"rd-fusion",value)
other = {**value, "key":"amazoness_village","pieces":["amazoness_standard","amazoness_hunters"]}
assert room.apply(1,"rd-fusion",other)
assert set(room.shared["artifacts"]) == {"light","dark","amazoness_village"}
assert room.shared["gold"] == 295
print("PASS Complete Collection's manual fusion with recipe isolation, Tag provenance, and deferred refusion")
