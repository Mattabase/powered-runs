"""Native opt-in contracts with real reward entry points and replay checks."""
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
from mods.m_powered_runs import duel_contracts as contracts

options = mod_events.options()["powered-runs"]
options.update(starting_relics="off", millennium_starters="mixed_combos_off_caches_off",
               mastery_quick_start="off", mastery_pace="generous_paths_off",
               workshop="off", tag_workshop="off", rival_rematches="off_elites_off_scout_off",
               tag_workshop_service="rich_mystery_off")

solo = campaign.new_run(0, Random(152), easy=True)
campaign.fill_picks(solo)
campaign.routes(solo, Random(54))
mark = solo[contracts.MARK]
assert mark["type"] == "hold"
assert "Optional contract" in solo["route_rewards"][str(mark["opponent"])]["label"]
assert any("Optional contract" not in entry["label"] for entry in solo["route_rewards"].values())
opening_gold = solo["gold"]
for condition in ("success", "failed", "passed", "lost"):
    run = deepcopy(solo)
    opponent = mark["opponent"] if condition != "passed" else solo["routes"][0]
    run.update(stage="duel", opponent=opponent, duel={"id": condition})
    campaign.finish_duel(run, {"protocol":1,"id":condition,"winner":int(condition == "lost"),
                              "lp":3999 if condition == "failed" else 4000}, Random(75))
    assert run.get("last_rewards", {}).get("Duel contract") == (20 if condition == "success" else None)
    if condition == "success":
        assert run["last_gold"] == run["gold"] - opening_gold

profile = storage.profile()
for choosing_seat in (0, 1):
    tag = TagCampaign([0, 1], [profile, profile], seed=590, easy=True)
    for run in tag.players:
        campaign.fill_picks(run)
    tag.shared["round"] = 2
    tag.sync()
    # Use an ordinary saved draft visit to exercise the cooperative objective
    # independently of the native boss at index 2.
    tag.shared["round"] = 5
    tag.sync()
    tag.routes()
    tag.shared["round"] = 4
    tag.sync()
    tag.routes()
    for player in tag.players:
        offer = player[contracts.MARK]
        offer.update(type="dual_normal", label=contracts.TERMS["dual_normal"][0], coins=30)
    tag = TagCampaign.restore(tag.checkpoint())
    mark = tag.players[0][contracts.MARK]
    for seat, run in enumerate(tag.players):
        opponent = mark["opponent"] if seat == choosing_seat else run["routes"][0]
        run.update(stage="duel", opponent=opponent, duel={"id":f"contract-tag-{seat}"})
    tag.phase = "duel"
    before = tag.shared["gold"]
    events = [{"kind": contracts.NORMAL_SEAT, "seat": seat} for seat in (0, 1, 1)]
    assert not contracts._qualified(mark, 8000, events[:1])
    assert not contracts._qualified(mark, 8000, [{"kind": contracts.NORMAL_SEAT, "seat": True}, events[0]])
    tag.finish(0, 8000, events)
    assert all(p["last_rewards"]["Duel contract"] == 30 for p in tag.players)
    assert all(p["last_gold"] == tag.shared["gold"] - before for p in tag.players)
    saved = TagCampaign.restore(tag.checkpoint())
    contracts._credit(saved.shared, saved.players, mark)
    assert saved.shared["gold"] == tag.shared["gold"]

print("PASS contracts opt in by route, no failure or loss penalty, native payout exactly once from either Tag seat")
