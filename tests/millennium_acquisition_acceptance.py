"""Witness acquisition from ordinary new runs with deterministic native battle results."""
from pathlib import Path
from random import Random
import sys

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root), str(root / "game")]
import game_path
game_path.install()
import campaign
import choice_relics
import reward_slots
import run_timeline
import storage
from tag_campaign import TagCampaign
from mods.m_powered_runs import mastery, piece_hunt, rest, tablet


def owned(run):
    return set(run.get("artifacts", ())) & set(mastery.ITEMS)


def select(run):
    options = run["relic_offer"]["options"]
    return next((key for key in (tablet.PASS, rest.HEAL, "powered_path_merchant")
                 if key in options), options[0])


def accept_rewards(run, accept):
    while (offer := run.get("reward_slots") or {}).get("pending"):
        slot = None
        if offer.get("kind") == "deck":
            slot = len(offer["choices"]) - 1 if (offer.get("powered_forge_pick") or offer.get("powered_evolution_pick")) else 0
        accept(slot)


def choices(players, apply, shared):
    for _ in range(45):
        for seat, player in enumerate(players):
            if not player.get("relic_offer"):
                continue
            title = player["relic_offer"]["title"]
            key = select(player)
            before = owned(shared)
            apply(seat, key)
            if owned(shared) != before:
                print("ACQUIRED", shared["round"], title, key, len(owned(shared)))
            break
        else:
            return
    raise AssertionError("Native choices did not clear")


rng = Random(190)
solo = campaign.new_run(0, rng, easy=True)
choices([solo], lambda _, key: choice_relics.choose_relic(solo, key, rng), solo)
campaign.fill_picks(solo)
for _ in range(run_timeline.length(solo)):
    campaign.routes(solo, rng)
    mark = solo.get(piece_hunt.MARK)
    opponent = mark["opponent"] if mark else solo["routes"][0]
    duel_id = f"natural-solo-{solo['round']}"
    solo.update(stage="duel", opponent=opponent, duel={"id": duel_id})
    campaign.finish_duel(solo, {"protocol": 1, "id": duel_id, "winner": 0, "lp": 8000}, rng)
    accept_rewards(solo, lambda slot: reward_slots.accept(solo, slot))
    choices([solo], lambda _, key: choice_relics.choose_relic(solo, key, rng), solo)
    if owned(solo) == set(mastery.ITEMS):
        break
assert owned(solo) == set(mastery.ITEMS)
assert solo["round"] < run_timeline.length(solo)
print("SOLO ITEMS COMPLETE", solo["round"], "out of", run_timeline.length(solo))

profile = storage.profile()
room = TagCampaign([0, 1], [profile, profile], seed=649, easy=True)
apply = lambda seat, key: room.apply(seat, "relic-pick", key)
choices(room.players, apply, room.shared)
for player in room.players:
    campaign.fill_picks(player)
for _ in range(run_timeline.length(room.players[0])):
    room.routes()
    mark = room.players[0].get(piece_hunt.MARK)
    for seat, player in enumerate(room.players):
        opponent = mark["opponent"] if not seat and mark else player["routes"][0]
        player.update(stage="duel", opponent=opponent, duel={"id": f"natural-tag-{room.shared['round']}-{seat}"})
    room.phase = "duel"
    room.finish(0, 8000, [])
    for seat, player in enumerate(room.players):
        accept_rewards(player, lambda slot: room.apply(seat, "reward-accept", slot))
    room.try_leave()
    choices(room.players, apply, room.shared)
    if owned(room.shared) == set(mastery.ITEMS):
        break
    if room.phase == "shop":
        room.leave_shop()
assert owned(room.shared) == set(mastery.ITEMS)
assert room.shared["round"] < run_timeline.length(room.players[0])
print("TAG ITEMS COMPLETE", room.shared["round"], "out of", run_timeline.length(room.players[0]))
