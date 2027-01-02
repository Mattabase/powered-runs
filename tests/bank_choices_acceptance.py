"""Native manual bank and selectable shared deposit acceptance."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import campaign
import mod_events
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import bank, bank_ledger

options = mod_events.options()["powered-runs"]
options.update(starting_relics="off", millennium_starters="off", mastery_quick_start="off",
               mastery_pace="generous_paths_off", bank_cap="150_manual", bank_tag="choose")

def profile_with_saved(amount):
    return {**storage.profile(), bank.BANK: bank_ledger.account({"coins": amount, "revision": 1})}

host = profile_with_saved(90)
guest = profile_with_saved(30)
room = TagCampaign([0, 1], [host, guest], seed=649, easy=True)

start = room.shared["gold"]
assert bank._account(room.profiles[0])["coins"] == 90
assert bank._account(room.profiles[1])["coins"] == 30
assert all("Bank withdrawal" in p["relic_offer"]["title"] for p in room.players)
room.apply(0, "relic-pick", "powered_bank_withdraw_25")

room = TagCampaign.restore(room.checkpoint())
assert room.shared["gold"] == start + 25
assert [bank._account(p)["coins"] for p in room.profiles] == [65, 30]
room.apply(1, "relic-pick", bank.KEEP)
try:
    room.apply(0, "relic-pick", "powered_bank_withdraw_25")

except ValueError:
    pass
else:
    raise AssertionError("Repeated withdrawal was accepted")
assert room.shared["gold"] == start + 25
assert [bank._account(p)["coins"] for p in room.profiles] == [65, 30]

room.phase = "shop"
room.shared["round"] = 1
room.sync()
for p in room.players:
    p["relic_offer"] = None
    p["relic_picks"] = 0
room.leave_shop()
assert room.players[0]["relic_offer"]["options"] == [*bank.DEPOSIT_CHOICES, bank.DECLINE]
room.apply(0, "relic-pick", "powered_bank_tag_25")
assert room.shared["gold"] == start + 25
room.apply(0, "relic-pick", bank.AGREE)
assert room.shared["gold"] == start + 25
room = TagCampaign.restore(room.checkpoint())
room.apply(1, "relic-pick", bank.AGREE)
# Native checkout usually requires shop locks. Apply leave after its consent gate.
if room.phase == "shop":
    room.leave_shop()
assert room.shared["gold"] == start - 25
assert [bank._account(p)["coins"] for p in room.profiles] == [90, 55]
assert room.shared[bank.TAG_DEPOSIT] == 25
assert all(not p.get(bank.MANUAL, {}).get("pending") for p in room.players)
print("PASS 90/30 personal savings, 25/0 withdrawal, restored receipt, selectable shared deposit and no early wallet change")

from mods.m_powered_runs import paths
from random import Random
import choice_relics

options.update(mastery_pace="generous", bank_cap="150_manual", bank_tag="off")
storage.write(storage.ROOT / "profile.json", profile_with_saved(90))
solo = campaign.new_run(0, Random(101), easy=True)
assert solo.get(bank.PAYOUT) is None
choice_relics.choose_relic(solo, "powered_bank_withdraw_25")
assert bank._account(storage.profile())["coins"] == 65
solo.update(stage="shop", round=1, powered_path={"key": "merchant", "rank": 3})
before = solo["gold"]
request = {"ref": bank.MENU_PREFIX + "1", "action": 0}
first = mod_events.reward(solo, request, Random(14))
second = mod_events.reward(solo, request, Random(15))
assert first["banked"] == 25 + paths.merchant_interest(solo)
assert second["banked"] == 25
assert solo["gold"] == before - 50
try:
    choice_relics.choose_relic(solo, "powered_bank_withdraw_25")
except ValueError:
    pass
else:
    raise AssertionError("A same-run deposit reopened the withdrawal")
options["bank_cap"] = "150"
new = campaign.new_run(0, Random(102), easy=True)
assert new[bank.PAYOUT]["coins"] == 130
print("PASS manual gate before opening credit, capped first-deposit interest, no same-run withdrawal and default automatic claim")
