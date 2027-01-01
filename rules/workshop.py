"""Give one workshop pass for the matching encounter."""

import mod_events

MOD_ID = "powered-runs"
WORKSHOP_PASS = "workshop_pass"
WORKSHOP_ROUTES = "powered_workshop_routes"


def apply(run, info):
    # Clearing an unused pass when leaving the shop prevents carrying it forward.
    if info.get("when") == "shop_left":
        mod_events.change_vars(run, MOD_ID, {"name": WORKSHOP_PASS, "set": 0})
        return

    marked = run.get(WORKSHOP_ROUTES) or {}
    if (
        not info.get("boss")
        and run.get("history_mode") != "tag"
        and mod_events.options().get(MOD_ID, {}).get("workshop", "one") != "off"
        and marked.get("loop") == run.get("loop", 0)
        and marked.get("duel") == info.get("duel")
        and str(info.get("opponent")) in marked.get("opponents", [])
    ):
        run.pop(WORKSHOP_ROUTES, None)
        mod_events.change_vars(run, MOD_ID, {"name": WORKSHOP_PASS, "set": 1})
