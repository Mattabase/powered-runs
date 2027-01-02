"""Workshop previews and shared rewards for the host-authoritative Tag campaign."""

from functools import wraps

from . import paths, relay, rival

MOD_ID = "powered-runs"
MARK = "powered_workshop"
SERVICES = {
    "coins": {"coins": 25, "label": "Workshop: +25 team coins"},
    "rich": {"coins": 40, "label": "Workshop: +40 team coins"},
    "repair": {"heal": 1500, "label": "Workshop: up to 1,500 team LP"},
}


def _mark(campaign):
    import mod_events
    import run_timeline
    from . import scout

    options = mod_events.options().get(MOD_ID, {})
    count = {"off": 0, "one": 1, "two": 2}.get(options.get("tag_workshop", "two"), 2)
    campaign.shared.pop(MARK, None)
    round_index = campaign.shared["round"]
    if not count or run_timeline.is_boss(campaign.players[0], round_index):
        return
    routes = list(dict.fromkeys(campaign.players[0].get("routes", ())))
    marked = scout.workshop_order(campaign.players[0], routes)[:min(count, max(0, len(routes) - 2))]
    if marked:
        campaign.shared[MARK] = {
            "round": round_index,
            "loop": campaign.shared.get("loop", 0),
            "opponents": marked,
            "service": options.get("tag_workshop_service", "varied").removesuffix("_reliquary_off").removesuffix("_expeditions_off").split("_mystery_", 1)[0],
        }


def _offers(mark):
    mode = mark.get("service", "coins")
    if mode == "varied":
        return dict(zip(mark.get("opponents", ()), (SERVICES["coins"], SERVICES["repair"])))
    return dict.fromkeys(mark.get("opponents", ()), SERVICES.get(mode, SERVICES["coins"]))


def _current(campaign):
    mark = campaign.shared.get(MARK) or {}
    if (
        mark.get("round") == campaign.shared["round"]
        and mark.get("loop") == campaign.shared.get("loop", 0)
    ):
        return mark
    return {}


def _pay(campaign, service):
    import content
    from . import rest

    shared = campaign.shared
    if "coins" in service:
        gained = min(service["coins"], max(0, content.MAX_COINS - shared["gold"]))
        shared["gold"] += gained
        for run in campaign.players:
            run["last_gold"] = run.get("last_gold", 0) + gained
            run.setdefault("last_rewards", {})["Workshop"] = gained
            run.setdefault("last_reward_notes", {})["powered_workshop_coins"] = gained
    else:
        host = campaign.players[0]
        gained = rest._heal(host, service["heal"])
        shared["lp"] += gained
        for run in campaign.players:
            run.setdefault("last_reward_notes", {})["powered_workshop_heal"] = gained
    campaign.sync()


def _normalize_locks(campaign):
    # Native Tag relic-pick can copy a missing lock list into shared state
    # as None. Expanded expects the lock list to be iterable on route refresh.
    if campaign.shared.get("relic_locks") is None:
        campaign.shared["relic_locks"] = list(next((run["relic_locks"] for run in campaign.players if run.get("relic_locks")), ()))
    for run in campaign.players:
        if run.get("relic_locks") is None:
            run["relic_locks"] = list(campaign.shared["relic_locks"])


def install():
    """Bind to the Tag host's route, view and settlement entry points."""
    from tag_campaign import TagCampaign

    original_routes = TagCampaign.routes
    if getattr(original_routes, "_powered_workshop", False):
        return
    original_view = TagCampaign.view
    original_finish = TagCampaign.finish

    @wraps(original_routes)
    def routes(self, *args, **kwargs):
        _normalize_locks(self)
        result = original_routes(self, *args, **kwargs)
        from . import scout
        scout.seed(self.players, self.shared)
        rival.routes(self.players, self.rng, self.shared)
        _mark(self)
        if relay.KEY not in self.shared:
            self.shared[relay.KEY] = relay.settings()
        return result

    @wraps(original_view)
    def view(self, seat):
        from .hooks import SHOP_SUFFIX, shop_ahead

        result = original_view(self, seat)
        mark = _current(self)
        rewards = result["run"].get("route_rewards", {})
        if shop_ahead(result["run"]):
            for reward in rewards.values():
                if reward.get("label"):
                    reward["label"] += SHOP_SUFFIX
        from . import scout
        for opponent, service in _offers(mark).items():
            if scout.replaces_workshop(result["run"], opponent):
                continue
            reward = rewards.get(str(opponent))
            if reward and reward.get("label"):
                reward["label"] += " · " + service["label"]
        contract = relay.preview(self.shared.get(relay.KEY) or relay.settings())
        first = next(iter(result["run"].get("routes", ())), None)
        if contract and first is not None and str(first) in rewards:
            rewards[str(first)]["label"] += " · " + contract
        paths.label_routes(result["run"], rewards)
        return result

    @wraps(original_finish)
    def finish(self, winner, lp, events, reason=0):
        mark = _current(self)
        eligible = (
            winner == 0
            and self.phase == "duel"
            and (self.duel or {}).get("mode") != "pvp"
        )
        from . import scout
        offers = _offers(mark)
        # If both seats choose a different Workshop reward, the host's pick wins.
        selected = next(
            (offers[run["opponent"]] for run in self.players if run.get("opponent") in offers
             and not scout.replaces_workshop(run, run["opponent"])),
            None,
        ) if eligible else None
        scouting = scout.reward_offer(self.players, offers) if eligible else None
        relay_coins = relay.reward(self.shared.get(relay.KEY) or relay.settings(), events) if eligible else 0
        # Complete Collection 3.0.38 checks membership in this field during
        # the route refresh. Tag can copy a missing lock list as null.
        if self.phase == "duel":
            _normalize_locks(self)
        result = original_finish(self, winner, lp, events, reason)
        if selected and not scouting:
            _pay(self, selected)
        if relay_coins:
            import content

            gained = min(relay_coins, max(0, content.MAX_COINS - self.shared["gold"]))
            self.shared["gold"] += gained
            for run in self.players:
                run["last_gold"] = run.get("last_gold", 0) + gained
                run.setdefault("last_rewards", {})["Tag Relay Contract"] = gained
                run.setdefault("last_reward_notes", {})["powered_relay_coins"] = gained
            self.sync()
        return result

    routes._powered_workshop = True
    TagCampaign.routes = routes
    TagCampaign.view = view
    TagCampaign.finish = finish
