"""Millennium Tablet recipes, consent and retained fusion powers."""

from functools import wraps
from itertools import combinations
import re

from . import mastery, millennium_settings

STATE = "powered_millennium_tablet"
PROPOSAL = "powered_tablet_proposal"
VISIT = "powered_tablet_visit"
PAID = "powered_tablet_paid"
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


def _choose(players, seat, key):
    lead, player = players[0], players[seat]
    offer = player.get("relic_offer") or {}
    if key not in offer.get("options", ()):
        # Duplicate network delivery after a resolution is harmless.
        return
    proposal = lead.get(PROPOSAL)
    if key == PASS:
        _clear(lead)
        lead[VISIT] = _visit(lead)
    elif key == CANCEL:
        lead.pop(PROPOSAL, None)
        _clear(player)
        lead[VISIT] = _visit(lead)
    elif key in CONFIRMATIONS:
        if not proposal or CONFIRMATIONS[key] != proposal["recipe"] or preview(lead, proposal["recipe"]) != proposal:
            raise ValueError("Tablet terms changed. Cancel to continue.")
        state = _state(lead)
        lead[STATE] = {**state, "steps": [*state["steps"], proposal]}
        lead.pop(PROPOSAL)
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
        state = room.players[0].get(STATE)
        if state:
            run[STATE] = state
            label_routes(run, run.get("route_rewards") or {})
        return result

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

    choose._powered_tablet = True
    choice_relics.choose_relic = choose
    TagCampaign.apply = apply
    TagCampaign.choice_waiting = waiting
    TagCampaign.view = view
    TagCampaign.prepare = prepare
    mod_hooks.duel_setup = setup
    mod_hooks.duel_ended = ended
