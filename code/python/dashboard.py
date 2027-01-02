"""Read-only team readiness for the run overview."""

from functools import wraps


def install():
    from tag_campaign import TagCampaign

    original = TagCampaign.view
    if getattr(original, "_powered_dashboard", False):
        return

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
