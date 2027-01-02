"""Shop-only undo of validated Millennium Tablet fusions."""

from functools import wraps

from copy import deepcopy

from . import native_fusion, paths, pending_choices, tablet

OPEN = "powered_unfusion_open"
APPROVE = "powered_unfusion_approve"
CANCEL = "powered_unfusion_cancel"
PROPOSAL = "powered_unfusion_proposal"
VISIT = "powered_unfusion_visit"
TITLE = "Unfuse a Tablet relic"
SHOP_TITLE = "Relic fusion service"
CHOICES = {*tablet.RESULT_IDS, *native_fusion.RECIPES, OPEN, APPROVE, CANCEL}


def _picks(run):
    return {**candidates(run), **native_fusion.choices(run)}


def _owns_offer(run):
    return (run.get("relic_offer") or {}).get("title", "").startswith((TITLE, SHOP_TITLE))


def candidates(run):
    checked = tablet.restore_results(dict(run))
    state = run.get(tablet.STATE) or {}
    steps = state.get("steps") or []
    if not steps or len(checked) != len(steps):
        return {}
    if state["mode"] == "freeform":
        return {checked[-1]["id"]: checked[-1]}
    dependencies = {name for step in steps for name in tablet.FIXED[step["recipe"]][1]}
    return {entry["id"]: entry for entry in checked if entry["recipe"].removeprefix(tablet.PREFIX) not in dependencies}


def _clear(run):
    run["relic_offer"] = None
    run["relic_picks"] = 0


def _offer(run, title, options):
    run["relic_offer"] = {"title": title, "options": options, "rerolls_left": 0}
    run["relic_picks"] = 1


def choose(players, seat, key):
    lead, player = players[0], players[seat]
    if key == APPROVE and not lead.get(PROPOSAL):
        return
    if lead.get("stage") != "shop" or lead.get(VISIT) == tablet._visit(lead):
        raise ValueError("Unfusion is available once per shop.")
    if key == OPEN:
        eligible = _picks(lead)
        if (seat or not eligible or lead.get(PROPOSAL) or pending_choices.native_choice_pending(players)
                or any(member.get("relic_offer") for member in players)):
            if not eligible:
                raise ValueError("No reversible fusion has recorded original materials and effect state.")
            raise ValueError("Finish the pending choices before reviewing fusions.")
        _offer(lead, SHOP_TITLE if native_fusion.choices(lead) else TITLE, [*eligible, CANCEL])
        return
    offer = player.get("relic_offer") or {}
    if not _owns_offer(player) or key not in offer.get("options", ()):
        return
    if key == CANCEL:
        lead.pop(PROPOSAL, None)
        _clear(player)
        return
    if key == APPROVE:
        proposal = lead.get(PROPOSAL) or {}
        if proposal.get("visit") != tablet._visit(lead) or seat != proposal["seat"]:
            raise ValueError("This unfusion approval is closed.")
        if seat == 0 and len(players) == 2:
            if players[1].get("relic_offer"):
                raise ValueError("Finish your teammate's pending choice first.")
            _clear(lead)
            proposal["seat"] = 1
            _review(players[1], proposal["entry"], " · Teammate review")
            return
        entry = proposal["entry"]
        if entry.get("kind") == "native":
            native_fusion.apply(lead, entry)
            lead[VISIT] = tablet._visit(lead)
            lead.pop(PROPOSAL)
            _clear(player)
            return
        if candidates(lead).get(entry["id"]) != entry:
            raise ValueError("The Tablet changed. Cancel and review the current results.")
        state = lead[tablet.STATE]
        lead[tablet.STATE] = {**state, "steps": [step for step in state["steps"] if step["recipe"] != entry["recipe"]]}
        tablet.restore_results(lead)
        lead[VISIT] = tablet._visit(lead)
        lead[tablet.VISIT] = tablet._visit(lead)
        lead.pop(PROPOSAL)
        _clear(player)
        return
    if seat == 0 and (entry := _picks(lead).get(key)):
        lead[PROPOSAL] = {"entry": entry, "visit": tablet._visit(lead), "seat": 0}
        _review(lead, entry, " · Host review" if len(players) == 2 else "")


def _review(run, entry, suffix):
    inputs = ", ".join(item["name"] for item in entry["inputs"])
    if entry.get("kind") == "native":
        action = "Restore" if entry["operation"] == "unfuse" else "Fuse"
        title = f"{SHOP_TITLE}: {entry['name']} · {action} {inputs} · Free{suffix}"
    else:
        title = f"{TITLE}: {entry['name']} · Release {inputs} · Lose {entry['power']} · Keep your current Pieces · Free{suffix}"
    _offer(run, title, [APPROVE, CANCEL])


def install():
    import choice_relics
    import random_cards
    import storage
    from pathlib import Path
    from tag_campaign import TagCampaign

    orig_choose = choice_relics.choose_relic
    if getattr(orig_choose, "_powered_unfusion", False):
        return
    orig_apply = TagCampaign.apply
    orig_view = TagCampaign.view
    orig_random = random_cards.relic_allowed
    orig_read = storage.read

    @wraps(orig_choose)
    def solo(run, key, *args, **kwargs):
        if key in CHOICES and run.get("history_mode") != "tag" and (key not in native_fusion.RECIPES or _owns_offer(run)):
            choose([run], 0, key)
            return key
        return orig_choose(run, key, *args, **kwargs)

    @wraps(orig_apply)
    def tag(room, seat, action, key):
        if (action == "relic-pick" and isinstance(key, str) and key in CHOICES
                and (key not in native_fusion.RECIPES or _owns_offer(room.players[seat]))):
            if room.phase != "shop":
                raise ValueError("Unfusion is available at the shop.")
            paths.require_idle_trade(room)
            prior = room.players[0].get(VISIT)
            choose(room.players, seat, key)
            lead = room.players[0]
            if lead.get(VISIT) != prior and native_fusion.RECORDS in lead:
                room.shared["artifacts"] = lead["artifacts"][:]
                room.shared[native_fusion.RECORDS] = deepcopy(lead[native_fusion.RECORDS])
                if "rd_deferred" in lead:
                    room.shared["rd_deferred"] = deepcopy(lead["rd_deferred"])
                room.sync()
            room.try_leave()
            return None
        return orig_apply(room, seat, action, key)

    @wraps(orig_view)
    def view(room, seat):
        result = orig_view(room, seat)
        lead = room.players[0]
        result["run"][VISIT] = lead.get(VISIT)
        result["run"][PROPOSAL] = lead.get(PROPOSAL)
        result["run"]["powered_unfusion_host"] = seat == 0
        native_fusion.expose(result["run"])
        return result

    @wraps(orig_read)
    def read(path, *args, **kwargs):
        run = orig_read(path, *args, **kwargs)
        if (Path(path).parent == storage.ROOT and isinstance(run, dict)
                and run.get("stage") == "shop" and run.get("history_mode") != "tag"):
            native_fusion.expose(run)
        return run

    @wraps(orig_random)
    def random(run, key):
        return (key not in CHOICES or key in native_fusion.RECIPES) and orig_random(run, key)

    solo._powered_unfusion = True
    choice_relics.choose_relic = solo
    TagCampaign.apply = tag
    TagCampaign.view = view
    random_cards.relic_allowed = random
    storage.read = read
