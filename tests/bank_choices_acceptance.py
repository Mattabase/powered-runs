"""Native manual bank and selectable shared deposit acceptance."""
from pathlib import Path
import json
import sys

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import mobile_backend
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
host["powered_bank_account_id"] = "test-host"
guest["powered_bank_account_id"] = "test-guest"
room = TagCampaign([0, 1], [host, guest], seed=649, easy=True)

start = room.shared["gold"]
assert bank._account(room.profiles[0])["coins"] == 90
assert bank._account(room.profiles[1])["coins"] == 30
assert all("Bank withdrawal" in p["relic_offer"]["title"] for p in room.players)
opening = room.checkpoint()
room.apply(0, "relic-pick", "powered_bank_withdraw_25")

room = TagCampaign.restore(room.checkpoint())
assert room.shared["gold"] == start + 25
assert [bank._account(p)["coins"] for p in room.profiles] == [65, 30]
room.apply(1, "relic-pick", bank.KEEP)
storage.write(storage.tag_slot_path(2), room.checkpoint())
storage.write(storage.ROOT / "profile.json", host)
mobile_backend.dispatch(json.dumps({"action": "tag-resume", "value": {
    "slot": 2, "code": "TEST1", "profiles": [host, guest],
}}))
room = mobile_backend.tag_session
assert [bank._account(p)["coins"] for p in room.profiles] == [65, 30]
assert bank._account(storage.profile())["coins"] == 65
stale = TagCampaign.restore(opening)
stale.profiles[0] = storage.profile()
try:
    stale.apply(0, "relic-pick", "powered_bank_withdraw_25")
except ValueError as error:
    assert "already paid" in str(error)
else:
    raise AssertionError("An older checkpoint repaid an existing withdrawal")
assert stale.shared["gold"] == start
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

guest_run = TagCampaign.restore(opening)
guest_run.apply(1, "relic-pick", "powered_bank_withdraw_25")
storage.write(storage.tag_slot_path(3), guest_run.checkpoint())
newer_guest = {**guest, bank.BANK: bank_ledger.deposit(guest[bank.BANK], "another-run", 8, 150)}
mobile_backend.dispatch(json.dumps({"action": "tag-resume", "value": {
    "slot": 3, "code": "GUEST", "profiles": [storage.profile(), newer_guest],
}}))
assert mobile_backend.tag_session.shared["gold"] == start + 25
assert bank._account(mobile_backend.tag_session.profiles[1])["coins"] == 13
replacement = {**profile_with_saved(40), bank.ACCOUNT_ID: "replacement-guest"}
mobile_backend.dispatch(json.dumps({"action": "tag-resume", "value": {
    "slot": 3, "code": "OTHER", "profiles": [storage.profile(), replacement],
}}))
assert mobile_backend.tag_session.profiles[1][bank.BANK] == replacement[bank.BANK]
print("PASS guest-only receipt merge retains a later deposit and does not migrate a previous guest's Bank")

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

saved_guest = guest_run.profiles[1]
blank_host = {**host, bank.BANK: bank_ledger.account()}
auto_room = TagCampaign([0, 1], [blank_host, saved_guest], seed=650, easy=True)
assert auto_room.players[0].get(bank.PAYOUT) is None
assert auto_room.players[1][bank.PAYOUT]["coins"] == 5
assert bank._account(auto_room.profiles[1])["coins"] == 0
reopened = TagCampaign.restore(auto_room.checkpoint())
assert reopened.shared["gold"] == auto_room.shared["gold"]
assert bank._account(reopened.profiles[1])["coins"] == 0
print("PASS guest-only automatic payout credits the new run once")
