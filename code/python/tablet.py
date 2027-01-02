"""Millennium Tablet recipes, consent and retained fusion powers."""

from functools import wraps
from itertools import combinations
from pathlib import Path
import re

from . import mastery, millennium_settings

STATE = "powered_millennium_tablet"
PROPOSAL = "powered_tablet_proposal"
VISIT = "powered_tablet_visit"
PAID = "powered_tablet_paid"
UI = "powered_tablet_ui"
RESULTS = "powered_tablet_results"
PREFIX = "powered_tablet_"
PASS = PREFIX + "pass"
APPROVE_PREFIX = PREFIX + "confirm_"
CANCEL = PREFIX + "cancel"
NAMES = ("Puzzle", "Rod", "Necklace", "Ring", "Scales", "Key", "Eye")
PAIRS = {PREFIX + f"pair_{a}{b}": (a, b) for a, b in combinations(range(7), 2)}
BINDS = {PREFIX + f"bind_{n}": (n,) for n in range(7)}
FIXED = {
    PREFIX + "arsenal": ((0, 1), ()),
    PREFIX + "fortune": ((2, 3), ()),
    PREFIX + "oath": ((4, 5), ()),
    PREFIX + "crown": ((), ("arsenal", "fortune")),
    PREFIX + "sanctuary": ((), ("crown", "oath")),
    PREFIX + "eye": ((6,), ("sanctuary",)),
}
CONFIRMATIONS = {APPROVE_PREFIX + recipe.removeprefix(PREFIX): recipe
                 for recipe in (*PAIRS, *BINDS, *FIXED)}
CHOICES = {*PAIRS, *BINDS, *FIXED, *CONFIRMATIONS, PASS, CANCEL}
TITLE = "Millennium Tablet altar"
# Item affinity changes the strength of the next permanent ability.
AFFINITY = (3, 4, 2, 3, 2, 1, 4)
FIXED_NAMES = ("Arsenal Seal", "Fortune Seal", "Guardian Seal", "Royal Crown",
               "Sanctuary Tablet", "Millennium Tablet Ascendant")
FREE_NAMES = ("Duelist's Tribute", "Guardian's Renewal", "Seer's Opening", "Judgment Seal",
              "Royal Recovery", "Millennium Tablet Ascendant")


FREE_RESULTS = tuple(f"{PREFIX}result_free_{index}" for index in range(1, 7))
FIXED_RESULTS = {recipe: PREFIX + "result_fixed_" + recipe.removeprefix(PREFIX) for recipe in FIXED}
RESULT_IDS = {*FREE_RESULTS, *FIXED_RESULTS.values()}


def _owned(run):
    return {i for i, piece in enumerate(mastery.ITEMS) if piece in (run.get("artifacts") or ())}


def _visit(run):
    return [run.get("loop", 0), run["round"]]


def _state(run):
    return run.get(STATE) or {"version": 1, "mode": millennium_settings.current().fusion, "steps": []}


def candidates(run):
    state = _state(run)
    steps = state["steps"]
    owned = _owned(run)
    bound = {i for step in steps for i in step["pieces"]}
    if state["mode"] == "freeform":
        options = BINDS if steps else PAIRS
        return [key for key, pieces in options.items() if set(pieces) <= owned - bound]
    made = {step["recipe"].removeprefix(PREFIX) for step in steps}
    return [key for key, (pieces, prerequisites) in FIXED.items()
            if key.removeprefix(PREFIX) not in made and set(pieces) <= owned - bound
            and set(prerequisites) <= made]


def preview(run, key):
    if key not in candidates(run):
        raise ValueError("That Tablet recipe is unavailable.")
    state = _state(run)
    fixed = state["mode"] == "fixed"
    index = list(FIXED).index(key) if fixed else len(state["steps"])
    pieces = FIXED[key][0] if fixed else (PAIRS | BINDS)[key]
    affinity = max((AFFINITY[i] for i in pieces), default=3)
    names = FIXED_NAMES if fixed else FREE_NAMES
    ability, amount = (
        ("coins", 12 + 4 * affinity), ("heal", 240 + 90 * affinity),
        ("hand", 1), ("enemy", 200 + 100 * affinity),
        ("boss_heal", 450 + 150 * affinity), ("capstone", 1),
    )[index]
    return {"recipe": key, "pieces": list(pieces), "name": names[index],
            "ability": ability, "amount": amount}


def _description(power):
    amount = power["amount"]
    return {
        "coins": f"+{amount} coins after each win",
        "heal": f"heal up to {amount} LP after each win",
        "hand": "+1 opening card for the lead duelist",
        "enemy": f"opponents start with up to {amount} fewer LP",
        "boss_heal": f"heal up to {amount} extra LP after boss wins",
        "capstone": "+1 lead opening card, up to 900 temporary LP and opponents start with up to 700 fewer LP",
    }[power["ability"]]


def _visual(run, power):
    state = _state(run)
    steps = state["steps"]
    dependencies = FIXED.get(power["recipe"], ((), ()))[1]
    by_recipe = {step["recipe"].removeprefix(PREFIX): step["name"] for step in steps}
    inputs = [{"kind": "piece", "id": mastery.ITEMS[i], "name": NAMES[i]} for i in power["pieces"]]
    inputs.extend({"kind": "seal", "id": key, "name": by_recipe[key]} for key in dependencies)
    if state["mode"] == "freeform" and steps:
        inputs.insert(0, {"kind": "seal", "id": "tablet", "name": f"Tablet · Stage {len(steps)}"})
    result_id = FIXED_RESULTS[power["recipe"]] if state["mode"] == "fixed" else FREE_RESULTS[len(steps)]
    return {"inputs": inputs, "recipe": power["recipe"], "name": power["name"], "id": result_id,
            "power": _description(power), "stage": len(steps) + 1, "mode": state["mode"],
            "retained": [step["name"] for step in steps]}


def restore_results(run):
    """Rebuild display-only relic ownership from verified completed operations."""
    state = run.get(STATE) or {}
    mode = state.get("mode")
    steps = state.get("steps")
    if state.get("version") != 1 or mode not in ("freeform", "fixed") or not isinstance(steps, list):
        run.pop(RESULTS, None)
        return []
    stage = dict(run, **{STATE: {"version": 1, "mode": mode, "steps": []}})
    recorded = stage[STATE]["steps"]
    results = []
    for step in steps[:6]:
        if not isinstance(step, dict):
            break
        pieces = step.get("pieces")
        if not isinstance(pieces, list) or any(type(i) is not int or not 0 <= i < len(mastery.ITEMS) for i in pieces):
            break
        # Historical ingredients validate an existing receipt without granting any Items.
        stage["artifacts"] = [*stage.get("artifacts", ()), *(mastery.ITEMS[i] for i in pieces)]
        recipe = step.get("recipe")
        if not isinstance(recipe, str) or recipe not in candidates(stage) or preview(stage, recipe) != step:
            break
        result = _visual(stage, step)
        results.append(result)
        recorded.append(step)
    run[RESULTS] = results
    return results


def _ui(run):
    if power := run.get(PROPOSAL):
        return {"phase": "confirm", "proposal": _visual(run, power)}
    offer = run.get("relic_offer") or {}
    if not offer.get("title", "").startswith(TITLE):
        return None
    keys = set(candidates(run)) & set(offer["options"])
    return {"phase": "recipes", "recipes": {
        key: _visual(run, preview(run, key)) for key in offer["options"] if key in keys
    }}


def _write_offer(run, title, options):
    run["relic_offer"] = {"title": title, "options": options, "rerolls_left": 0}
    run["relic_picks"] = 1


def _clear(run):
    if set((run.get("relic_offer") or {}).get("options", ())) & CHOICES:
        run["relic_offer"] = None
        run["relic_picks"] = 0


def queue(players):
    lead = players[0]
    if (lead.get(VISIT) == _visit(lead) or lead.get(PROPOSAL)
            or lead.get("challenge_level", 0) < 0 or lead.get("secret_challenge")
            or any(p.get("relic_offer") for p in players)):
        return
    options = candidates(lead)
    if options:
        state = _state(lead)
        active = ", ".join(step["name"] for step in state["steps"])
        title = f"{TITLE} Ã‚Â· {state['mode'].title()}"
        if active:
            title += f" Ã‚Â· Active: {active}"
        _write_offer(lead, title, [*options, PASS])
        lead[UI] = _ui(lead)


def _choose(players, seat, key):
    lead, player = players[0], players[seat]
    offer = player.get("relic_offer") or {}
    if key not in offer.get("options", ()):
        # Duplicate network delivery after a resolution is harmless.
        return
    proposal = lead.get(PROPOSAL)
    if key == PASS:
        lead.pop(UI, None)
        _clear(lead)
        lead[VISIT] = _visit(lead)
    elif key == CANCEL:
        lead.pop(PROPOSAL, None)
        lead.pop(UI, None)
        _clear(player)
        lead[VISIT] = _visit(lead)
    elif key in CONFIRMATIONS:
        if not proposal or CONFIRMATIONS[key] != proposal["recipe"] or preview(lead, proposal["recipe"]) != proposal:
            raise ValueError("Tablet terms changed. Cancel to continue.")
        state = _state(lead)
        lead[STATE] = {**state, "steps": [*state["steps"], proposal]}
        restore_results(lead)
        lead.pop(PROPOSAL)
        lead.pop(UI, None)
        _clear(player)
        # Allow another operation when several pieces are already owned.
        queue(players)
    elif seat == 0:
        power = preview(lead, key)
        reviewer = players[-1]
        if reviewer is not lead and reviewer.get("relic_offer"):
            raise ValueError("Finish your teammate's current offer before fusing.")
        lead.setdefault(STATE, _state(lead))
        lead[PROPOSAL] = power
        lead[UI] = _ui(lead)
        _clear(lead)
        title = f"Fuse {power['name']}? {_description(power)}. Keep all owned abilities."
        _write_offer(reviewer, title, [APPROVE_PREFIX + key.removeprefix(PREFIX), CANCEL])


def _setup(run, lp, enemy_lp, hand0, hand1):
    for power in (run.get(STATE) or {}).get("steps", ()):
        ability, amount = power["ability"], power["amount"]
        if ability in ("hand", "capstone"):
            hand0 = min(10, hand0 + 1)
        if ability == "capstone":
            lp += min(900, max(0, 10000 - lp))
        if ability in ("enemy", "capstone"):
            enemy_lp -= min(max(0, enemy_lp - 1), amount if ability == "enemy" else 700, enemy_lp // 4)
    return lp, enemy_lp, hand0, hand1


def _settle(run, won, boss):
    import content
    from . import rest

    steps = (run.get(STATE) or {}).get("steps", ())
    visit = _visit(run)
    if not won or not steps or run.get(PAID) == visit:
        return
    run[PAID] = visit
    for power in steps:
        ability, amount = power["ability"], power["amount"]
        if ability == "coins":
            run["gold"] += min(amount, max(0, content.MAX_COINS - run["gold"]))
        elif ability == "heal" or (ability == "boss_heal" and boss):
            run["lp"] += rest._heal(run, amount)


def label_routes(run, rewards):
    steps = (run.get(STATE) or {}).get("steps", ())
    route = next(iter(run.get("routes") or ()), None)
    for row in rewards.values():
        if isinstance(row.get("label"), str):
            row["label"] = re.sub(r" Â· Tablet \[[^\]]*\]", "", row["label"])
    row = rewards.get(str(route), {})
    if steps and row.get("label"):
        row["label"] += " Â· Tablet [" + ", ".join(
            f"{step['name']}: {_description(step)}" for step in steps
        ) + "]"


def install():
    import choice_relics
    import mod_hooks
    import random_cards
    import storage
    from tag_campaign import TagCampaign

    original_choose = choice_relics.choose_relic
    if getattr(original_choose, "_powered_tablet", False):
        return
    original_apply = TagCampaign.apply
    original_waiting = TagCampaign.choice_waiting
    original_view = TagCampaign.view
    original_setup = mod_hooks.duel_setup
    original_prepare = TagCampaign.prepare
    original_ended = mod_hooks.duel_ended
    original_read = storage.read
    original_restore = TagCampaign.restore.__func__
    original_random = random_cards.relic_allowed

    @wraps(original_choose)
    def choose(run, key, *args, **kwargs):
        if key in CHOICES:
            return _choose([run], 0, key)
        return original_choose(run, key, *args, **kwargs)

    @wraps(original_apply)
    def apply(room, seat, action, value):
        if action == "relic-pick" and isinstance(value, str) and value in CHOICES:
            if room.phase == "shop":
                _choose(room.players, seat, value)
                room.try_leave()
            return
        return original_apply(room, seat, action, value)

    @wraps(original_view)
    def view(room, seat):
        result = original_view(room, seat)
        run = result["run"]
        lead = room.players[0]
        state = lead.get(STATE)
        ui = _ui(lead)
        if ui:
            role = ("host-waiting" if seat == 0 else "guest-review") if ui["phase"] == "confirm" else "host-recipes"
            run[UI] = {**ui, "role": role}
        else:
            run.pop(UI, None)
        if state:
            run[STATE] = state
            run[RESULTS] = lead.get(RESULTS) if RESULTS in lead else restore_results(dict(lead))
            label_routes(run, run.get("route_rewards") or {})
        return result

    @wraps(original_read)
    def read(path, *args, **kwargs):
        run = original_read(path, *args, **kwargs)
        file = Path(path)
        if (isinstance(run, dict) and run.get(STATE) and file.parent == storage.ROOT
                and file.suffix == ".json" and (file.stem == "run" or file.stem.removeprefix("run-").isdigit())):
            restore_results(run)
            ui = _ui(run)
            if ui:
                run[UI] = ui
        return run

    @classmethod
    def restore(cls, data):
        room = original_restore(cls, data)
        restore_results(room.players[0])
        return room

    @wraps(original_waiting)
    def waiting(room, seat):
        return original_waiting(room, seat) or bool(room.players[0].get(PROPOSAL))

    @wraps(original_setup)
    def setup(run, lp, enemy_lp, hand0, hand1, rng=None):
        return _setup(run, *original_setup(run, lp, enemy_lp, hand0, hand1, rng))

    @wraps(original_prepare)
    def prepare(room):
        result = original_prepare(room)
        # Tag reconstructs shared life totals after its per-seat duel setup.
        # Apply the Tablet's LP changes to the final team specification once.
        duel = room.duel
        if duel and duel.get("mode") != "pvp":
            duel["lp"], duel["enemyLP"], _, _ = _setup(
                room.players[0], duel["lp"], duel["enemyLP"], 0, 0
            )
        return result

    @wraps(original_ended)
    def ended(run, won, boss, *args, **kwargs):
        result = original_ended(run, won, boss, *args, **kwargs)
        _settle(run, won, boss)
        return result

    @wraps(original_random)
    def random_relic(run, key):
        return key not in RESULT_IDS and key not in CHOICES and original_random(run, key)

    choose._powered_tablet = True
    choice_relics.choose_relic = choose
    TagCampaign.apply = apply
    TagCampaign.choice_waiting = waiting
    TagCampaign.view = view
    TagCampaign.restore = restore
    storage.read = read
    TagCampaign.prepare = prepare
    mod_hooks.duel_setup = setup
    mod_hooks.duel_ended = ended
    random_cards.relic_allowed = random_relic
