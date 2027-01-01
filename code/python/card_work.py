"""Legal rest-stop upgrades and transforms for each player's card pool."""

from collections import Counter

from . import deck_fit

UPGRADE = "powered_rest_upgrade"
TRANSFORM = "powered_rest_transform"
CONFIRM = "powered_card_work_confirm"
CANCEL = "powered_card_work_cancel"
NEXT = "powered_card_work_next"
PASS = "powered_card_work_pass"
SERVICES = (UPGRADE, TRANSFORM)
CHOICES = (*SERVICES, CONFIRM, CANCEL, NEXT, PASS)
PREVIEW = "Confirm card work"
_installed = False
UPGRADES = "powered_card_upgrades"


def enable():
    import passives
    import mod_events
    from functools import wraps
    from tag_campaign import TagCampaign

    global _installed
    if _installed:
        return
    _installed = True
    original_script = passives.script
    original_prepare = TagCampaign.prepare
    original_reward = mod_events.reward

    @wraps(original_script)
    def script(run, *args, **kwargs):
        base = original_script(run, *args, **kwargs)
        return base if run.get("history_mode") == "tag" else base + _upgrade_lua([run])

    @wraps(original_prepare)
    def prepare(room, *args, **kwargs):
        result = original_prepare(room, *args, **kwargs)
        if room.duel and room.duel.get("mode") != "pvp":
            room.duel["passives"] += _upgrade_lua(room.players)
        return result

    @wraps(original_reward)
    def reward(run, value, rng=None):
        if (value or {}).get("ref") != "menu:powered-runs:workshop:1":
            return original_reward(run, value, rng)
        if not run or run.get("stage") != "shop" or run.get("history_mode") == "tag":
            raise ValueError("Workshop salvage is only available at a solo shop.")
        try:
            picked = [int(index) for index in (value or {}).get("cards", ())]
        except (TypeError, ValueError):
            raise ValueError("Choose one spare card.") from None
        if len(picked) != 1 or not 0 <= picked[0] < len(run["pool"]):
            raise ValueError("Choose one spare card.")
        index = picked[0]
        if index in protected_indexes(run):
            raise ValueError("Cards in decks, protected cards and unresolved victory rewards cannot be salvaged.")
        changes = _salvage_references(run, index)
        result = original_reward(run, value, rng)
        if result.get("traded"):
            run.update(changes)
        return result

    mod_events.reward = reward
    passives.script = script
    TagCampaign.prepare = prepare


def _upgrade_lua(players):
    if not strength() or any(run.get("challenge_level", 0) < 0 for run in players):
        return ""
    upgraded = {}
    for run in players:
        for code, (atk, defense) in (run.get(UPGRADES) or {}).items():
            previous = upgraded.get(int(code), (0, 0))
            upgraded[int(code)] = (max(atk, previous[0]), max(defense, previous[1]))
    if not upgraded:
        return ""
    lines = []
    for code, (atk, defense) in sorted(upgraded.items()):
        lines.append(f"""
do
 local e=Effect.GlobalEffect()
 e:SetType(EFFECT_TYPE_FIELD)
 e:SetCode(EFFECT_UPDATE_ATTACK)
 e:SetTargetRange(LOCATION_MZONE,0)
 e:SetTarget(function(_,c) return c:IsFaceup() and c:GetOriginalCode()=={code} end)
 e:SetValue({int(atk)})
 Duel.RegisterEffect(e,0)
 local d=e:Clone()
 d:SetCode(EFFECT_UPDATE_DEFENSE)
 d:SetValue({int(defense)})
 Duel.RegisterEffect(d,0)
end
""")
    return "".join(lines)


def strength():
    import mod_events

    value = mod_events.options().get(deck_fit.MOD_ID, {}).get(deck_fit.OPTION_ID, "2")
    _, _, mode = value.partition("_work_")
    return {"off": 0, "standard": 1}.get(mode, 2) if _installed else 0


def _type(card):
    return int(card.get("data", {}).get("type") or 0)


def _legal(run, game):
    import approved_relics
    import custom_cards
    import random_cards

    if random_cards.has_pool(run):
        return []
    owned = Counter(game.limit_identity(card) for card in run["pool"] if card in game.BY_ID)
    reward = run.get("reward_slots") or {}
    source = reward.get("source") or run.get("last_reward_cards", ())
    candidates = dict.fromkeys([*deck_fit.reward_source_cards(source), *deck_fit._starter_cards(run), *run["pool"]])
    legal = []
    for card_id in candidates:
        card = game.BY_ID.get(card_id)
        if not card or card_id in custom_cards.IDS or random_cards.is_random(card_id) or _type(card) & 0x4000:
            continue
        limit = approved_relics.card_limit(run, card_id)
        if limit is None or owned[game.limit_identity(card_id)] < limit:
            legal.append(card_id)
    return legal


def _role(game, card_id):
    card_type = _type(game.BY_ID[card_id])
    mechanics = 0x40 | 0x80 | 0x2000 | 0x800000 | 0x4000000
    return card_type & 7, game.is_extra(card_id), card_type & mechanics


def _upgrades(run, game, mode, blocked):
    marks = run.get("card_marks") or {}
    targets = [index for index in run["selected"] if 0 <= index < len(run["pool"])]
    targets.sort(key=lambda index: -marks.get(str(run["pool"][index]), 0))
    seen = set()
    for index in targets:
        current = run["pool"][index]
        card = game.BY_ID.get(current)
        if (not card or not _type(card) & 1 or _type(card) & (0x4000 | 0x4000000) or marks.get(str(current)) == -1
                or str(current) in blocked or current in seen):
            continue
        seen.add(current)
        atk, defense = (400, 300) if mode == 2 else (200, 150)
        yield {"from": current, "atk": atk, "def": defense, "index": index}


def protected_indexes(run):
    """Pool copies that card work and Workshop salvage must never consume."""
    pool = run.get("pool") or []
    protected = set(run.get("selected") or ())
    for slot in run.get("deck_slots") or ():
        for pair in slot or ():
            if isinstance(pair, (list, tuple)) and len(pair) == 2 and type(pair[0]) is int:
                protected.add(pair[0])
    protected.update(int(index) for index in (run.get("card_mods") or {}) if str(index).isdigit())
    reward = run.get("reward_slots") or {}
    if reward.get("pending"):
        protected.update(reward.get("indices") or ())
    names = set(run.get("guaranteed") or ()) | set(run.get("golden_cards") or ())
    names.add(run.get("golden_card"))
    marks = run.get("card_marks") or {}
    legacy = run.get("faulty") or {}
    for index, card in enumerate(pool):
        if card in names or str(card) in legacy or card in legacy or marks.get(str(card), marks.get(card)) in (1, "1"):
            protected.add(index)
    return protected


def _salvage_references(run, index):
    """Validate and remap saved deck and unresolved reward references before native removal."""
    pool = run["pool"]
    changes = {}
    if "deck_slots" in run:
        import deck_slots

        slots = deck_slots.clean(run, run["deck_slots"])
        changes["deck_slots"] = [
            [[old - int(old > index), card] for old, card in slot] if slot is not None else None
            for slot in slots
        ]
    reward = run.get("reward_slots") or {}
    if reward.get("pending") and "indices" in reward:
        indices = reward["indices"]
        cards = run.get("last_reward_cards") or []
        if len(indices) != len(cards) or any(
            type(old) is not int or not 0 <= old < len(pool) or pool[old] != card or old == index
            for old, card in zip(indices, cards)
        ):
            raise ValueError("Resolve or repair the victory rewards before salvaging cards.")
        changes["reward_slots"] = {**reward, "indices": [old - int(old > index) for old in indices]}
    if "new_cards_from" in run:
        boundary = run["new_cards_from"]
        if type(boundary) is not int or not 0 <= boundary <= len(pool):
            raise ValueError("Invalid collection boundary.")
        changes["new_cards_from"] = boundary - int(index < boundary)
    return changes


def _transforms(run, game, candidates, mode, blocked_indexes=()):
    protected = protected_indexes(run) | set(blocked_indexes)
    marks = run.get("card_marks") or {}
    spare = [
        index for index, card in enumerate(run["pool"])
        if index not in protected and card in game.BY_ID
        and not (_type(game.BY_ID[card]) & 0x4000)
    ]
    spare.sort(key=lambda index: marks.get(str(run["pool"][index]), 0))
    if not spare:
        return
    _, owned, ranked = deck_fit._ranked_cards(run, candidates, len(run["pool"]), game)
    allowed = set(candidates)
    by_fit = sorted((row for row in ranked if row[1] in allowed), key=lambda row: (-row[0], owned[row[2]]))
    for index in spare:
        source = run["pool"][index]
        for rating, candidate, identity, _ in by_fit:
            if mode == 1 and rating < 2:
                continue
            if _role(game, source) == _role(game, candidate) and game.limit_identity(source) != identity:
                yield {"from": source, "to": candidate, "index": index}
                break


def _transform(run, game, candidates, mode, blocked_indexes=()):
    return next(_transforms(run, game, candidates, mode, blocked_indexes), None)


def targets(run, key, game, blocked=()):
    mode = strength()
    if key not in SERVICES or not mode or not run.get("selected"):
        return
    if key == UPGRADE:
        yield from _upgrades(run, game, mode, set(blocked) | set(run.get(UPGRADES) or {}))
    else:
        candidates = _legal(run, game)
        if candidates:
            yield from _transforms(run, game, candidates, mode)


def plan(run, key, game, blocked=()):
    return next(targets(run, key, game, blocked), None)


def team_plans(team, key, game):
    blocked = {code for player in team for code in (player.get(UPGRADES) or {})}
    results = []
    for player in team:
        change = plan(player, key, game, blocked)
        if change and key == UPGRADE:
            blocked.add(str(change["from"]))
        results.append(change)
    return results


def preview(player, change, options, game):
    if change is None:
        excerpt = "No eligible card"
    else:
        before = game.BY_ID[change["from"]]["name"]
        if "to" in change:
            after = game.BY_ID[change["to"]]["name"]
            why = deck_fit.fit_reason(player, change["to"], game)
            excerpt = f"{before} → {after} · {why}"
        else:
            excerpt = f"{before} +{change['atk']} ATK / +{change['def']} DEF"
    player["relic_offer"] = {
        "title": PREVIEW + " · " + excerpt, "options": options, "rerolls_left": 0,
    }
    player["relic_picks"] = 1


def apply(run, key, change):
    if key == UPGRADE:
        run.setdefault(UPGRADES, {})[str(change["from"])] = [change["atk"], change["def"]]
    else:
        index = change["index"]
        if (not 0 <= index < len(run["pool"]) or run["pool"][index] != change["from"]
                or index in protected_indexes(run)):
            raise ValueError("This card is no longer an eligible spare.")
        run["pool"][index] = change["to"]
