"""Validate legacy Tablet ownership projection without adding a second effect."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import campaign
import content
import random_cards
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import tablet

old = storage.read(Path(sys.argv[2]).resolve())
assert tablet.RESULTS not in old["players"][0]
room = TagCampaign.restore(old)
lead = room.players[0]
assert len(lead[tablet.STATE]["steps"]) == 1
assert len(lead[tablet.RESULTS]) == 1
entry = lead[tablet.RESULTS][0]
assert entry["id"] in content.ARTIFACTS
assert entry["name"] == "Duelist's Tribute"
assert entry["power"] == "+28 coins after each win"
assert [i["name"] for i in entry["inputs"]] == ["Puzzle", "Rod"]
assert room.shared["artifacts"] == old["shared"]["artifacts"]
assert room.shared["gold"] == old["shared"]["gold"]
assert entry["id"] not in lead["artifacts"]
assert random_cards.relic_allowed(lead, entry["id"]) is False
assert entry["id"] not in campaign.shop_relic_pool(lead)
for seat in (0, 1):
    assert room.view(seat)["run"][tablet.RESULTS] == [entry]
room = TagCampaign.restore(room.checkpoint())
assert room.view(0)["run"][tablet.RESULTS] == [entry]
assert room.view(1)["run"][tablet.RESULTS] == [entry]
assert room.shared["gold"] == old["shared"]["gold"]
print("PASS exact older-save migration, both ledgers, unchanged native relics and wallet, no random pool")
