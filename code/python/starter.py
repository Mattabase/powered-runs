"""Bounded new-run deck previews and one legal common-card supplement."""

from collections import Counter
from copy import deepcopy

from . import deck_fit, mastery, trials

STATE = "powered_starter_deck"
TITLE = "Choose a starter deck"
BASELINE = "powered_starter_baseline"
RELIABLE = "powered_starter_reliable"
SIGNATURE = "powered_starter_signature"
TOOLBOX = "powered_starter_toolbox"
SUPPLEMENT = "powered_starter_supplement"
TACTICAL = "powered_starter_tactical"
CONFIRM = "powered_starter_confirm"
BACK = "powered_starter_back"
CHOICES = {BASELINE, RELIABLE, SIGNATURE, TOOLBOX, SUPPLEMENT, TACTICAL, CONFIRM, BACK}
NAMES = {BASELINE: "Original deck", RELIABLE: "Reliable opening", SIGNATURE: "Signature support",
         TOOLBOX: "Toolbox opening", SUPPLEMENT: "Starter pack supplement", TACTICAL: "Low-curve opening"}


def begin(game, run):
    import content

    if (run.get("challenge_level", 0) < 0 or run.get("secret_challenge")
            or content.fixed_deck(run) or content.CHARACTERS[run["character"]].get("engine_deck")):
        return
    if not run.get("pool"):
        return
    run[STATE] = {"pending": True}
    queue(game, run)


def _supplement(game, trial):
    import approved_relics
    import content
    import custom_cards
    import random_cards
    import unlocks

    if random_cards.has_pool(trial):
        return None
    pool = trial["pool"]
    selected = trial["selected"]
    locked = set(trial.get("guaranteed") or ()) | set(trial.get("golden_cards") or ())
    locked.add(trial.get("golden_card"))
    existing = {game.limit_identity(card) for card in pool if card in game.BY_ID}
    options = dict.fromkeys(card for pack in trial.get("pack_ids", ())
                            for card in content.PACK_BY_ID.get(pack, {}).get("common", ()))
    candidates = [card for card in options if card in game.BY_ID and not game.is_extra(card)
                  and card not in custom_cards.IDS and not random_cards.is_random(card)
                  and game.limit_identity(card) not in existing and unlocks.card_allowed(game.BY_ID[card])
                  and ((limit := approved_relics.card_limit(trial, card)) is None or limit > 0)]
    if not candidates:
        return None
    fit, _, _ = deck_fit._ranked_cards(trial, (), len(pool), game)
    candidates.sort(key=lambda card: (-fit(card), card))
    removable = sorted((index for index in selected if pool[index] not in locked and not game.is_extra(pool[index])),
                       key=lambda index: (game.auto_score(trial, index), index))
    target = len(pool)
    for card in candidates:
        role = mastery._opening_role(game, card)
        pool.append(card)
        for index in removable:
            if (mastery._opening_role(game, pool[index]) != role
                    or game.auto_score(trial, target) <= game.auto_score(trial, index)):
                continue
            trial["selected"] = sorted(set(selected) - {index} | {target})
            if not game.validate(trial):
                return card
        pool.pop()
        trial["selected"] = selected[:]
    return None


def _trial(game, run, key):
    trial = deepcopy(run)
    if key != BASELINE or game.validate(trial):
        game.auto_deck(trial)
    if game.validate(trial):
        return None
    card = None
    if key == SIGNATURE:
        mastery._signature_deck(game, trial)
    elif key == TOOLBOX:
        mastery._toolbox_deck(game, trial)
    elif key == TACTICAL:
        import storage

        if not trials.unlocked(storage.profile()):
            return None
        _low_curve(game, trial)
    elif key == SUPPLEMENT:
        card = _supplement(game, trial)
        if card is None:
            return None
    if game.validate(trial):
        return None
    return {"selected": trial["selected"], "card": card}


def _low_curve(game, run):
    pool = run["pool"]
    selected = set(run["selected"])
    locked = set(run.get("guaranteed", ())) | set(run.get("golden_cards") or ())
    locked.add(run.get("golden_card"))
    marks = run.get("card_marks") or {}

    def data(index):
        return game.BY_ID.get(pool[index], {}).get("data", {})

    incoming = [i for i in range(len(pool)) if i not in selected and not game.is_extra(pool[i])
                and data(i).get("type", 0) & 1 and 1 <= data(i).get("level", 0) <= 4
                and marks.get(str(pool[i])) != -1]
    incoming.sort(key=lambda i: (-data(i).get("attack", 0), i))
    outgoing = [i for i in sorted(selected) if pool[i] not in locked and marks.get(str(pool[i])) != 1
                and not game.is_extra(pool[i]) and data(i).get("type", 0) & 1 and data(i).get("level", 0) > 4]
    for index in outgoing[:2]:
        for candidate in incoming:
            if candidate in selected:
                continue
            revised = selected - {index} | {candidate}
            run["selected"] = sorted(revised)
            if not game.validate(run):
                selected = revised
                break
        run["selected"] = sorted(selected)


def queue(game, run):
    state = run.get(STATE) or {}
    if (run.get("round") != 0 or run.get("history") or not state.get("pending")
            or state.get("preview") or run.get("relic_offer")
            or run.get(mastery.PENDING_ITEM)):
        return
    base = _trial(game, run, BASELINE)
    if base is None:
        run.pop(STATE, None)
        return
    options = [BASELINE]
    summaries = {BASELINE: _describe(game, run, base)}
    seen = {_deck_identity(run, base)}
    for key in (RELIABLE, SIGNATURE, TOOLBOX, TACTICAL, SUPPLEMENT):
        plan = _trial(game, run, key)
        if plan:
            identity = _deck_identity(run, plan)
            if identity not in seen:
                options.append(key)
                summaries[key] = _describe(game, run, plan)
                seen.add(identity)
    state["summaries"] = summaries
    run["relic_offer"] = {"title": TITLE, "options": options, "rerolls_left": 0}
    run["relic_picks"] = 1


def _chosen_cards(run, plan):
    pool = [*run["pool"], *([plan["card"]] if plan["card"] is not None else [])]
    return [pool[index] for index in plan["selected"]]


def _deck_identity(run, plan):
    return tuple(sorted(Counter(_chosen_cards(run, plan)).items()))


def _describe(game, run, plan):
    before = Counter(run["pool"][index] for index in run.get("selected", ()))
    after = Counter(_chosen_cards(run, plan))
    counts = dict(monsters=0, spells=0, traps=0, extra=0)
    for card, copies in after.items():
        kind = int(game.BY_ID[card].get("data", {}).get("type") or 0)
        role = "extra" if game.is_extra(card) else "monsters" if kind & 1 else "spells" if kind & 2 else "traps"
        counts[role] += copies
    safeguarded = (set(run.get("guaranteed", ())) | set(run.get("golden_cards") or ())
                   | {run.get("golden_card")})
    return {**counts, "before_main": sum(n for card, n in before.items() if not game.is_extra(card)),
            "added": list((after - before).elements()), "removed": list((before - after).elements()),
            "retained": sorted(card for card in before.keys() & after.keys() if card in safeguarded),
            "supplement": plan["card"]}


def choose(game, run, key):
    state = run.get(STATE) or {}
    offer = run.get("relic_offer") or {}
    if not state.get("pending") or key not in offer.get("options", ()):
        raise ValueError("That starter deck choice has closed.")
    preview = state.get("preview")
    if key == BACK:
        state.pop("preview", None)
        run["relic_offer"] = None
        queue(game, run)
    elif key == CONFIRM:
        if not preview:
            raise ValueError("Preview a starter deck before confirming.")
        plan = _trial(game, run, preview["style"])
        if plan != preview["plan"]:
            raise ValueError("The starter pool changed. Go back and preview it again.")
        if plan["card"] is not None:
            run["pool"].append(plan["card"])
        run["selected"] = plan["selected"]
        run[STATE] = {"style": preview["style"], "supplement": plan["card"]}
        run["relic_offer"] = None
        run["relic_picks"] = 0
    else:
        plan = _trial(game, run, key)
        if plan is None:
            raise ValueError("That starter deck is no longer available.")
        state["preview"] = {"style": key, "plan": plan, "display": _describe(game, run, plan)}
        run["relic_offer"] = {"title": NAMES[key],
                              "options": [CONFIRM, BACK], "rerolls_left": 0}
    return key
