"""Carry banked campaign coins into a fresh run once."""

from functools import wraps
from pathlib import Path
from uuid import uuid4

import mod_events
import storage
from . import bank_ledger, paths

MOD_ID = "powered-runs"
BANK = "powered_coin_bank"
PAYOUT = "powered_bank_payout"
TAG_DEPOSIT = "powered_tag_bank_deposit"
MENU_PREFIX = f"menu:{MOD_ID}:bank:"
ITEM_ID = f"{MOD_ID}:bank"
RUN_RECEIPTS = "powered_bank_receipts"
ORIGIN = "powered_bank_run_id"


def _options():
    return mod_events.options().get(MOD_ID, {})


def _cap():
    return {"0": 0, "75": 75, "150": 150, "300": 300}.get(_options().get("bank_cap", "150"), 150)


def _ledger(profile):
    return bank_ledger.account(profile.get(BANK) if isinstance(profile, dict) else None)


def _account(profile):
    return bank_ledger.summary(_ledger(profile))


def _put(profile, value):
    profile[BANK] = value
    storage.write(storage.ROOT / "profile.json", profile)


def stock(items):
    if not _cap():
        items[:] = [item for item in items if item.get("id") != ITEM_ID]
        return
    account = _account(storage.profile())
    balance = account["coins"]
    for item in items:
        if item.get("id") == ITEM_ID:
            item["name"] = f"Bank · {balance} coins saved"
            item["text"] = ("Bank paused because saved receipts disagree." if account["blocked"]
                            else f"{balance} of {_cap()} coins saved for your next run.")


def _apply_payout(run):
    if not _cap():
        return
    credits = bank_ledger.plan_claim(_ledger(storage.profile()), _cap())
    if credits:
        coins = sum(credits.values())
        run[PAYOUT] = {"id": uuid4().hex, "coins": coins, "credits": credits}
        run["gold"] += coins


def _reconcile_payout(run):
    payout = run.get(PAYOUT) or {}
    if "credits" not in payout or payout.get("rejected"):
        return
    profile = storage.profile()
    current = _ledger(profile)
    applied = bank_ledger.claim(current, payout["id"], payout["credits"])
    if applied is None:
        run["gold"] -= payout["coins"]
        payout["rejected"] = True
    elif applied != current:
        _put(profile, applied)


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
    original_apply = TagCampaign.apply
    original_read = storage.read

    @wraps(original_start)
    def start(run, rng=None):
        original_start(run, rng)
        if ORIGIN not in run:
            run[ORIGIN] = uuid4().hex
        _apply_payout(run)

    @wraps(original_record)
    def record(run):
        _reconcile_payout(run)
        original_record(run)

    @wraps(original_read)
    def read(path, *args, **kwargs):
        value = original_read(path, *args, **kwargs)
        file = Path(path)
        if (file.parent == storage.ROOT and file.suffix == ".json"
                and (file.stem == "run" or file.stem.removeprefix("run-").isdigit())
                and isinstance(value, dict) and value.get("history_mode") != "tag"):
            _reconcile_payout(value)
        return value

    @wraps(original_reward)
    def reward(run, value, rng=None):
        ref = str((value or {}).get("ref", ""))
        if not ref.startswith(MENU_PREFIX):
            return original_reward(run, value, rng)
        cap = _cap()
        if not cap or not run or run.get("stage") != "shop" or run.get("history_mode") == "tag":
            raise ValueError("The Bank accepts deposits at a solo shop.")
        profile = storage.profile()
        current = _ledger(profile)
        account = bank_ledger.summary(current)
        amount = {"1": 25, "2": 50, "3": 100}.get(ref.removeprefix(MENU_PREFIX))
        if amount is None or int((value or {}).get("action", 0)) != 0:
            raise ValueError("Choose a deposit amount.")
        if account["blocked"]:
            raise ValueError("Bank paused because saved receipts disagree.")
        sequence = run.get(RUN_RECEIPTS, 0)
        run_ref = (run.get("started_at"), run.get("character"), run.get("_save_slot"))
        origin = run.get(ORIGIN) or (repr(run_ref) if run_ref[0] else uuid4().hex)
        key = f"solo:{origin}:{sequence}"
        existing = current["deposits"].get(key)
        if existing is None and account["coins"] + amount > cap:
            raise ValueError(f"The Bank holds {account['coins']} / {cap} coins. Choose a smaller deposit.")
        interest = min(paths.merchant_interest(run), cap - account["coins"] - amount)
        if existing is not None and not amount <= existing <= amount + paths.merchant_interest(run):
            raise ValueError("Retry the original Bank deposit amount.")
        banked = existing if existing is not None else amount + interest
        applied = bank_ledger.deposit(current, key, banked, cap)
        result = original_reward(run, value, rng)
        if applied != current:
            _put(profile, applied)
        run[RUN_RECEIPTS] = sequence + 1
        result["banked"] = banked
        return result

    @wraps(original_merge)
    def merge(incoming, current=None):
        current = storage.profile() if current is None else current
        merged = original_merge(incoming, current)
        local = current.get(BANK) if isinstance(current, dict) else None
        remote = incoming.get(BANK) if isinstance(incoming, dict) else None
        if local or remote:
            merged[BANK] = bank_ledger.merge(local, remote)
        return merged

    @wraps(original_tag_init)
    def tag_init(self, *args, **kwargs):
        original_tag_init(self, *args, **kwargs)
        host, guest = (player.get(PAYOUT) or {} for player in self.players)
        self.shared["gold"] += (guest.get("coins", 0) if not guest.get("rejected") else 0)
        self.shared["gold"] -= (host.get("coins", 0) if host.get("rejected") else 0)
        self.sync()

    @wraps(original_apply)
    def apply(self, seat, action, value):
        starting = self.phase == "lobby" and action == "start"
        result = original_apply(self, seat, action, value)
        if starting:
            for player in self.players:
                payout = player.get(PAYOUT) or {}
                if payout.get("rejected"):
                    self.shared["gold"] -= payout["coins"]
            self.sync()
        return result

    @wraps(original_leave)
    def leave(self):
        amount = {"25": 25, "50": 50}.get(_options().get("bank_tag", "off"), 0)
        cap = _cap()
        accounts = [_account(profile) for profile in self.profiles]
        may_deposit = (
            amount and cap and self.shared["gold"] >= 2 * amount
            and not self.shared.get(TAG_DEPOSIT)
            and all(not account["blocked"] and account["coins"] + amount <= cap for account in accounts)
        )
        result = original_leave(self)
        if may_deposit:
            for seat, account in enumerate(accounts):
                with self.scope(seat):
                    interest = min(paths.merchant_interest(self.players[seat]), cap - account["coins"] - amount)
                    profile = storage.profile()
                    lead = self.players[0]
                    key = f"tag:{lead.get(ORIGIN) or lead.get('started_at')}:{seat}"
                    _put(profile, bank_ledger.deposit(_ledger(profile), key, amount + interest, cap))
            self.shared["gold"] -= 2 * amount
            self.shared[TAG_DEPOSIT] = amount
            self.sync()
        return result

    start._powered_bank = True
    mod_hooks.run_started = start
    storage.record_run_start = record
    storage.merge_room_profile = merge
    storage.read = read
    mod_events.reward = reward
    TagCampaign.__init__ = tag_init
    TagCampaign.apply = apply
    TagCampaign.leave_shop = leave
