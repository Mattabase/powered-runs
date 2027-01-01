"""Make existing victory card rewards useful to the current deck."""

from collections import Counter
from functools import wraps
import random
from . import millennium_combos, paths

MOD_ID = "powered-runs"
OPTION_ID = "deck_fit_slots"
DEFAULT_SLOTS = "2"
MAX_SLOTS = 3


def configured_slots():
    import mod_events

    value = mod_events.options().get(MOD_ID, {}).get(OPTION_ID, DEFAULT_SLOTS).split("_work_", 1)[0]
    try:
        return max(0, min(MAX_SLOTS, int(value)))
    except (TypeError, ValueError):
        return int(DEFAULT_SLOTS)


def _starter_cards(run):
    import content

    # Only packs that were actually eligible for this run, including modded eras.
    for pack_id in run.get("pack_ids", ()):
        pack = content.PACK_BY_ID.get(pack_id, {})
        yield from pack.get("common", ())
        yield from pack.get("rare", ())


def reward_source_cards(source):
    """Yield card IDs from ordinary rewards or deck/rival-choice records."""
    for entry in source or ():
        if type(entry) is int:
            yield entry
        elif isinstance(entry, dict):
            for zone in ("main", "extra"):
                yield from (card for card in (entry.get(zone) or ()) if type(card) is int)


def _selected_cards(run, end, game):
    pool = run["pool"]
    return [
        pool[index] for index in run.get("selected", ())
        if 0 <= index < end and pool[index] in game.BY_ID
    ]


def _archetypes(card, affinity):
    return {tag for tag in affinity.card_weight_tags(card, raw=True) if tag.startswith("set:")}


def fit_reason(run, card_id, game):
    import relic_affinity

    selected = _selected_cards(run, len(run["pool"]), game)
    if relic_affinity.canonical_id(card_id) in relic_affinity.related_ids(selected):
        return "Named support"
    themes = _archetypes(game.BY_ID[card_id], relic_affinity)
    if themes and any(themes & _archetypes(game.BY_ID[card], relic_affinity) for card in selected):
        return "Shared archetype"
    return "Deck match"


def _ranked_cards(run, source, start, game):
    import approved_relics
    import relic_affinity

    pool = run["pool"]
    deck = Counter(_selected_cards(run, start, game))
    nearby = relic_affinity.related_ids(deck)

    def archetypes(card_id):
        return _archetypes(game.BY_ID[card_id], relic_affinity)

    themes = Counter()
    for card_id, copies in deck.items():
        for archetype in archetypes(card_id):
            themes[archetype] += copies

    def fit(card_id):
        if card_id not in game.BY_ID:
            return 0
        named_support = relic_affinity.canonical_id(card_id) in nearby
        theme_members = max((themes[tag] for tag in archetypes(card_id)), default=0)
        return 2 * int(named_support) + theme_members

    owned = Counter(game.limit_identity(card) for card in pool if card in game.BY_ID)
    candidates = []
    for card_id in dict.fromkeys([*reward_source_cards(source), *_starter_cards(run)]):
        rating = fit(card_id)
        if not rating or game.BY_ID[card_id].get("data", {}).get("type", 0) & 0x4000:
            continue
        limit = approved_relics.card_limit(run, card_id)
        identity = game.limit_identity(card_id)
        if limit is None or owned[identity] < limit:
            candidates.append((rating, card_id, identity, limit))
    return fit, owned, candidates


def refit_card(run, game):
    import random_cards

    if random_cards.has_pool(run):
        return None
    offer = run.get("reward_slots") or {}
    source = offer.get("source") or run.get("last_reward_cards", ())
    _, owned, candidates = _ranked_cards(run, source, len(run["pool"]), game)
    if candidates:
        return max(candidates, key=lambda item: (item[0], -owned[item[2]]))[1]


def _target_cards(run, source, start, slots, game):
    import random_cards

    if not slots or not source or random_cards.has_pool(run):
        return
    pool = run["pool"]
    rewards = run.get("last_reward_cards", [])
    if not rewards or pool[start:] != rewards or not run.get("selected"):
        return
    selected = run["selected"]
    fit, owned, candidates = _ranked_cards(run, source, start, game)

    remaining = slots - sum(fit(card) > 0 for card in rewards)
    for index, original in enumerate(rewards):
        if remaining <= 0:
            break
        if start + index in selected or fit(original):
            continue
        eligible = [
            candidate
            for candidate in candidates
            if candidate[3] is None or owned[candidate[2]] < candidate[3]
        ]
        if not eligible:
            break
        best = max(eligible, key=lambda item: (item[0], -owned[item[2]]))
        _, card_id, identity, _ = best
        candidates = [candidate for candidate in candidates if candidate[2] != identity]
        if original in game.BY_ID:
            owned[game.limit_identity(original)] -= 1
        owned[identity] += 1
        rewards[index] = pool[start + index] = card_id
        remaining -= 1
    run["last_reward_card"] = rewards[0]


def _slot_budget(run):
    bonus = paths.rank(run, "forge")
    if paths.strength() == 1 and bonus:
        bonus = (bonus + 1) // 2
    return configured_slots() + bonus + millennium_combos.fit_bonus(run)


class _FittingReroll:
    def __init__(self, rng, candidates):
        self.rng = rng
        self.candidates = candidates

    def __getattr__(self, name):
        return getattr(self.rng, name)

    def choice(self, source):
        return self.rng.choice(self.candidates)


def _reroll_candidates(run, slot, game):
    import random_cards

    offer = run.get("reward_slots") or {}
    indices = offer.get("indices") or ()
    if (offer.get("kind") == "deck" or not offer.get("pending") or not offer.get("source")
            or run.get("stage") not in ("shop", "complete")
            or offer.get("duel") != (run.get("duel") or {}).get("id")
            or type(slot) is not int or not 0 <= slot < len(indices)
            or any(type(index) is not int for index in indices)
            or not _slot_budget(run) or random_cards.has_pool(run)):
        return ()
    pool = run["pool"]
    index = indices[slot]
    if not 0 <= index < len(pool) or index in run.get("selected", ()) or pool[index] not in game.BY_ID:
        return ()
    previous = game.limit_identity(pool[index])
    _, owned, candidates = _ranked_cards(run, offer["source"], min(indices), game)
    candidates = [candidate for candidate in candidates if candidate[2] != previous]
    if not candidates:
        return ()
    best = max((rating, -owned[identity]) for rating, _, identity, _ in candidates)
    return [card for rating, card, identity, _ in candidates if (rating, -owned[identity]) == best]


def install(game):
    """Wrap the native reward slots for both solo and each player in Tag."""
    import reward_slots

    original = reward_slots.prepare
    native_reroll = reward_slots.reroll
    if getattr(original, "_powered_deck_fit", False):
        return

    @wraps(original)
    def prepare(run, source, start):
        # Build the original serialized reward offer first. Its index and
        # reroll-source semantics are preserved for existing shop clients.
        original(run, source, start)
        offer = run.get("reward_slots") or {}
        _target_cards(run, offer.get("source", ()), start, _slot_budget(run), game)

    @wraps(native_reroll)
    def reroll(run, slot, rng=random):
        candidates = _reroll_candidates(run, slot, game)
        return native_reroll(run, slot, _FittingReroll(rng, candidates) if candidates else rng)

    prepare._powered_deck_fit = True
    reward_slots.prepare = prepare
    reward_slots.reroll = reroll
