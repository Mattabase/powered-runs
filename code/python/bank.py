"""Carry banked campaign coins into a fresh run once."""

from functools import wraps

import mod_events
import storage
from . import paths

MOD_ID = "powered-runs"
BANK = "powered_coin_bank"
PAYOUT = "powered_bank_payout"
TAG_DEPOSIT = "powered_tag_bank_deposit"
MENU_PREFIX = f"menu:{MOD_ID}:bank:"
ITEM_ID = f"{MOD_ID}:bank"


def _options():
    return mod_events.options().get(MOD_ID, {})


def _cap():
    return {"0": 0, "75": 75, "150": 150, "300": 300}.get(_options().get("bank_cap", "150"), 150)


def _account(profile):
    account = profile.get(BANK) if isinstance(profile, dict) else None
    if not isinstance(account, dict):
        return {"coins": 0, "revision": 0}
    coins, revision = account.get("coins"), account.get("revision")
    if type(coins) is not int or type(revision) is not int:
        return {"coins": 0, "revision": 0}
    return {"coins": min(300, max(0, coins)), "revision": max(0, revision)}


def _put(profile, coins, previous):
    profile[BANK] = {"coins": coins, "revision": previous["revision"] + 1}
    storage.write(storage.ROOT / "profile.json", profile)


def stock(items):
    if not _cap():
        items[:] = [item for item in items if item.get("id") != ITEM_ID]
        return
    balance = _account(storage.profile())["coins"]
    for item in items:
        if item.get("id") == ITEM_ID:
            item["name"] = f"Bank · {balance} coins saved"
            item["text"] = f"{balance} of {_cap()} coins saved for your next run."


def _apply_payout(run):
    if not _cap():
        return
    account = _account(storage.profile())
    if account["coins"]:
        run[PAYOUT] = dict(account)
        run["gold"] += account["coins"]


def install():
    import mod_hooks
    from tag_campaign import TagCampaign

    original_start = mod_hooks.run_started
    if getattr(original_start, "_powered_bank", False):
        return
    original_record = storage.record_run_start
    original_reward = mod_events.reward
    original_merge = storage.merge_room_profile
    original_tag_init = TagCampaign.__init__
    original_leave = TagCampaign.leave_shop

    @wraps(original_start)
    def start(run, rng=None):
        original_start(run, rng)
        _apply_payout(run)

    @wraps(original_record)
    def record(run):
        original_record(run)
        payout = run.get(PAYOUT)
        if payout:
            profile = storage.profile()
            current = _account(profile)
            if current == payout:
                _put(profile, 0, current)

    @wraps(original_reward)
    def reward(run, value, rng=None):
        ref = str((value or {}).get("ref", ""))
        if not ref.startswith(MENU_PREFIX):
            return original_reward(run, value, rng)
        cap = _cap()
        if not cap or not run or run.get("stage") != "shop" or run.get("history_mode") == "tag":
            raise ValueError("The Bank accepts deposits at a solo shop.")
        profile = storage.profile()
        account = _account(profile)
        amount = {"1": 25, "2": 50, "3": 100}.get(ref.removeprefix(MENU_PREFIX))
        if amount is None or int((value or {}).get("action", 0)) != 0:
            raise ValueError("Choose a deposit amount.")
        if account["coins"] + amount > cap:
            raise ValueError(f"The Bank holds {account['coins']} / {cap} coins. Choose a smaller deposit.")
        result = original_reward(run, value, rng)
        interest = min(paths.merchant_interest(run), cap - account["coins"] - amount)
        _put(profile, account["coins"] + amount + interest, account)
        result["banked"] = amount + interest
        return result

    @wraps(original_merge)
    def merge(incoming, current=None):
        current = storage.profile() if current is None else current
        merged = original_merge(incoming, current)
        local, remote = _account(current), _account(incoming)
        if local["revision"] or remote["revision"]:
            # Older room snapshots cannot re-open a consumed balance. If the
            # same version disagrees, retain the lower balance.
            merged[BANK] = max((local, remote), key=lambda row: (row["revision"], -row["coins"]))
        return merged

    @wraps(original_tag_init)
    def tag_init(self, *args, **kwargs):
        original_tag_init(self, *args, **kwargs)
        guest = self.players[1].get(PAYOUT)
        if guest:
            self.shared["gold"] += guest["coins"]
            self.sync()

    @wraps(original_leave)
    def leave(self):
        amount = {"25": 25, "50": 50}.get(_options().get("bank_tag", "off"), 0)
        cap = _cap()
        accounts = [_account(profile) for profile in self.profiles]
        may_deposit = (
            amount and cap and self.shared["gold"] >= 2 * amount
            and not self.shared.get(TAG_DEPOSIT)
            and all(account["coins"] + amount <= cap for account in accounts)
        )
        result = original_leave(self)
        if may_deposit:
            for seat, account in enumerate(accounts):
                with self.scope(seat):
                    interest = min(paths.merchant_interest(self.players[seat]), cap - account["coins"] - amount)
                    _put(storage.profile(), account["coins"] + amount + interest, account)
            self.shared["gold"] -= 2 * amount
            self.shared[TAG_DEPOSIT] = amount
            self.sync()
        return result

    start._powered_bank = True
    mod_hooks.run_started = start
    storage.record_run_start = record
    storage.merge_room_profile = merge
    mod_events.reward = reward
    TagCampaign.__init__ = tag_init
    TagCampaign.leave_shop = leave
