"""Carry end-of-duel rule payouts into the native result breakdown."""

from functools import wraps

PENDING = "powered_pending_coin_breakdown"
LABEL = "Campaign rule bonuses"


def _credit(run):
    amount = run.pop(PENDING, 0)
    if amount:
        run["last_gold"] += amount
        run["last_rewards"][LABEL] = amount


def install():
    import mod_hooks
    import reward_slots

    original_ended = mod_hooks.duel_ended
    if getattr(original_ended, "_powered_coin_breakdown", False):
        return

    @wraps(original_ended)
    def ended(run, won, *args, **kwargs):
        before = run.get("gold", 0)
        result = original_ended(run, won, *args, **kwargs)
        run.pop(PENDING, None)
        if won and run.get("duel"):
            amount = run.get("gold", 0) - before
            if amount > 0:
                run[PENDING] = amount
        return result

    def settle(original):
        @wraps(original)
        def prepare(run, *args, **kwargs):
            _credit(run)
            return original(run, *args, **kwargs)
        return prepare

    ended._powered_coin_breakdown = True
    mod_hooks.duel_ended = ended
    reward_slots.prepare = settle(reward_slots.prepare)
    reward_slots.prepare_decks = settle(reward_slots.prepare_decks)

