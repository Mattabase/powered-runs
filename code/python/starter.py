"""Bounded new-run deck previews and one legal common-card supplement."""

from copy import deepcopy

from . import deck_fit, mastery

STATE = "powered_starter_deck"
TITLE = "Choose a starter deck"
BASELINE = "powered_starter_baseline"
RELIABLE = "powered_starter_reliable"
SIGNATURE = "powered_starter_signature"
TOOLBOX = "powered_starter_toolbox"
SUPPLEMENT = "powered_starter_supplement"
CONFIRM = "powered_starter_confirm"
BACK = "powered_starter_back"
CHOICES = {BASELINE, RELIABLE, SIGNATURE, TOOLBOX, SUPPLEMENT, CONFIRM, BACK}
NAMES = {BASELINE: "Original deck", RELIABLE: "Reliable opening", SIGNATURE: "Signature support",
         TOOLBOX: "Toolbox opening", SUPPLEMENT: "Starter pack supplement"}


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
    elif key == SUPPLEMENT:
        card = _supplement(game, trial)
        if card is None:
            return None
    if game.validate(trial):
        return None
    return {"selected": trial["selected"], "card": card}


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
    seen = {tuple(base["selected"])}
    for key in (RELIABLE, SIGNATURE, TOOLBOX, SUPPLEMENT):
        plan = _trial(game, run, key)
        if plan and (plan["card"] is not None or tuple(plan["selected"]) not in seen):
            options.append(key)
            seen.add(tuple(plan["selected"]))
    run["relic_offer"] = {"title": TITLE, "options": options, "rerolls_left": 0}
    run["relic_picks"] = 1


def _describe(game, run, key, plan):
    pool = [*run["pool"], *([plan["card"]] if plan["card"] is not None else [])]
    before = set(run.get("selected") or ())
    after = set(plan["selected"])
    names = lambda indexes: ", ".join(game.BY_ID[pool[i]]["name"] for i in sorted(indexes))
    title = NAMES[key]
    if after - before:
        title += " · In: " + names(after - before)
    if before - after:
        title += " · Out: " + names(before - after)
    if before == after:
        title += " · Keep your current cards"
    if plan["card"] is not None:
        title += " · Includes one common from an eligible starter pack"
    return title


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
        state["preview"] = {"style": key, "plan": plan}
        run["relic_offer"] = {"title": _describe(game, run, key, plan),
                              "options": [CONFIRM, BACK], "rerolls_left": 0}
    return key
