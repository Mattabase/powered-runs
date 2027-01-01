"""Bank receipts shared by the campaign and its merge tests."""

import json

MAX_BALANCE = 300
LEGACY = "legacy"


def account(raw=None):
    raw = raw if isinstance(raw, dict) else {}
    if raw.get("format") == 2:
        return raw
    coins, revision = raw.get("coins", 0), raw.get("revision", 0)
    return {
        "format": 2,
        "legacy": [max(0, revision) if type(revision) is int else 0,
                   min(MAX_BALANCE, max(0, coins)) if type(coins) is int else 0],
        "deposits": {},
        "claims": {},
        "conflicts": [],
    }


def unspent(value):
    remaining = dict(value["deposits"])
    remaining[LEGACY] = value["legacy"][1]
    for claim in value["claims"].values():
        for key, amount in claim.items():
            remaining[key] = remaining.get(key, 0) - amount
    return remaining


def summary(value):
    remaining = unspent(value)
    return {
        "coins": sum(max(0, amount) for amount in remaining.values()),
        "blocked": bool(value["conflicts"]) or any(amount < 0 for amount in remaining.values()),
    }


def deposit(value, key, amount, capacity):
    previous = value["deposits"].get(key)
    if previous is not None:
        if previous != amount:
            raise ValueError("This Bank deposit has a conflicting receipt.")
        return value
    status = summary(value)
    if status["blocked"] or not 0 < amount <= capacity - status["coins"]:
        raise ValueError("This Bank deposit exceeds the available capacity.")
    return {**value, "deposits": {**value["deposits"], key: amount}}


def plan_claim(value, limit):
    if summary(value)["blocked"]:
        return {}
    amounts = {}
    for key, available in sorted(unspent(value).items(), key=lambda item: (item[0] != LEGACY, item[0])):
        amount = min(available, limit)
        if amount > 0:
            amounts[key] = amount
            limit -= amount
        if not limit:
            break
    return amounts


def claim(value, key, amounts):
    if key in value["claims"]:
        return value if value["claims"][key] == amounts else None
    if summary(value)["blocked"]:
        return None
    remaining = unspent(value)
    if not amounts or any(not 0 < amount <= remaining.get(credit, 0)
                          for credit, amount in amounts.items()):
        return None
    return {**value, "claims": {**value["claims"], key: amounts}}


def merge(left, right):
    """Union distinct receipts. Hold conflicting histories for reconciliation."""
    local, remote = account(left), account(right)
    if not isinstance(left, dict):
        return remote
    if not isinstance(right, dict):
        return local
    result = account()
    conflicts = set(local["conflicts"]) | set(remote["conflicts"])
    lbase, rbase = local["legacy"], remote["legacy"]
    if isinstance(left, dict) and left.get("format") == 2 and not (
            isinstance(right, dict) and right.get("format") == 2):
        result["legacy"] = lbase
        if rbase[0] > lbase[0] or (rbase[0] == lbase[0] and rbase[1] != lbase[1]):
            conflicts.add(f"legacy:{rbase[0]}:{rbase[1]}")
    elif isinstance(right, dict) and right.get("format") == 2 and not (
            isinstance(left, dict) and left.get("format") == 2):
        return merge(right, left)
    else:
        result["legacy"] = max((lbase, rbase), key=lambda row: (row[0], -row[1]))
        if lbase != rbase and isinstance(left, dict) and left.get("format") == 2:
            conflicts.update(f"legacy:{revision}:{coins}" for revision, coins in (lbase, rbase))
    for field in ("deposits", "claims"):
        for key in local[field].keys() | remote[field].keys():
            a, b = local[field].get(key), remote[field].get(key)
            if a is None or b is None or a == b:
                result[field][key] = b if a is None else a
            else:
                variants = sorted(json.dumps(value, sort_keys=True) for value in (a, b))
                conflicts.update(f"{field}:{key}:{variant}" for variant in variants)
                result[field][key] = json.loads(variants[0])
    result["conflicts"] = sorted(conflicts)
    return result
