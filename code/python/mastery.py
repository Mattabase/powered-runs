"""Character mastery, saved per player and merged safely across rooms."""

from functools import wraps
import random

MOD_ID = "powered-runs"
PROFILE_KEY = "powered_character_mastery"
RUN_KEY = "powered_mastery"
RECEIPT_LIMIT = 12
PACE = {"generous": (2, 4, 8), "steady": (4, 8, 12)}
ACCOUNT_PACE = {"generous": (1, 3), "steady": (2, 5)}
REGULAR_TITLE = "Choose an extra starting relic"
ITEM_TITLE = "Choose a Millennium Piece"
PENDING_ITEM = "powered_pending_millennium"
QUICK_TITLE = "Choose a mastery opening deck"
QUICK_CHOICES = {
    "powered_quick_standard": "standard",
    "powered_quick_signature": "signature",
    "powered_quick_toolbox": "toolbox",
}
ITEMS = (
    "powered_millennium_puzzle",
    "powered_millennium_rod",
    "powered_millennium_necklace",
    "powered_millennium_ring",
    "powered_millennium_scales",
    "powered_millennium_key",
    "eye",
)


def _key(character):
    import content

    return str(content.CHARACTERS[character].get("mod_key") or character)


def _receipts(raw):
    if not isinstance(raw, dict):
        return {}
    valid = (
        (key, value)
        for key, value in raw.items()
        if isinstance(key, str) and 0 < len(key) <= 128 and type(value) is int and 1 <= value <= 3
    )
    return dict(sorted(valid, key=lambda entry: (-entry[1], entry[0]))[:RECEIPT_LIMIT])


def _ledger(profile):
    if not isinstance(profile, dict) or not isinstance(profile.get(PROFILE_KEY), dict):
        return {}
    return {
        key: receipts for key, entries in profile[PROFILE_KEY].items()
        if isinstance(key, str) and (receipts := _receipts(entries))
    }


def _xp(profile, character):
    return min(RECEIPT_LIMIT, sum(_ledger(profile).get(_key(character), {}).values()))


def _credit(run, result, won, boss):
    import storage

    actions = {"summon", "attack", "activate", "damage"}
    if not won and not any(
        isinstance(event, dict) and (
            event.get("kind") in actions
            or (event.get("kind") == "duel_metrics" and int(event.get("turns", 0) or 0) >= 2)
        )
        for event in result.get("events", ())
    ):
        return
    receipt = result.get("id")
    if not isinstance(receipt, str) or not 0 < len(receipt) <= 128:
        return
    profile = storage.profile()
    ledger = _ledger(profile)
    key = _key(run["character"])
    previous = ledger.get(key, {})
    if receipt not in previous and sum(previous.values()) < RECEIPT_LIMIT:
        ledger[key] = _receipts({**previous, receipt: 1 + int(won) + int(won and boss)})
        profile[PROFILE_KEY] = ledger
        storage.write(storage.ROOT / "profile.json", profile)
        gained = min(RECEIPT_LIMIT, sum(ledger[key].values())) - sum(previous.values())
        record = run.setdefault(RUN_KEY, {})
        record["xp_gained"] = record.get("xp_gained", 0) + gained


def _available(run, choices):
    import content

    return [key for key in choices if key in content.ARTIFACTS and key not in run.get("artifacts", ())]


def _regular_pool(run):
    import choice_relics

    # Keep native shop eligibility and deck weights, including other mods.
    return sorted(set(choice_relics.relic_pool(run)) - set(ITEMS))


def _offer(run, title, choices, width=None, rng=random, keep=()):
    import archetype_relics

    options = _available(run, choices)
    if title == REGULAR_TITLE:
        legal = set(_regular_pool(run))
        options = [key for key in options if key in legal]
        # Keep visible choices when the teammate claims one, then fill gaps
        # using the same seeded native sampler used for normal relic offers.
        shown = [key for key in keep if key in options][:width]
        remaining = [key for key in options if key not in shown]
        count = min(width - len(shown), len(remaining))
        if count > 0:
            shown += archetype_relics.sample(remaining, count, run, rng)
    else:
        shown = options[:width]
    run["relic_offer"] = (
        {
            "title": title,
            "options": shown,
            "rerolls_left": 0,
            "powered_starter": True,
            "powered_pool": options,
            "powered_width": width,
        } if options else None
    )
    return bool(options)


def _millennium_offer(run):
    if _offer(run, ITEM_TITLE, ITEMS):
        run["relic_picks"] = 1


def _opening_role(game, card):
    return (game.BY_ID[card]["data"]["type"] & 7,
            game.normal_starter(card), game.needs_fusion_monster(card))


def _swap_in(game, run, selected, removed, candidate):
    previous = run["selected"]
    trial = selected - {removed} | {candidate}
    run["selected"] = sorted(trial)
    if game.validate(run):
        run["selected"] = previous
        return selected
    return trial


def _signature_deck(game, run):
    """Tune the native starter deck around up to two cards already in the pool."""
    import relic_affinity
    from .deck_fit import _archetypes

    pool = run["pool"]
    signatures = [card for card in run["guaranteed"] if card in game.BY_ID]
    if not signatures:
        return 0
    support = relic_affinity.related_ids(signatures)
    themes = set().union(*(_archetypes(game.BY_ID[card], relic_affinity) for card in signatures))

    def affinity(index):
        card = pool[index]
        named = relic_affinity.canonical_id(card) in support
        themed = bool(themes & _archetypes(game.BY_ID[card], relic_affinity))
        return 2 * named + themed

    selected = set(run["selected"])
    protected = set(signatures)
    candidates = sorted((i for i, card in enumerate(pool)
                         if i not in selected and card in game.BY_ID and not game.is_extra(card)
                         and card not in protected and affinity(i)),
                        key=lambda index: (-affinity(index), -game.auto_score(run, index)))
    changed = 0
    for candidate in candidates:
        eligible = [
            index for index in selected if pool[index] not in protected
            and affinity(index) < affinity(candidate) and _opening_role(game, pool[index]) == _opening_role(game, pool[candidate])
        ]
        if not eligible:
            continue
        removed = min(eligible, key=lambda index: (affinity(index), game.auto_score(run, index), index))
        trial = _swap_in(game, run, selected, removed, candidate)
        if trial == selected:
            continue
        selected = trial
        changed += 1
        if changed == 2:
            break
    return changed


def _toolbox_deck(game, run):
    """Trade a few duplicate names for distinct cards in the same deck role."""
    from collections import Counter

    pool = run["pool"]
    selected = set(run["selected"])
    identities = Counter(game.limit_identity(pool[index]) for index in selected)
    signatures = set(run["guaranteed"])
    candidates = sorted((index for index, card in enumerate(pool)
                         if index not in selected and card in game.BY_ID and not game.is_extra(card)),
                        key=lambda index: (-game.auto_score(run, index), index))
    changes = 0
    for removed in sorted(selected, key=lambda index: (game.auto_score(run, index), index)):
        card = pool[removed]
        identity = game.limit_identity(card)
        if card in signatures or identities[identity] < 2:
            continue
        candidate = next((index for index in candidates if not identities[game.limit_identity(pool[index])]
                          and _opening_role(game, pool[index]) == _opening_role(game, card)), None)
        if candidate is None:
            continue
        trial = _swap_in(game, run, selected, removed, candidate)
        if trial == selected:
            continue
        selected = trial
        identities[identity] -= 1
        identities[game.limit_identity(pool[candidate])] += 1
        changes += 1
        if changes == 2:
            break
    return changes


def _queue_opening_style(run):
    mastery = run.get(RUN_KEY) or {}
    if mastery.get("opening_pending") and not run.get("relic_offer"):
        run["relic_offer"] = {"title": QUICK_TITLE, "options": list(QUICK_CHOICES), "rerolls_left": 0}
        run["relic_picks"] = 1


def _opening_style(game, run, key):
    mastery = run.get(RUN_KEY) or {}
    offer = run.get("relic_offer") or {}
    if not mastery.get("opening_pending") or offer.get("title") != QUICK_TITLE or key not in offer.get("options", ()):
        raise ValueError("That mastery opening choice is no longer available.")
    style = QUICK_CHOICES[key]
    if style == "signature":
        mastery["signature_support"] = _signature_deck(game, run)
    elif style == "toolbox":
        mastery["toolbox_swaps"] = _toolbox_deck(game, run)
    mastery["opening_style"] = style
    mastery.pop("opening_pending")
    run["relic_offer"] = None
    run["relic_picks"] = 0
    return key


def _start(game, run, rng=random):
    import content
    import mod_events
    import storage

    config = mod_events.options().get(MOD_ID, {})
    run["gold"] += {"0": 0, "25": 25, "50": 50, "75": 75, "100": 100, "150": 150, "200": 200, "300": 300}.get(
        config.get("starting_coins"), 50
    )
    pace = config.get("mastery_pace", "generous").split("_paths_", 1)[0]
    thresholds = PACE.get(pace)
    profile = storage.profile()
    xp = _xp(profile, run["character"])
    quick, wide, both = (xp >= mark for mark in thresholds) if thresholds else (False, False, False)
    run[RUN_KEY] = {"xp": xp, "quick": False, "wide": wide, "two_picks": both}
    if run.get("challenge_level", 0) < 0:
        return

    relic_setting = config.get("mastery_relics", "on")
    mastery_relics = not relic_setting.startswith("off")
    clears = profile.get("victories", 0)
    account_wide, account_pick = (
        clears >= threshold for threshold in ACCOUNT_PACE.get(pace, ())
    ) if thresholds and mastery_relics else (False, False)
    starter = config.get("starting_relics", "choose_one")
    offer = run.get("relic_offer") or {}
    from . import millennium_settings
    catalog = millennium_settings.parse(config.get("millennium_starters", "mixed")).starters
    extra_picks = int(both and mastery_relics) + int(account_pick)
    size = relic_setting.removeprefix("off_")
    width = (int(size) if size.isdecimal() else 8) + 4 * (int(wide and mastery_relics) + int(account_wide))
    if starter == "choose_one" and catalog == "items":
        _millennium_offer(run)
    elif starter != "off" and (not offer or offer.get("title") == REGULAR_TITLE):
        if (starter == "choose_one" or extra_picks) and _offer(run, REGULAR_TITLE, _regular_pool(run), width, rng):
            run["relic_picks"] = int(starter == "choose_one") + extra_picks
            if catalog != "off":
                run[PENDING_ITEM] = True
        elif catalog != "off":
            _millennium_offer(run)

    mode = config.get("mastery_quick_start", "fast").removesuffix("_trials")
    if mode == "off" or content.fixed_deck(run):
        return
    if not quick:
        from . import starter
        starter.begin(game, run)
        return
    original_selection = run["selected"][:]
    game.auto_deck(run)
    if game.validate(run):
        run["selected"] = original_selection
        return
    run[RUN_KEY]["quick"] = True
    if mode == "signature":
        run[RUN_KEY]["signature_support"] = _signature_deck(game, run)
    elif mode == "toolbox":
        run[RUN_KEY]["toolbox_swaps"] = _toolbox_deck(game, run)
    elif mode == "choose_style":
        run[RUN_KEY]["opening_pending"] = True
        _queue_opening_style(run)
    if mode == "fast":
        # Packs are already dealt into the pool. This list drives the opening
        # animation, while pack_ids stays available to the reward system.
        run["packs"] = []


def install(game):
    import character_progression
    import choice_relics
    import mod_hooks
    import random_cards
    import storage

    from . import starter

    previous_start = mod_hooks.run_started
    if getattr(previous_start, "_powered_mastery", False):
        return
    previous_duel = character_progression.duel
    previous_merge = storage.merge_room_profile
    previous_choose = choice_relics.choose_relic
    previous_gained = choice_relics.relic_gained
    previous_redraw = choice_relics.redraw_offer
    previous_random = random_cards.relic_allowed

    @wraps(previous_choose)
    def choose(run, key, rng=random):
        if key in QUICK_CHOICES:
            return _opening_style(game, run, key)
        if key in starter.CHOICES:
            return starter.choose(game, run, key)
        offer = run.get("relic_offer") or {}
        result = previous_choose(run, key, rng)
        if offer.get("powered_starter") and offer.get("title") == REGULAR_TITLE:
            if run["relic_picks"] and _offer(run, REGULAR_TITLE, offer["powered_pool"], offer["powered_width"], rng):
                return result
            run["relic_picks"] = 0
            if run.pop(PENDING_ITEM, False):
                _millennium_offer(run)
        _queue_opening_style(run)
        starter.queue(game, run)
        return result

    def refresh(run, rng):
        offer = run.get("relic_offer") or {}
        title = offer.get("title")
        if not offer.get("powered_starter"):
            return False
        pool = _regular_pool(run) if title == REGULAR_TITLE else ITEMS
        if not _offer(run, title, pool, offer["powered_width"], rng, keep=offer["options"]):
            run["relic_picks"] = 0
            if run.pop(PENDING_ITEM, False):
                _millennium_offer(run)
            _queue_opening_style(run)
            starter.queue(game, run)
        return True

    @wraps(previous_gained)
    def gained(run, key, rng=random):
        if key in QUICK_CHOICES or key in starter.CHOICES:
            return
        if not refresh(run, rng):
            return previous_gained(run, key, rng)

    @wraps(previous_redraw)
    def redraw(run, rng=random):
        # After native Tag merges both starting inventories, discard any
        # newly owned or ineligible relics without replacing valid choices.
        if not refresh(run, rng):
            return previous_redraw(run, rng)

    @wraps(previous_start)
    def start(run, rng=None):
        previous_start(run, rng)
        _start(game, run, rng or random)

    @wraps(previous_duel)
    def duel(game, run, result, won, boss):
        previous_duel(game, run, result, won, boss)
        _credit(run, result, won, boss)

    @wraps(previous_merge)
    def merge(incoming, current=None):
        current = storage.profile() if current is None else current
        merged = previous_merge(incoming, current)
        existing = _ledger(current)
        for key, receipts in _ledger(incoming).items():
            before = existing.get(key, {})
            combined = {**before, **{receipt: max(xp, before.get(receipt, 0)) for receipt, xp in receipts.items()}}
            existing[key] = _receipts(combined)
        if existing:
            merged[PROFILE_KEY] = existing
        return merged

    @wraps(previous_random)
    def random_relic(run, key):
        return key not in QUICK_CHOICES and key not in starter.CHOICES and previous_random(run, key)

    start._powered_mastery = True
    mod_hooks.run_started = start
    choice_relics.choose_relic = choose
    choice_relics.relic_gained = gained
    choice_relics.redraw_offer = redraw
    character_progression.duel = duel
    storage.merge_room_profile = merge
    random_cards.relic_allowed = random_relic
