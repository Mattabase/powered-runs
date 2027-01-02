"""Restore pending mod choices around native victory selections."""

from functools import wraps
from pathlib import Path


def native_choice_pending(players):
    return any(run.get("powered_forge_choices") or run.get("powered_evolution_pending") or
               ((offer := (run.get("reward_slots") or {})).get("kind") == "deck" and offer.get("pending"))
               for run in players)


def mystery_gamble_pending(run):
    from . import mystery
    return bool((run.get(mystery.PENDING) or {}).get("awaiting_teammate"))


def install():
    import choice_relics
    import reward_slots
    import storage
    from tag_campaign import TagCampaign
    from . import bank, mystery, paths, piece_hunt, rest, tablet, expedition

    def advance(players):
        lead = players[0]
        rest_state = lead.get(rest.STATE) or {}
        if (lead.get("relic_offer") or rest_state.get("preview") or rest_state.get("bargain")
                or lead.get(tablet.PROPOSAL) or lead.get("powered_unfusion_proposal")
                or lead.get(bank.TAG_PROPOSAL) or mystery_gamble_pending(lead) or native_choice_pending(players)):
            return
        paths._queue(lead)
        rest._queue(lead, players)
        piece_hunt._queue(lead)
        mystery._queue(lead)
        tablet.queue(players)
        expedition.queue(lead)

    original_accept = reward_slots.accept
    if getattr(original_accept, "_powered_pending_choices", False):
        return
    original_try_leave = TagCampaign.try_leave
    original_finish = TagCampaign.finish
    original_restore = TagCampaign.restore.__func__
    original_choose = choice_relics.choose_relic
    original_read = storage.read

    @wraps(original_accept)
    def accept(run, *args, **kwargs):
        outcome = original_accept(run, *args, **kwargs)
        if run.get("history_mode") != "tag":
            advance([run])
        return outcome

    @wraps(original_choose)
    def choose(run, *args, **kwargs):
        outcome = original_choose(run, *args, **kwargs)
        if run.get("history_mode") != "tag":
            advance([run])
        return outcome

    @wraps(original_try_leave)
    def leave(room):
        if room.phase == "shop":
            advance(room.players)
        return original_try_leave(room)

    @wraps(original_finish)
    def finish(room, *args, **kwargs):
        outcome = original_finish(room, *args, **kwargs)
        if room.phase == "shop":
            advance(room.players)
        return outcome

    @classmethod
    def restore(cls, data):
        room = original_restore(cls, data)
        if room.phase == "shop":
            advance(room.players)
        return room

    @wraps(original_read)
    def read(path, *args, **kwargs):
        run = original_read(path, *args, **kwargs)
        file = Path(path)
        if (file.parent == storage.ROOT and file.suffix == ".json"
                and (file.stem == "run" or file.stem.removeprefix("run-").isdigit())
                and isinstance(run, dict) and run.get("stage") == "shop"
                and run.get("history_mode") != "tag"):
            advance([run])
        return run

    accept._powered_pending_choices = True
    reward_slots.accept = accept
    choice_relics.choose_relic = choose
    storage.read = read
    TagCampaign.try_leave = leave
    TagCampaign.finish = finish
    TagCampaign.restore = restore
