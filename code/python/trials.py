"""Optional personal campaign objectives and account unlocks."""

from functools import wraps

STATE = "powered_campaign_trial"
PROFILE = "powered_campaign_trials"
TITLE = "Choose an optional campaign trial"
HOLD = "powered_trial_hold"
CURVE = "powered_trial_curve"
SKIP = "powered_trial_skip"
CHOICES = (HOLD, CURVE, SKIP)


def unlocked(profile):
    saved = profile.get(PROFILE)
    return {key for key in (HOLD, CURVE) if isinstance(saved, list) and key in saved}


def merge(incoming, current, merged):
    accomplishments = unlocked(incoming) | unlocked(current)
    if accomplishments:
        merged[PROFILE] = sorted(accomplishments)
    return merged


def queue(run):
    if ((run.get(STATE) or {}).get("status") == "offered" and not run.get("round")
            and not run.get("relic_offer")):
        run["relic_offer"] = {"title": TITLE, "options": list(CHOICES), "rerolls_left": 0}
        run["relic_picks"] = 1


def qualified(game, run, winner, lp):
    if winner != 0:
        return False
    key = run[STATE]["type"]
    if key == HOLD:
        return type(lp) is int and lp >= 4000
    if key == CURVE:
        pool = run.get("pool") or ()
        ids = [pool[i] for i in (run.get("selected") or ()) if type(i) is int and 0 <= i < len(pool)]
        main = [game.BY_ID.get(card, {}).get("data", {}) for card in ids if not game.is_extra(card)]
        return bool(main) and all(data and (not data.get("type", 0) & 1 or data.get("level", 0) <= 6)
                                  for data in main)
    return False


def advance(run, round_index, receipt, passed, complete):
    import run_timeline

    trial = run.get(STATE) or {}
    if trial.get("status") != "active" or trial.get("receipt") == receipt:
        return False
    trial["receipt"] = receipt
    length = run_timeline.length(run)
    if (not passed or trial["wins"] != round_index or (complete and round_index != length - 1)
            or (round_index >= length - 1 and not complete)):
        trial["status"] = "failed"
        return False
    trial["wins"] += 1
    if complete:
        trial["status"] = "complete"
        return True
    return False


def install(game):
    import choice_relics
    import content
    import mod_events
    import mod_hooks
    import mod_modes
    import storage
    from pathlib import Path
    from tag_campaign import TagCampaign

    orig_start = mod_hooks.run_started
    if getattr(orig_start, "_powered_trials", False):
        return
    orig_choose = choice_relics.choose_relic
    orig_merge = storage.merge_room_profile
    orig_read = storage.read
    orig_restore = TagCampaign.restore.__func__

    def install_finisher():
        original = getattr(game, "finish_duel", None)
        if original is None or getattr(original, "_powered_trials", False):
            return

        @wraps(original)
        def finish(run, result, *args, **kwargs):
            trial = run.get(STATE) or {}
            active = trial.get("status") == "active" and not mod_modes.no_progress(run) and not run.get("secret_challenge")
            visit = run.get("round", 0)
            passed = active and qualified(game, run, result.get("winner"), result.get("lp"))
            output = original(run, result, *args, **kwargs)
            if active and advance(run, visit, result["id"], passed, run.get("stage") == "complete"):
                profile = storage.profile()
                profile[PROFILE] = sorted(unlocked(profile) | {trial["type"]})
                storage.write(storage.ROOT / "profile.json", profile)
            return output

        finish._powered_trials = True
        game.finish_duel = finish

    @wraps(orig_start)
    def start(run, rng=None):
        install_finisher()
        result = orig_start(run, rng)
        config = mod_events.options().get("powered-runs", {})
        if (config.get("mastery_quick_start", "fast").endswith("_trials")
                and not run.get("round") and not run.get("history") and not mod_modes.no_progress(run)
                and run.get("challenge_level", 0) >= 0 and not run.get("secret_challenge")
                and not content.fixed_deck(run)):
            run[STATE] = {"status": "offered"}
            queue(run)
        return result

    @wraps(orig_choose)
    def choose(run, key, *args, **kwargs):
        if key not in CHOICES:
            result = orig_choose(run, key, *args, **kwargs)
            queue(run)
            return result
        offer = run.get("relic_offer") or {}
        if (run.get("round") or (run.get(STATE) or {}).get("status") != "offered"
                or offer.get("title") != TITLE or key not in offer.get("options", ())):
            raise ValueError("This campaign trial choice is closed.")
        run[STATE] = {"status": "skipped"} if key == SKIP else {"type": key, "status": "active", "wins": 0}
        run["relic_offer"] = None
        run["relic_picks"] = 0
        return key

    @wraps(orig_read)
    def read(path, *args, **kwargs):
        output = orig_read(path, *args, **kwargs)
        if Path(path).parent == storage.ROOT and isinstance(output, dict) and STATE in output:
            install_finisher()
        return output

    @classmethod
    def restore(cls, data):
        install_finisher()
        return orig_restore(cls, data)

    @wraps(orig_merge)
    def merge_profile(incoming, current=None):
        current = storage.profile() if current is None else current
        return merge(incoming, current, orig_merge(incoming, current))

    start._powered_trials = True
    mod_hooks.run_started = start
    choice_relics.choose_relic = choose
    storage.read = read
    TagCampaign.restore = restore
    storage.merge_room_profile = merge_profile
