"""Run against a disposable extracted native campaign merged with Powered Runs."""
from copy import deepcopy
from pathlib import Path
from random import Random
import re
import sys

runtime = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(runtime), str(runtime / "game")]
import game_path

game_path.install()
import campaign
import choice_relics
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import mastery, tablet

campaign.RUNTIME.mkdir(exist_ok=True)


def setup_fixture(run):
    run.update(stage="shop", round=3, artifacts=list(mastery.ITEMS),
               gold=100, lp=5000, relic_offer=None, relic_picks=0, packs=[])
    for key in ("reward_slots", "powered_path_pending", "powered_pending_millennium"):
        run.pop(key, None)
    campaign.auto_deck(run)
    assert not campaign.validate(run)


def fuse(run):
    tablet.queue([run])
    for recipe in ("pair_01", "bind_2", "bind_3", "bind_4", "bind_5", "bind_6"):
        choice_relics.choose_relic(run, tablet.PREFIX + recipe)
        choice_relics.choose_relic(run, tablet.APPROVE_PREFIX + recipe)
    assert len(run[tablet.STATE]["steps"]) == 6


solo = campaign.new_run(0, Random(33), easy=True)
setup_fixture(solo)
fuse(solo)
solo["stage"] = "draft"
campaign.routes(solo, Random(52))
solo["opponent"] = solo["routes"][0]
baseline = deepcopy(solo)
baseline.pop(tablet.STATE)
solo_results = []
for run in (baseline, solo):
    campaign.prepare_duel(run, Random(53))
    script = (campaign.RUNTIME / "puzzles" / "shadow-run.lua").read_text(encoding="utf-8")
    stats = [tuple(map(int, values)) for values in re.findall(r"Debug.SetPlayerInfo\((\d+),(\d+),(\d+),(\d+)\)", script)]
    before = run["gold"]
    campaign.finish_duel(run, {"protocol": 1, "id": run["duel"]["id"], "winner": 0, "lp": 4000}, Random(55))
    solo_results.append((stats, run["gold"] - before, run["last_gold"], run["last_rewards"]["Campaign rule bonuses"]))
before, after = solo_results
assert before[0] == [(0, 5000, 7, 1), (1, 6000, 5, 1)]
assert after[0] == [(0, 5900, 9, 1), (1, 4900, 5, 1)]
assert after[1] - before[1] == 28 and after[1] == after[2] and after[3] - before[3] == 28

profile = storage.profile()
tag = TagCampaign([0, 1], [profile, profile], seed=649, easy=True)
for player in tag.players:
    setup_fixture(player)
tag.shared.update(round=3, artifacts=list(mastery.ITEMS), gold=100, lp=5000)
tag.sync()
fuse(tag.players[0])
tag.phase = "draft"
tag.routes()
for seat, player in enumerate(tag.players):
    player["opponent"] = player["routes"][seat]
baseline = TagCampaign.restore(tag.checkpoint())
baseline.players[0].pop(tablet.STATE)
tag_results = []
for room in (baseline, tag):
    room.rng.seed(55)
    room.prepare()
    stats = tuple(room.duel[k] for k in ("lp", "enemyLP", "draw", "enemyDraw"))
    before = room.shared["gold"]
    room.finish(0, 4000, [])
    notes = [r["last_rewards"]["Campaign rule bonuses"] for r in room.players]
    total = room.shared["gold"] - before
    assert all(player["last_gold"] == total for player in room.players)
    tag_results.append((stats, total, notes))
before, after = tag_results
assert before[0] == (5000, 6000, 7, 5)
assert after[0] == (5900, 4900, 9, 5)
assert after[1] - before[1] == 28 and after[2] == [88, 88]
print("PASS native Solo and Tag duel setup and exactly-once 28-coin team payout with all six Tablet powers.")
