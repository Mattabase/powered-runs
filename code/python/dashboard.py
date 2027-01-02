"""Team readiness and settled coin totals for the run overview."""

from functools import wraps

from . import bank


def install():
    import storage
    from tag_campaign import TagCampaign

    original = TagCampaign.view
    if getattr(original, "_powered_dashboard", False):
        return
    original_finish = TagCampaign.finish

    @wraps(original_finish)
    def finish(room, *args, **kwargs):
        lengths = [len(run.get("timeline", ())) for run in room.players]
        result = original_finish(room, *args, **kwargs)
        if room.phase in ("complete", "gameover") and all(
            len(run.get("timeline", ())) == previous + 1 for run, previous in zip(room.players, lengths)
        ):
            bank.finish_tag(room)
        for seat, (run, previous) in enumerate(zip(room.players, lengths)):
            timeline = run.get("timeline", ())
            if len(timeline) == previous + 1:
                # Shared bonuses settle after the native duel row is written.
                timeline[-1]["coins"] = run["last_gold"]
                if room.phase in ("complete", "gameover"):
                    # Refresh the same native history row after shared settlement.
                    with room.scope(seat):
                        storage.archive_run(run)
        return result

    @wraps(original)
    def view(room, seat):
        result = original(room, seat)
        other = 1 - seat
        if room.phase in ("shop", "lobby", "draft"):
            if room.choice_waiting(other) or room.reward_waiting(other):
                status = "Making a choice"
            elif room.ready[other] or room.shopping["locks"][other]:
                status = "Ready"
            else:
                status = "Preparing"
            result["run"]["powered_teammate_status"] = status
        return result

    view._powered_dashboard = True
    TagCampaign.view = view
    TagCampaign.finish = finish
