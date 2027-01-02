"""Verify reversible Tablet ownership from normal relic choice actions."""
from pathlib import Path
import sys
root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import campaign
import choice_relics
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import mastery, tablet, unfusion

fixture = storage.read(Path(sys.argv[2]).resolve())
room = TagCampaign.restore(fixture)
room.phase = "shop"
for player in room.players:
    player.update(stage="shop", relic_offer=None, relic_picks=0)
lead = room.players[0]
gold = room.shared["gold"]
original = lead["artifacts"][:]
receipt = lead.get(tablet.PAID)
sealed = lead[tablet.RESULTS][0]["id"]
room.apply(0, "relic-pick", unfusion.OPEN)
room.apply(0, "relic-pick", sealed)
room.apply(0, "relic-pick", unfusion.APPROVE)
room = TagCampaign.restore(room.checkpoint())
assert len(room.players[0][tablet.RESULTS]) == 1
room.apply(1, "relic-pick", unfusion.CANCEL)
assert len(room.players[0][tablet.RESULTS]) == 1
room.apply(0, "relic-pick", unfusion.OPEN)
room.apply(0, "relic-pick", sealed)
room.apply(0, "relic-pick", unfusion.APPROVE)
room.apply(1, "relic-pick", unfusion.APPROVE)
assert room.players[0][tablet.RESULTS] == []
assert all(view["run"][tablet.RESULTS] == [] for view in (room.view(0), room.view(1)))
assert room.shared["gold"] == gold and room.players[0]["artifacts"] == original
assert room.players[0].get(tablet.PAID) == receipt
assert room.players[0][tablet.VISIT] == tablet._visit(room.players[0])

solo = dict(room.players[0])
solo.pop("history_mode")
solo.pop(unfusion.VISIT)
solo["artifacts"] = list(mastery.ITEMS)
solo[tablet.STATE] = {"version":1,"mode":"fixed","steps":[]}
for recipe in tablet.FIXED:
    step = tablet.preview(solo, recipe)
    solo[tablet.STATE]["steps"].append(step)
tablet.restore_results(solo)
capstone = tablet.FIXED_RESULTS["powered_tablet_eye"]
assert list(unfusion.candidates(solo)) == [capstone]
choice_relics.choose_relic(solo, unfusion.OPEN)
choice_relics.choose_relic(solo, capstone)
choice_relics.choose_relic(solo, unfusion.APPROVE)
assert len(solo[tablet.RESULTS]) == 5
assert "powered_tablet_eye" in tablet.candidates(solo)
assert tablet._setup(solo, 8000, 8000, 5, 5) == (8000, 7500, 6, 5)
assert solo["artifacts"] == list(mastery.ITEMS)
print("PASS Tag defer and rejoin, Solo fixed capstone leaf, unchanged wallet, originals and receipts")
