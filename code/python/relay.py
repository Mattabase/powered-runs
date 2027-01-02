"""One team bonus for a completed Tag Relay Contract."""

import mod_events

MOD_ID = "powered-runs"
KEY = "powered_relay"
EVENT = "powered_relay_attack"
OWN_ATTACK = "powered_relay_own_attack"
MODE_LABELS = {
    "handoff": "Summon a monster, then have your teammate attack with it",
    "shared_assault": "Both teammates attack with team summons, including at least one handoff",
    "round_trip": "Both teammates summon a monster that the other attacks with",
}


def settings():
    options = mod_events.options().get(MOD_ID, {})
    mode = options.get("relay_contract", "handoff").partition("_contracts_")[0]
    coins = {"20": 20, "35": 35, "50": 50}.get(options.get("relay_coins", "35"), 35)
    return {"mode": mode, "coins": coins}


def preview(contract):
    label = MODE_LABELS.get(contract.get("mode"))
    if label:
        return f"Team Relay (any route): {label} and win for +{contract['coins']} coins"
    return ""


def reward(contract, events):
    mode = contract.get("mode")
    if mode not in MODE_LABELS:
        return 0
    directions = {
        (event.get("setup_seat"), event.get("attack_seat"))
        for event in events
        if isinstance(event, dict)
        and event.get("kind") == EVENT
        and type(event.get("setup_seat")) is int
        and type(event.get("attack_seat")) is int
        and (event["setup_seat"], event["attack_seat"]) in ((0, 1), (1, 0))
    }
    if mode == "shared_assault":
        attackers = {attack for _, attack in directions}
        attackers.update(
            event["attack_seat"] for event in events
            if isinstance(event, dict) and event.get("kind") == OWN_ATTACK
            and type(event.get("attack_seat")) is int and event["attack_seat"] in (0, 1)
        )
        return contract["coins"] if directions and attackers == {0, 1} else 0
    threshold = 2 if mode == "round_trip" else 1
    return contract["coins"] if len(directions) >= threshold else 0
