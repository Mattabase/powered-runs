"""Carry banked campaign coins into a fresh run once."""

import json
import sys
from functools import wraps
from pathlib import Path
from uuid import uuid4

import mod_events
import storage
from . import bank_ledger, paths

MOD_ID = "powered-runs"
BANK = "powered_coin_bank"
ACCOUNT_ID = "powered_bank_account_id"
PAYOUT = "powered_bank_payout"
EXTRA_PAYOUT = "powered_bank_extra_payout"
TERMINAL = "powered_bank_terminal"
DEFAULT_MODE = "150_auto50"
TAG_DEPOSIT = "powered_tag_bank_deposit"
TAG_PROPOSAL = "powered_tag_bank_proposal"
TAG_PASS = "powered_tag_bank_passed"
AGREE = "powered_bank_tag_agree"
DECLINE = "powered_bank_tag_decline"
RESPONSES = (AGREE, DECLINE)
MENU_PREFIX = f"menu:{MOD_ID}:bank:"
ITEM_ID = f"{MOD_ID}:bank"
RUN_RECEIPTS = "powered_bank_receipts"
ORIGIN = "powered_bank_run_id"
MANUAL = "powered_bank_manual_claim"
KEEP = "powered_bank_keep"
WITHDRAW = {"powered_bank_withdraw_25": 25, "powered_bank_withdraw_50": 50,
            "powered_bank_withdraw_all": bank_ledger.MAX_BALANCE}
MANUAL_CHOICES = {*WITHDRAW, KEEP}
DEPOSIT_CHOICES = {"powered_bank_tag_25": 25, "powered_bank_tag_50": 50}
PICK_DEPOSIT = "powered_bank_pick_deposit"
OPEN = "powered_bank_shop_open"



def _options():
    return mod_events.options().get(MOD_ID, {})


def _cap():
    value = _options().get("bank_cap", DEFAULT_MODE).split("_", 1)[0]
    return {"0": 0, "75": 75, "150": 150, "300": 300}.get(value, 150)


def _automatic_limit():
    mode = _options().get("bank_cap", DEFAULT_MODE)
    if mode.endswith("_manual"):
        return 0
    return {"auto0": 0, "auto25": 25, "auto50": 50, "autoall": bank_ledger.MAX_BALANCE}.get(
        mode.partition("_")[2], _cap()
    )


def _auto_save():
    return "_auto" in _options().get("bank_cap", DEFAULT_MODE)


def _ledger(profile):
    return bank_ledger.account(profile.get(BANK) if isinstance(profile, dict) else None)


def _account(profile):
    return bank_ledger.summary(_ledger(profile))


def _resume_profile(current, saved, seat):
    if not saved.get(BANK):
        return current
    owner = saved.get(ACCOUNT_ID)
    same_owner = bool(owner and owner == current.get(ACCOUNT_ID))
    # Only the host owns this local save. Never infer the identity of a legacy guest.
    legacy_host = (seat == 0 and not owner and current.get(BANK)
                   and _ledger(saved)["legacy"] == _ledger(current)["legacy"])
    if not (same_owner or legacy_host):
        return current
    return {**current, BANK: bank_ledger.merge(current.get(BANK), saved[BANK])}


def _install_tag_transport(backend):
    original_dispatch = getattr(backend, "dispatch", None)
    if original_dispatch is None or getattr(original_dispatch, "_powered_bank", False):
        return

    @wraps(original_dispatch)
    def dispatch(raw):
        request = json.loads(raw)
        action = request.get("action")
        if action == "mod:powered-runs:bank-sync":
            value = request.get("value") or {}
            profile = storage.profile()
            ledger = value.get(BANK)
            if (not isinstance(ledger, dict) or ledger.get("format") != 2
                    or not profile.get(ACCOUNT_ID) or value.get(ACCOUNT_ID) != profile[ACCOUNT_ID]):
                return backend.partial({"saved": False})
            updated = _resume_profile(profile, value, 1)
            if updated != profile:
                storage.write(storage.ROOT / "profile.json", updated)
            return backend.partial({"saved": True}, persist=updated != profile)
        if action == "tag-resume":
            value = request.get("value") or {}
            profiles = value.get("profiles")
            slot = value.get("slot")
            if slot is not None and isinstance(profiles, list) and len(profiles) == 2 and all(
                isinstance(entry, dict) for entry in profiles
            ):
                saved = storage.tag_slot_data(int(slot))
                previous = (saved or {}).get("profiles") or ()
                if len(previous) == 2:
                    value["profiles"] = [_resume_profile(current, prior, seat) for seat, (current, prior)
                                         in enumerate(zip(profiles, previous))]
                    raw = json.dumps(request)
        result = original_dispatch(raw)
        room = backend.tag_session
        if room and action in ("tag-command", "tag-resume", "tag-restore", "tag-finish"):
            current = storage.profile()
            updated = _resume_profile(current, room.profiles[0], 0)
            if updated != current:
                storage.write(storage.ROOT / "profile.json", updated)
        return result

    dispatch._powered_bank = True
    backend.dispatch = dispatch


def _put(profile, value):
    profile[BANK] = value
    storage.write(storage.ROOT / "profile.json", profile)


def stock(items, run=None):
    account = _account(storage.profile())
    balance = account["coins"]
    interest = paths.merchant_interest(run or {}) if not (run or {}).get(RUN_RECEIPTS) else 0
    reason = ("Enable Bank capacity and opening payout in Powered Runs settings." if not _cap()
              else "Bank paused because saved receipts disagree." if account["blocked"]
              else "You need at least 25 coins for a shop deposit." if (run or {}).get("gold", 0) < 25
              else "Your Bank has less than 25 coins of free space." if _cap() - balance < 25
              else "Choose a shop deposit to save coins for the next run.")
    if run is not None and run.get("history_mode") != "tag":
        run["powered_bank_overview"] = account
        run["powered_bank_shop"] = _shop_details(account, interest, reason)
    for item in items:
        if item.get("id") == ITEM_ID:
            item["name"] = f"Bank · {balance} coins saved"
            item["text"] = reason


def _apply_payout(run):
    if not _cap():
        return
    ledger = _ledger(storage.profile())
    credits = bank_ledger.plan_claim(ledger, _automatic_limit())
    if credits:
        coins = sum(credits.values())
        identity = "opening:" + run[ORIGIN]
        run[PAYOUT] = {"id": identity, "coins": coins, "credits": credits, "automatic": True}
        run["gold"] += coins
        ledger = bank_ledger.claim(ledger, identity, credits)
    limit = bank_ledger.MAX_BALANCE if _auto_save() else _cap()
    if _offers_withdrawal() and (remaining := bank_ledger.plan_claim(ledger, limit)):
        run[MANUAL] = {"pending": True, "credits": remaining}
        _queue_manual(run)


def _manual():
    return _options().get("bank_cap", DEFAULT_MODE).endswith("_manual")


def _offers_withdrawal():
    return _manual() or _auto_save()


def _queue_manual(run):
    plan = run.get(MANUAL) or {}
    if (not plan.get("pending") or run.get("relic_offer") or run.get("round") != 0
            or run.get("history") or run.get("challenge_level", 0) < 0):
        return
    total = sum(plan["credits"].values())
    options = [key for key, limit in WITHDRAW.items()
               if limit in (25, 50) and limit < total]
    automatic = (run.get(PAYOUT) or {})
    paid = automatic.get("coins", 0) if automatic.get("automatic") and not automatic.get("rejected") else 0
    title = f"Bank withdrawal · {total} coins available this run"
    if paid:
        title += f" · {paid} coins already paid automatically"
    run["relic_offer"] = {"title": title,
                          "options": [*options, "powered_bank_withdraw_all", KEEP], "rerolls_left": 0}
    run["relic_picks"] = 1


def _tag_manual(room):
    if not _offers_withdrawal() or room.phase != "draft":
        return
    for player, profile in zip(room.players, room.profiles):
        if player.get("round") != 0 or player.get("history") or player.get("challenge_level", 0) < 0:
            continue
        prepared = player.get(MANUAL)
        if prepared and not prepared.get("pending"):
            continue
        if ((player.get("relic_offer") or {}).get("title") or "").startswith("Bank withdrawal"):
            _clear_tag_offer(player)
        limit = bank_ledger.MAX_BALANCE if _auto_save() else _cap()
        credits = bank_ledger.plan_claim(_ledger(profile), limit)
        if credits:
            if not player.get(ORIGIN):
                player[ORIGIN] = uuid4().hex
            player[MANUAL] = {"pending": True, "credits": credits}
            _queue_manual(player)
        else:
            player.pop(MANUAL, None)


def _claim_manual(run, key, profile, wallet):
    import content

    plan = run.get(MANUAL) or {}
    if (not plan.get("pending") or run.get("round") != 0 or run.get("history")
            or key not in (run.get("relic_offer") or {}).get("options", ())):
        raise ValueError("The opening Bank choice has closed.")
    if key == KEEP:
        run[MANUAL] = {"kept": True, "coins": 0}
        _clear_tag_offer(run)
        return profile, 0
    pending = plan["credits"]
    frozen = bank_ledger.account()
    frozen["deposits"] = {credit: amount for credit, amount in pending.items()
                          if credit != bank_ledger.LEGACY}
    frozen["legacy"] = [0, pending.get(bank_ledger.LEGACY, 0)]
    amounts = bank_ledger.plan_claim(frozen, min(WITHDRAW[key], content.MAX_COINS - wallet))
    paid = sum(amounts.values())
    identity = "manual:" + run[ORIGIN]
    ledger = _ledger(profile)
    if identity in ledger["claims"]:
        raise ValueError("This Bank withdrawal was already paid. Keep the remaining coins to continue.")
    applied = bank_ledger.claim(ledger, identity, amounts)
    if applied is None:
        raise ValueError("Those savings are no longer available. Keep the remaining coins to continue.")
    run[MANUAL] = {"id": identity, "coins": paid}
    payout_key = EXTRA_PAYOUT if (run.get(PAYOUT) or {}).get("automatic") else PAYOUT
    run[payout_key] = {"id": identity, "coins": paid, "credits": amounts}
    _clear_tag_offer(run)
    return {**profile, BANK: applied}, paid


def _reconcile_payout(run):
    for key in (PAYOUT, EXTRA_PAYOUT):
        payout = run.get(key) or {}
        if "credits" not in payout or payout.get("rejected"):
            continue
        profile = storage.profile()
        current = _ledger(profile)
        applied = bank_ledger.claim(current, payout["id"], payout["credits"])
        if applied is None:
            run["gold"] -= payout["coins"]
            payout["rejected"] = True
        elif applied != current:
            _put(profile, applied)


def _tag_amount():
    return {"25": 25, "50": 50}.get(_options().get("bank_tag", "off"), 0)


def _tag_terms(room, selected=None):
    amount, cap = (selected if selected is not None else _tag_amount()), _cap()
    if not amount or not cap or room.shared["gold"] < 2 * amount:
        return None
    accounts = [_account(profile) for profile in room.profiles]
    if any(account["blocked"] or account["coins"] + amount > cap for account in accounts):
        return None
    credits = [
        amount + min(paths.merchant_interest(run), cap - account["coins"] - amount)
        for run, account in zip(room.players, accounts)
    ]
    return {"amount": amount, "credits": credits}


def _offer_tag(room, terms, in_shop=False):
    room.players[0][TAG_PROPOSAL] = {**terms, "ready": [False, False], "in_shop": in_shop}
    for seat, player in enumerate(room.players):
        title = (f"Tag Bank · Spend {2 * terms['amount']} team coins · "
                 f"Save {terms['credits'][seat]} in your Bank · Interest +{terms['credits'][seat] - terms['amount']}")
        player["relic_offer"] = {"title": title, "options": list(RESPONSES), "rerolls_left": 0}
        player["relic_picks"] = 1


def _deposit_options(room):
    setting = _options().get("bank_tag", "off")
    return [key for key, amount in DEPOSIT_CHOICES.items()
            if setting in ("choose", str(amount)) and _tag_terms(room, amount)]


def _shop_status(room, seat):
    account = _account(room.profiles[seat])
    status = _shop_details(account, paths.merchant_interest(room.players[seat]))
    if not _cap():
        reason = "Bank capacity is disabled in Powered Runs settings."
    elif _options().get("bank_tag", "off") == "off":
        reason = "Enable Tag Bank deposit per player in Powered Runs settings."
    elif room.shared.get(TAG_DEPOSIT):
        reason = "Your team already deposited this run."
    elif room.shared.get(TAG_PASS):
        reason = "Your team skipped banking this run."
    elif account["blocked"]:
        reason = "Your Bank is paused because saved receipts disagree."
    elif room.trade["status"] != "idle" or any(room.choice_waiting(i) or room.reward_waiting(i) for i in (0, 1)):
        reason = "Finish the pending shop choices or trade first."
    elif options := _deposit_options(room):
        costs = " or ".join(str(2 * DEPOSIT_CHOICES[key]) for key in options)
        reason = f"Costs {costs} team coins. Both players approve."
        if seat == 1:
            reason += " The host opens the deposit."
        status["canOpen"] = seat == 0
    else:
        minimum = 50 if _options().get("bank_tag") == "50" else 25
        if room.shared["gold"] < 2 * minimum:
            reason = f"The team needs at least {2 * minimum} coins."
        elif account["coins"] + minimum > _cap():
            reason = "Your Bank does not have room for the deposit."
        else:
            reason = "The deposit does not fit both Banks."
    status["reason"] = reason
    return status


def _shop_details(account, interest, reason=""):
    return {**account, "capacity": _cap(), "manual": _offers_withdrawal(), "autoSave": _auto_save(),
            "autoLimit": _automatic_limit(), "interest": interest, "reason": reason, "canOpen": False}


def _settle_tag_deposit(room, proposal):
    lead = room.players[0]
    origin = lead.get(ORIGIN) or lead.get("started_at")
    profiles = []
    for seat, (profile, credits) in enumerate(zip(room.profiles, proposal["credits"])):
        ledger = bank_ledger.deposit(_ledger(profile), f"tag:{origin}:{seat}", credits, _cap())
        profiles.append({**profile, BANK: ledger})
    room.profiles[:] = profiles
    room.shared["gold"] -= 2 * proposal["amount"]
    room.shared[TAG_DEPOSIT] = proposal["amount"]
    lead.pop(TAG_PROPOSAL)
    for player in room.players:
        player["gold_leaving_shop"] = room.shared["gold"]
    room.sync()


def _terminal_credit(run, profile, share, seat):
    loop = run.get("loop", 0)
    if (run.get(TERMINAL) or {}).get("loop") == loop:
        return profile, 0
    origin = run.get(ORIGIN) or run.get("history_id")
    if not origin:
        return profile, 0
    ledger = _ledger(profile)
    key = f"terminal:{origin}:{loop}:{seat}"
    status = bank_ledger.summary(ledger)
    saved = ledger["deposits"].get(key)
    if saved is None:
        saved = 0 if status["blocked"] else min(share, max(0, _cap() - status["coins"]))
        if saved:
            ledger = bank_ledger.deposit(ledger, key, saved, _cap())
    saved = min(share, saved)
    run["powered_bank_overview"] = bank_ledger.summary(ledger)
    run[TERMINAL] = {"loop": loop, "share": share, "saved": saved, "overflow": share - saved,
                     "next": min(_automatic_limit(), run["powered_bank_overview"]["coins"])}
    return ({**profile, BANK: ledger} if saved else profile), saved


def _eligible_terminal(run):
    import mod_modes

    return (_auto_save() and run.get("stage") in ("complete", "gameover")
            and run.get("challenge_level", 0) >= 0 and not run.get("secret_challenge")
            and (run.get("easy") or not mod_modes.no_progress(run)))


def finish_tag(room):
    if not all(_eligible_terminal(run) for run in room.players):
        return
    half, odd = divmod(room.shared["gold"], 2)
    for seat, (run, profile) in enumerate(zip(room.players, room.profiles)):
        room.profiles[seat], saved = _terminal_credit(run, profile, half + (odd if seat == 0 else 0), seat)
        room.shared["gold"] -= saved
    room.sync()


def install_terminal(game):
    original = getattr(game, "finish_duel", None)
    if original is None or getattr(original, "_powered_bank_terminal", False):
        return

    @wraps(original)
    def finish(run, *args, **kwargs):
        before = len(run.get("timeline", ()))
        result = original(run, *args, **kwargs)
        if (len(run.get("timeline", ())) > before and run.get("history_mode") != "tag"
                and _eligible_terminal(run)):
            profile = storage.profile()
            updated, saved = _terminal_credit(run, profile, run["gold"], 0)
            if updated != profile:
                storage.write(storage.ROOT / "profile.json", updated)
            run["gold"] -= saved
            game.save(run)
        return result

    finish._powered_bank_terminal = True
    game.finish_duel = finish


def _clear_tag_offer(player):
    player["relic_offer"] = None
    player["relic_picks"] = 0


def install():
    import choice_relics
    import mod_hooks
    import random_cards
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
    original_random = random_cards.relic_allowed
    original_choose = choice_relics.choose_relic
    original_view = TagCampaign.view
    original_profile = storage.profile

    @wraps(original_profile)
    def profile():
        # The browser imports the campaign from inside mobile_backend. Its
        # transport is ready by the first profile read after that import.
        _install_tag_transport(sys.modules.get("mobile_backend"))
        value = original_profile()
        if not value.get(ACCOUNT_ID):
            value[ACCOUNT_ID] = uuid4().hex
            storage.write(storage.ROOT / "profile.json", value)
        return value

    @wraps(original_start)
    def start(run, rng=None):
        import campaign

        install_terminal(campaign)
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
        interest = min(paths.merchant_interest(run), cap - account["coins"] - amount) if sequence == 0 else 0
        if existing is not None and not amount <= existing <= amount + paths.merchant_interest(run):
            raise ValueError("Retry the original Bank deposit amount.")
        banked = existing if existing is not None else amount + interest
        applied = bank_ledger.deposit(current, key, banked, cap)
        result = original_reward(run, value, rng)
        if applied != current:
            _put(profile, applied)
        run[RUN_RECEIPTS] = sequence + 1
        stock((), run)
        result["banked"] = banked
        return result

    @wraps(original_merge)
    def merge(incoming, current=None):
        current = storage.profile() if current is None else current
        merged = original_merge(incoming, current)
        local = current.get(BANK) if isinstance(current, dict) else None
        remote = incoming.get(BANK) if isinstance(incoming, dict) else None
        current_id = current.get(ACCOUNT_ID) if isinstance(current, dict) else None
        remote_id = incoming.get(ACCOUNT_ID) if isinstance(incoming, dict) else None
        if current_id:
            merged[ACCOUNT_ID] = current_id
        if current_id and remote_id and current_id != remote_id:
            if local is None:
                merged.pop(BANK, None)
            else:
                merged[BANK] = local
        elif local or remote:
            merged[BANK] = bank_ledger.merge(local, remote)
        return merged

    @wraps(original_tag_init)
    def tag_init(self, *args, **kwargs):
        original_tag_init(self, *args, **kwargs)
        host, guest = (player.get(PAYOUT) or {} for player in self.players)
        self.shared["gold"] += (guest.get("coins", 0) if not guest.get("rejected") else 0)
        self.shared["gold"] -= (host.get("coins", 0) if host.get("rejected") else 0)
        _tag_manual(self)
        self.sync()

    @wraps(original_choose)
    def choose(run, key, *args, **kwargs):
        if key in MANUAL_CHOICES and run.get("history_mode") != "tag":
            current = storage.profile()
            profile, amount = _claim_manual(run, key, current, run["gold"])
            if profile != current:
                storage.write(storage.ROOT / "profile.json", profile)
            run["gold"] += amount
            return key
        result = original_choose(run, key, *args, **kwargs)
        _queue_manual(run)
        return result

    @wraps(original_apply)
    def apply(self, seat, action, value):
        if action == "relic-pick" and value == OPEN:
            if self.phase != "shop" or not _shop_status(self, seat)["canOpen"]:
                raise ValueError("The team Bank is not available now.")
            choices = _deposit_options(self)
            lead = self.players[0]
            if len(choices) == 1:
                _offer_tag(self, _tag_terms(self, DEPOSIT_CHOICES[choices[0]]), in_shop=True)
            else:
                lead[PICK_DEPOSIT] = "shop"
                lead["relic_offer"] = {"title": "Tag Bank · Choose a team deposit",
                                       "options": [*choices, DECLINE], "rerolls_left": 0}
                lead["relic_picks"] = 1
            return
        if action == "relic-pick" and isinstance(value, str) and value in MANUAL_CHOICES:
            with self.scope(seat):
                profile, amount = _claim_manual(self.players[seat], value, self.profiles[seat], self.shared["gold"])
            self.profiles[seat] = profile
            self.shared["gold"] += amount
            self.sync()
            return
        if action == "relic-pick" and isinstance(value, str) and value in DEPOSIT_CHOICES:
            lead = self.players[0]
            if (seat != 0 or self.phase != "shop" or not lead.get(PICK_DEPOSIT)
                    or value not in (lead.get("relic_offer") or {}).get("options", ())):
                raise ValueError("This Tag deposit amount choice has closed.")
            paths.require_idle_trade(self)
            terms = _tag_terms(self, DEPOSIT_CHOICES[value])
            if not terms:
                raise ValueError("That deposit no longer fits both accounts.")
            in_shop = lead.pop(PICK_DEPOSIT) == "shop"
            _offer_tag(self, terms, in_shop)
            return
        if action == "relic-pick" and isinstance(value, str) and value in RESPONSES:
            lead = self.players[0]
            proposal = lead.get(TAG_PROPOSAL)
            offer = self.players[seat].get("relic_offer") or {}
            if seat == 0 and lead.get(PICK_DEPOSIT) and value == DECLINE and value in offer.get("options", ()):
                lead.pop(PICK_DEPOSIT)
                _clear_tag_offer(lead)
                self.shared[TAG_PASS] = True
                self.try_leave()
                return
            if self.phase != "shop" or not proposal or value not in offer.get("options", ()):
                raise ValueError("This Tag Bank choice has already closed.")
            paths.require_idle_trade(self)
            if value == DECLINE:
                lead.pop(TAG_PROPOSAL)
                self.shared[TAG_PASS] = True
                for index, player in enumerate(self.players):
                    if not proposal["ready"][index]:
                        _clear_tag_offer(player)
            else:
                terms = _tag_terms(self, proposal["amount"])
                if any((terms or {}).get(key) != proposal[key] for key in ("amount", "credits")):
                    raise ValueError("The Bank terms changed. Decline the deposit to continue.")
                proposal["ready"][seat] = True
                _clear_tag_offer(self.players[seat])
                if proposal.get("in_shop") and all(proposal["ready"]):
                    _settle_tag_deposit(self, proposal)
            self.try_leave()
            return
        if self.players and any(self.players[0].get(key) for key in (TAG_PROPOSAL, PICK_DEPOSIT)) and action in ("shop-lock", "shop-cart"):
            raise ValueError("Approve or decline the Tag Bank deposit before changing the shop choice.")
        starting = self.phase == "lobby" and action == "start"
        result = original_apply(self, seat, action, value)
        if starting:
            _tag_manual(self)
            for player in self.players:
                payout = player.get(PAYOUT) or {}
                if payout.get("rejected"):
                    self.shared["gold"] -= payout["coins"]
            self.sync()
        return result

    @wraps(original_leave)
    def leave(self):
        lead = self.players[0]
        if self.shared.get(TAG_DEPOSIT) or self.shared.get(TAG_PASS):
            return original_leave(self)
        proposal = lead.get(TAG_PROPOSAL)
        if proposal is None:
            if lead.get(PICK_DEPOSIT):
                return
            if _options().get("bank_tag") == "choose":
                choices = [key for key, amount in DEPOSIT_CHOICES.items() if _tag_terms(self, amount)]
                if choices:
                    lead[PICK_DEPOSIT] = True
                    lead["relic_offer"] = {"title": "Tag Bank · Choose a team deposit",
                                           "options": [*choices, DECLINE], "rerolls_left": 0}
                    lead["relic_picks"] = 1
                    return
            terms = _tag_terms(self)
            if terms:
                _offer_tag(self, terms)
                return
            return original_leave(self)
        if not all(proposal["ready"]):
            return

        result = original_leave(self)
        _settle_tag_deposit(self, proposal)
        return result

    @wraps(original_random)
    def random_relic(run, key):
        return key not in RESPONSES and key not in MANUAL_CHOICES and key not in DEPOSIT_CHOICES and original_random(run, key)

    @wraps(original_view)
    def view(room, seat):
        result = original_view(room, seat)
        result["run"]["powered_bank_overview"] = _account(room.profiles[seat])
        if room.phase == "shop":
            result["run"]["powered_bank_shop"] = _shop_status(room, seat)
        return result

    start._powered_bank = True
    mod_hooks.run_started = start
    storage.record_run_start = record
    storage.profile = profile
    storage.merge_room_profile = merge
    storage.read = read
    mod_events.reward = reward
    TagCampaign.view = view
    choice_relics.choose_relic = choose
    TagCampaign.__init__ = tag_init
    TagCampaign.apply = apply
    TagCampaign.leave_shop = leave
    random_cards.relic_allowed = random_relic
