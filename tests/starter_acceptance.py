"""Native starter previews, legal pool supplement, and separate Tag saved seats."""
from pathlib import Path
from random import Random
import sys

runtime = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(runtime), str(runtime / "game")]
import game_path
game_path.install()
import campaign
import choice_relics
import content
import mod_events
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import mastery, starter

profile = storage.profile()
profile.pop(mastery.PROFILE_KEY, None)
storage.write(storage.ROOT / "profile.json", profile)
options = mod_events.options()["powered-runs"]

rng = Random(152)
run = campaign.new_run(0, rng, easy=True)
assert run["relic_offer"]["title"] == mastery.REGULAR_TITLE
choice_relics.choose_relic(run, run["relic_offer"]["options"][0])
assert run["relic_offer"]["title"] == mastery.ITEM_TITLE
choice_relics.choose_relic(run, run["relic_offer"]["options"][0])
assert run["relic_offer"]["title"] == starter.TITLE
original_pool, original_deck, original_relics = run["pool"][:], run["selected"][:], run["artifacts"][:]
offer = run["relic_offer"]["options"]
identities = [starter._deck_identity(run, starter._trial(campaign, run, key)) for key in offer]
assert len(identities) == len(set(identities))
print("SOLO OPENING OPTIONS", offer)
choice_relics.choose_relic(run, starter.BASELINE)
assert run["selected"] == original_deck and run["pool"] == original_pool
choice_relics.choose_relic(run, starter.BACK)
assert run["relic_offer"]["title"] == starter.TITLE
assert run["selected"] == original_deck and run["pool"] == original_pool
if starter.SUPPLEMENT in offer:
    choice_relics.choose_relic(run, starter.SUPPLEMENT)
    added = run[starter.STATE]["preview"]["plan"]["card"]
    assert run["relic_offer"]["title"] == "Starter pack supplement"
    assert run[starter.STATE]["preview"]["display"]["supplement"] == added
    assert added in run[starter.STATE]["preview"]["display"]["added"]
    assert any(added in content.PACK_BY_ID[pack]["common"] for pack in run["pack_ids"])
    assert run["pool"] == original_pool
    choice_relics.choose_relic(run, starter.CONFIRM)
    assert run["pool"] == [*original_pool, added]
else:
    raise AssertionError("The seeded weak starter should have a legal supplement")
assert campaign.validate(run) is None
assert run["artifacts"] == original_relics
try:
    choice_relics.choose_relic(run, starter.CONFIRM)
except ValueError:
    pass
else:
    raise AssertionError("Replayed confirmation was accepted")

options.update(starting_relics="off", millennium_starters="off", mastery_pace="generous_paths_off")
room = TagCampaign([0, 1], [profile, profile], seed=155, easy=True)
assert all(p["relic_offer"]["title"] == starter.TITLE for p in room.players)
room.apply(0, "relic-pick", starter.BASELINE)
room = TagCampaign.restore(room.checkpoint())
assert room.players[0][starter.STATE]["preview"]["style"] == starter.BASELINE
assert room.players[1]["relic_offer"]["title"] == starter.TITLE
room.apply(0, "relic-pick", starter.CONFIRM)
guest = room.players[1]
pool = guest["pool"][:]
choice = starter.SUPPLEMENT if starter.SUPPLEMENT in guest["relic_offer"]["options"] else guest["relic_offer"]["options"][-1]
room.apply(1, "relic-pick", choice)
room = TagCampaign.restore(room.checkpoint())
room.apply(1, "relic-pick", starter.CONFIRM)
room = TagCampaign.restore(room.checkpoint())
assert room.players[0][starter.STATE]["style"] == starter.BASELINE
assert room.players[1][starter.STATE]["style"] == choice
assert len(room.players[1]["pool"]) - len(pool) == (choice == starter.SUPPLEMENT)
assert all(campaign.validate(player) is None for player in room.players)
options["mastery_quick_start"] = "off"
vanilla = campaign.new_run(0, Random(152))
assert starter.STATE not in vanilla
print("PASS native starter sequence, preview/cancel, one legal supplement, per-seat Tag receipts and opt-out")
