"""Campaign qualification is per seat and grants one account-sidegrade unlock."""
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
import run_timeline
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import elite, expedition, starter, trials

options = mod_events.options()["powered-runs"]
options.update(mastery_quick_start="fast_trials", starting_relics="off", millennium_starters="off",
               mastery_pace="generous_paths_off", bank_cap="off")
run = campaign.new_run(0, Random(152), easy=False)
for _ in range(8):
    offer = run.get("relic_offer")
    if not offer or offer["title"] == trials.TITLE:
        break
    choices = offer["options"]
    choice_relics.choose_relic(run, next((x for x in choices if x.endswith("_confirm")), choices[0]))
assert run["relic_offer"]["title"] == trials.TITLE
choice_relics.choose_relic(run, trials.HOLD)
assert run[trials.STATE]["status"] == "active"
assert not trials.qualified(campaign, run, 0, 3999)
assert trials.qualified(campaign, run, 0, 4000)
progress = run[trials.STATE]
for round_index in range(3):
    trials.advance(run, round_index, "win-" + str(round_index), True, False)
assert progress["wins"] == 3
trials.advance(run, 2, "win-2", True, False)
assert progress["wins"] == 3
trials.advance(run, 3, "loss", False, False)
assert progress["status"] == "failed"
trials.advance(run, 4, "win-4", True, True)
assert progress["status"] == "failed"
run[trials.STATE] = {"status":"active","type":trials.HOLD,"wins":0}
trials.advance(run, 0, "gap", True, True)
assert run[trials.STATE]["status"] == "failed"
run[trials.STATE] = {"status":"active","type":trials.HOLD,"wins":8}
assert trials.advance(run,8,"finish",True,True)
assert not trials.advance(run,8,"finish",True,True)
assert trials.merge({trials.PROFILE:[trials.HOLD]}, {trials.PROFILE:[trials.CURVE]}, {})[trials.PROFILE] == sorted([trials.CURVE,trials.HOLD])

rng = Random(152)
fresh = campaign.new_run(0, rng, easy=False)
for _ in range(12):
    offer = fresh.get("relic_offer")
    if not offer:
        break
    choices = offer["options"]
    key = trials.HOLD if offer["title"] == trials.TITLE else next((k for k in choices if k.endswith("_confirm")), choices[0])
    choice_relics.choose_relic(fresh, key)
assert fresh[trials.STATE]["status"] == "active"
for visit in range(run_timeline.length(fresh)):
    campaign.routes(fresh, rng)
    key = f"trial-full-campaign-{visit}"
    fresh.update(stage="duel", opponent=fresh["routes"][0], duel={"id":key,"round":visit})
    campaign.finish_duel(fresh, {"protocol":1,"id":key,"winner":0,"lp":8000}, rng)
    for _ in range(6):
        offer = fresh.get("reward_slots") or {}
        if not offer.get("pending"):
            break
        reward_slots.accept(fresh, len(offer["choices"]) - 1 if offer.get("kind") == "deck" else None)
    for _ in range(12):
        offer = fresh.get("relic_offer")
        if not offer:
            break
        options = offer["options"]
        choice = next((k for k in options if k.endswith(("_pass", "_heal", "_confirm"))), options[0])
        choice_relics.choose_relic(fresh, choice)
assert fresh["stage"] == "complete"
assert fresh[trials.STATE]["status"] == "complete"
assert trials.HOLD in trials.unlocked(storage.profile())

profile = storage.profile()
profile.pop(trials.PROFILE, None)
room = TagCampaign([0, 1], [profile, profile], seed=584, easy=False)
for seat, player in enumerate(room.players):
    for _ in range(12):
        offer = player.get("relic_offer")
        if not offer:
            break
        offered = offer["options"]
        key = (trials.HOLD if seat == 1 else trials.SKIP) if offer["title"] == trials.TITLE else next(
            (key for key in offered if key.endswith("_confirm")), offered[0])
        room.apply(seat, "relic-pick", key)
assert room.players[1][trials.STATE]["status"] == "active"
assert room.players[0][trials.STATE]["status"] == "skipped"
for visit in range(run_timeline.length(room.players[0])):
    room.routes()
    for seat, player in enumerate(room.players):
        player.update(stage="duel", opponent=player["routes"][seat], duel={"id":f"trial-tag-{visit}-{seat}","round":visit})
    if visit == run_timeline.length(room.players[0]) - 1:
        lead = room.players[0]
        # Stage a saved cash expedition on the final route to exercise late settlement.
        loop, index = elite._visit(lead)
        lead[expedition.STATE] = {"loop": loop, "step": 2, "payoff": "coins"}
        lead[expedition.MARK] = {"visit": [loop, index], "choices": {str(lead["opponent"]): ["finish", "Supply chest"]}}
    room.phase = "duel"
    room.finish(0, 8000, [])
    if room.phase == "shop":
        for seat, player in enumerate(room.players):
            for _ in range(6):
                offer = player.get("reward_slots") or {}
                if not offer.get("pending"):
                    break
                room.apply(seat, "reward-accept", len(offer["choices"]) - 1 if offer.get("kind") == "deck" else None)
        room.leave_shop()
    if visit == 4:
        room = TagCampaign.restore(room.checkpoint())
assert room.phase == "complete"
assert room.players[1][trials.STATE]["status"] == "complete"
assert trials.HOLD in trials.unlocked(room.profiles[1])
assert trials.HOLD not in trials.unlocked(room.profiles[0])


def check_archives(tag, result):
    for seat, player in enumerate(tag.players):
        with tag.scope(seat):
            rows = [row for row in storage.profile()["run_history"]
                    if row["id"] == f"{player['history_id']}:{player.get('loop', 0)}"]
        assert len(rows) == 1
        assert rows[0]["result"] == result
        assert rows[0]["gold"] == tag.shared["gold"]
        assert rows[0]["timeline"][-1]["coins"] == player["last_gold"]


assert all(player["last_rewards"]["Expedition complete"] == expedition.COINS for player in room.players)
check_archives(room, "complete")

lost = TagCampaign([0, 1], [profile, profile], seed=585, easy=False)
for seat, player in enumerate(lost.players):
    player.update(stage="duel", opponent=player["routes"][seat], duel={"id": f"trial-tag-loss-{seat}", "round": 0})
lost.phase = "duel"
lost.finish(1, 0, [])
assert lost.phase == "gameover"
check_archives(lost, "lost")
print("PASS Trial qualification, account merge and both seats' terminal Tag archives")


# Put the earned guest profile at seat zero for a new run. A bounded fixture
# pool puts tribute monsters in the auto deck and leaves weak starters to test
# a genuinely distinct option independently of random pack draws.
mod_events.options()['powered-runs']['mastery_quick_start'] = 'fast'
room = TagCampaign([1, 1], room.profiles[::-1], seed=152, easy=True)
run = room.players[0]
guaranteed = run['guaranteed'][:]
monsters = [(cid, card) for cid, card in campaign.BY_ID.items() if cid not in guaranteed
            and card['data'].get('type', 0) & 1 and not campaign.is_extra(cid)]
weak = [cid for cid, card in monsters if campaign.normal_starter(cid) and card['atk'] <= 200 and card['defense'] <= 300][:18]
strong = [cid for cid, card in monsters if card['level'] > 4 and card['atk'] >= 2650][:25]
for seat, player in enumerate(room.players):
    player.update(pool=guaranteed+weak+strong, selected=list(range(len(guaranteed))), relic_offer=None, guaranteed=guaranteed)
    player[starter.STATE] = {'pending': True}
    with room.scope(seat):
        starter.queue(campaign, player)
assert starter.TACTICAL in room.players[0]['relic_offer']['options']
assert starter.TACTICAL not in room.players[1]['relic_offer']['options']
room.apply(0, 'relic-pick', starter.TACTICAL)
room = TagCampaign.restore(room.checkpoint())
expected = room.players[0][starter.STATE]['preview']['plan']['selected'][:]
other = room.players[1]['selected'][:]
room.apply(0, 'relic-pick', starter.CONFIRM)
assert room.players[0]['selected'] == expected
assert room.players[1]['selected'] == other
assert not campaign.validate(room.players[0])
print('PASS distinct Low-curve preview and exact legal confirmation across a seat-scoped checkpoint')
with room.scope(0):
    player = room.players[0]
    player.update(pool=guaranteed+weak, selected=list(range(len(guaranteed))), relic_offer=None)
    player[starter.STATE] = {'pending': True}
    starter.queue(campaign, player)
    assert starter.TACTICAL not in player['relic_offer']['options']
print('PASS identical Low-curve variant is omitted')
