"""Reversible receipts for audited stateless native recipes."""

from collections import Counter
from copy import deepcopy
from functools import wraps
from uuid import uuid4

RECORDS = "powered_native_fusions"
# Complete Collection clones the captured fusion function with a single-recipe
# ORDER in its globals when its own confirmation is accepted.
ORDER = None
RECIPES = {
    "chaos_orb": ("light", "dark"),
    "amazoness_village": ("amazoness_standard", "amazoness_hunters"),
    "relic_atlas_citadel_network": ("relic_atlas_central_anchor", "relic_atlas_outer_outposts"),
    "tag_teamwork_coordinated_assault": ("tag_teamwork_crossfire", "tag_teamwork_battle_buddies"),
}


def _recipe(result):
    import relic_fusions

    expected = RECIPES.get(result)
    if (expected and tuple(relic_fusions.RECIPES.get(result, ())) == expected
            and result not in relic_fusions.NEEDED and result not in relic_fusions.REQUIRED):
        return expected
    return ()


def _safe(run, keys):
    return (not set(keys) & set(run.get("cursed_artifacts") or ())
            and run.get("mirror_copy") not in keys)


def _name(key):
    import content

    return content.ARTIFACTS.get(key, (key,))[0]


def _parts(record):
    if not isinstance(record, dict) or not isinstance(record.get("inputs"), list):
        return []
    inputs = record["inputs"]
    if (not all(isinstance(copy, dict) and isinstance(copy.get("id"), str)
                and isinstance(copy.get("copy"), str) and copy.get("charges") is None for copy in inputs)
            or len({copy["copy"] for copy in inputs}) != len(inputs)):
        return []
    return [copy["id"] for copy in inputs]


def choices(run):
    artifacts = Counter(run.get("artifacts") or ())
    entries = {}
    for result, record in (run.get(RECORDS) or {}).items():
        recipe = _recipe(result)
        if (not recipe or tuple(_parts(record)) != recipe or record.get("version") != 1
                or record.get("owner") not in ("solo", "team") or type(record.get("active")) is not bool):
            continue
        keys = (result, *recipe)
        if not _safe(run, keys):
            continue
        if record["active"] and artifacts[result] == 1 and not any(artifacts[key] for key in recipe):
            operation = "unfuse"
        elif not record["active"] and not artifacts[result] and all(artifacts[key] == 1 for key in recipe):
            operation = "refuse"
        else:
            continue
        entries[result] = {
            "id": result, "name": _name(result), "receipt": record["id"], "kind": "native",
            "operation": operation, "owner": record["owner"],
            "inputs": [{"id": key, "kind": "relic", "name": _name(key)} for key in recipe],
        }
    return entries


def apply(run, entry):
    result = entry["id"]
    if choices(run).get(result) != entry:
        raise ValueError("The fusion inventory changed. Review the shop again.")
    record = run[RECORDS][result]
    parts = _parts(record)
    artifacts = run["artifacts"][:]
    if record["active"]:
        artifacts.remove(result)
        artifacts.extend(parts)
        run.setdefault("rd_deferred", {})[result] = parts
    else:
        for key in parts:
            artifacts.remove(key)
        artifacts.append(result)
        (run.get("rd_deferred") or {}).pop(result, None)
    run["artifacts"] = artifacts
    record.update(active=not record["active"], id=uuid4().hex)
    expose(run)


def has_unsupported(run):
    import relic_fusions

    available = choices(run)
    return any(result in relic_fusions.RECIPES and result not in available for result in run.get("artifacts", ()))


def expose(run):
    run["powered_unfusion_native"] = list(choices(run).values())
    run["powered_unfusion_unsupported"] = has_unsupported(run)


def _detach_transferred(run, key):
    records = run.get(RECORDS) or {}
    return {result: record for result, record in records.items()
            if key not in ((result,) if record.get("active") else _parts(record))}


def install():
    import campaign
    import mod_hooks
    import relic_fusions
    import storage
    from tag_campaign import TagCampaign

    orig_fuse = relic_fusions.fuse
    if getattr(orig_fuse, "_powered_native_fusion_receipts", False):
        return
    orig_buy = TagCampaign.buy_carts
    orig_start = mod_hooks.run_started
    orig_read = storage.read
    orig_view = TagCampaign.view
    purchases = []

    def observe_sales():
        original = getattr(campaign, "sell_relic", None)
        if original is None or getattr(original, "_powered_native_fusion_sale", False):
            return

        @wraps(original)
        def sell(run, key):
            records = run.get(RECORDS)
            if not records:
                return original(run, key)
            pruned = _detach_transferred(run, key)
            run[RECORDS] = pruned
            expose(run)
            try:
                return original(run, key)
            except Exception:
                run[RECORDS] = records
                expose(run)
                raise

        sell._powered_native_fusion_sale = True
        campaign.sell_relic = sell

    @wraps(orig_start)
    def start(*args, **kwargs):
        observe_sales()
        return orig_start(*args, **kwargs)

    @wraps(orig_read)
    def read(*args, **kwargs):
        observe_sales()
        return orig_read(*args, **kwargs)

    @wraps(orig_buy)
    def buy(room):
        purchases.append(room)
        try:
            return orig_buy(room)
        finally:
            purchases.pop()

    @wraps(orig_view)
    def view(room, seat):
        if getattr(relic_fusions, "rd_choices", False):
            action = TagCampaign.apply
            if not getattr(action, "_powered_manual_fusion_observer", False):
                @wraps(action)
                def observe(current, who, name, value):
                    if name != "rd-fusion":
                        return action(current, who, name, value)
                    purchases.append(current)
                    try:
                        return action(current, who, name, value)
                    finally:
                        purchases.pop()

                observe._powered_manual_fusion_observer = True
                TagCampaign.apply = observe
        return orig_view(room, seat)

    @wraps(orig_fuse)
    def fuse(run):
        before = Counter(run.get("artifacts") or ())
        old = run.get(RECORDS) or {}
        records = {result: record for result, record in old.items()
                   if (isinstance(record, dict) and _parts(record) and
                       (before[result] == 1 if record.get("active") else all(before[key] == 1 for key in _parts(record))))}
        if records != old:
            run[RECORDS] = records
        original_order = relic_fusions.ORDER
        requested = ORDER if ORDER is not None else original_order
        guarded = {key for record in records.values() if _parts(record) and record.get("active") is False
                   for key in _parts(record)}
        # Synchronous native invocation. Preserve Complete Collection's
        # explicit recipe and hide recipes that consume separated parts.
        if ORDER is not None or guarded:
            relic_fusions.ORDER = [key for key in requested
                                   if not guarded.intersection(relic_fusions.RECIPES[key])]
        try:
            made = orig_fuse(run)
        finally:
            if ORDER is not None or guarded:
                relic_fusions.ORDER = original_order
        if not made:
            if records != old:
                expose(run)
            return made
        after = Counter(run.get("artifacts") or ())
        room = purchases[-1] if purchases else None
        buyer = next((seat for seat, player in enumerate(room.players) if run is player), None) if room else None
        team = run.get("history_mode") == "tag" or buyer is not None
        # A Tag fusion outside a recognized purchase does not expose a durable
        # shared owner record at this hook.
        if team and buyer is None:
            return made
        records = deepcopy(records)
        for fusion in made:
            result = fusion["relic"]
            parts = _recipe(result)
            records.pop(result, None)
            if (not parts or tuple(fusion["pieces"]) != parts or before[result] or after[result] != 1
                    or any(before[key] != 1 or after[key] for key in parts) or not _safe(run, (result, *parts))):
                continue
            records[result] = {
                "version": 1, "id": uuid4().hex, "active": True,
                "owner": "team" if team else "solo", "trigger_seat": buyer,
                "inputs": [{"id": key, "copy": uuid4().hex, "charges": None} for key in parts],
            }
        if records or RECORDS in run:
            run[RECORDS] = records
            if buyer is not None:
                room.shared[RECORDS] = deepcopy(records)
        expose(run)
        return made

    fuse._powered_native_fusion_receipts = True
    relic_fusions.fuse = fuse
    TagCampaign.buy_carts = buy
    TagCampaign.view = view
    mod_hooks.run_started = start
    storage.read = read
