export const poweredOptions = Object.freeze({
  "victory_coins": "30",
  "boss_coins": "40",
  "starting_relics": "choose_one",
  "boss_mastery": "generous",
  "deck_fit_slots": "3",
  "workshop": "two",
  "tag_workshop": "two",
  "tag_workshop_service": "rich",
  "relay_contract": "round_trip",
  "relay_coins": "50",
  "rival_rematches": "on",
  "rival_lp": "1000",
  "rival_cards": "6",
  "mastery_pace": "generous",
  "mastery_quick_start": "fast",
  "mastery_relics": "off_24",
  "millennium_starters": "mixed",
  "starting_coins": "300",
  "bank_cap": "150_auto50",
  "bank_tag": "off"
});
export const balancedOptions = Object.freeze({
  ...poweredOptions,
  victory_coins: "20",
  boss_coins: "20",
  boss_mastery: "standard",
  deck_fit_slots: "2_work_standard",
  workshop: "one",
  tag_workshop: "one",
  tag_workshop_service: "varied_mystery_standard",
  relay_coins: "35",
  rival_rematches: "on_elites_standard",
  rival_cards: "3",
  mastery_pace: "steady_paths_standard",
  millennium_starters: "mixed_combos_standard",
  starting_coins: "100",
});

const CUSTOM_OPTIONS_KEY = "powered-runs:custom-options";
const PRESET_SAVE = '[data-mod-do="options-save"][data-mod="powered-runs"]';

function showOptionPresets() {
  if (!document.documentElement) return;
  const mount = () => {
    const manager = document.querySelector(PRESET_SAVE)?.closest(".mod-manager");
    const options = manager?.querySelector(".mod-options");
    if (!options || manager.querySelector("[data-powered-presets]")) return;
    const inputs = [...options.querySelectorAll("[data-mod-option]")];
    const snapshot = () => Object.fromEntries(inputs.map(input => [input.dataset.modOption, input.value]));
    const apply = values => {
      for (const input of inputs) {
        const value = values[input.dataset.modOption];
        if ([...input.options].some(option => option.value === value)) input.value = value;
      }
    };
    const saved = () => {
      try {
        return JSON.parse(localStorage.getItem(CUSTOM_OPTIONS_KEY) || "null");
      } catch {
        return null;
      }
    };
    const remember = values => {
      try {
        localStorage.setItem(CUSTOM_OPTIONS_KEY, JSON.stringify(values));
        return true;
      } catch {
        return false;
      }
    };
    const bar = document.createElement("div");
    bar.className = "mod-actions";
    bar.dataset.poweredPresets = "";
    const status = document.createElement("p");
    status.className = "muted";
    status.setAttribute("aria-live", "polite");
    status.textContent = "Preview a preset, then use Save to apply it.";
    function button(text, action) {
      const item = document.createElement("button");
      item.type = "button";
      item.textContent = text;
      item.addEventListener("click", action);
      bar.append(item);
      return item;
    }
    const preview = values => {
      if (!saved()) {
        if (!remember(snapshot())) {
          status.textContent = "Custom settings could not be saved. The form is unchanged.";
          return;
        }
        custom.disabled = false;
      }
      apply(values);
      status.textContent = "Preset preview. Use Save to apply it.";
    };
    button("Powered", () => preview(poweredOptions));
    button("Balanced", () => preview(balancedOptions));
    const custom = button("Custom", () => {
      const values = saved();
      if (!values) return;
      apply(values);
      status.textContent = "Custom preview. Use Save to apply it.";
    });
    custom.disabled = !saved();
    button("Remember as Custom", () => {
      const stored = remember(snapshot());
      custom.disabled = !stored && !saved();
      status.textContent = stored ? "Current choices remembered as Custom." : "Custom settings could not be saved.";
    });
    options.before(bar, status);
  };
  const observer = new MutationObserver(mount);
  observer.observe(document.documentElement, {childList: true, subtree: true});
  mount();
}

const EVENT = "powered_relay_attack";
const OWN_ATTACK = "powered_relay_own_attack";
const CONTRACT_SUMMON = "powered_contract_normal_summon";
const relayInstalled = Symbol.for("powered-runs.relay-installed");
let relayInstall;

async function gameExports() {
  const entry = Array.from(document.scripts).find(script => script.src &&
    new URL(script.src).pathname.endsWith("/mobile.js"));
  const entryUrl = entry?.src || new URL("mobile.js", document.baseURI).href;
  const source = await (await fetch(entryUrl)).text();
  async function moduleBindings(name) {
    const file = source.match(new RegExp("\\./(client-" + name + "-[A-Za-z0-9_-]+\\.js)"))?.[1];
    if (!file) throw Error("Relay Contracts could not locate the game's " + name + " module.");
    const url = new URL(file, entryUrl).href;
    const [text, module] = await Promise.all([fetch(url).then(response => response.text()), import(url)]);
    const bindings = text.slice(text.lastIndexOf("export{") + 7).split("}")[0];
    return Object.fromEntries(bindings.split(",").map(binding => {
      const [key, alias = key] = binding.trim().split(/\s+as\s+/);
      return [key, module[alias]];
    }));
  }
  return Promise.all([moduleBindings("duel"), moduleBindings("engine")]);
}

export default async function installRelayContracts(api) {
  showOptionPresets();
  showServiceChoices();
  showTabletPreviews(api);
  showStarterPreviews(api);
  continueForgeRewards(api);
  showRunDashboard(api);
  showRewardQueue(api);
  showBank(api);
  showShopUnfusion(api);
  labelRivalRewards();
  showCharacterMastery(api);
  if (api.options?.relay_contract === "off_contracts_off") return;
  relayInstall ??= gameExports()
    .then(([duel, engine]) => wireRelay(duel.MobileDuel, engine.M, engine.L))
    .catch(error => {
      console.warn("Powered Runs: Tag Relay Contracts unavailable on this game build.", error);
    });
  await relayInstall;
}

export function wireRelay(MobileDuel, M, L) {
  const prototype = MobileDuel?.prototype;
  if (typeof prototype?.onMessage !== "function" ||
      !M || !Number.isInteger(L?.MZONE) ||
      !["MOVE", "ATTACK", "SUMMONING", "SUMMONED", "SPSUMMONING", "SPSUMMONED",
        "FLIPSUMMONING", "FLIPSUMMONED"].every(key => Number.isInteger(M[key]))) {
    throw Error("Unsupported Tag duel engine for Relay Contracts.");
  }
  const original = prototype.onMessage;
  if (original[relayInstalled]) return;
  const records = new WeakMap();
  const starts = new Set([M.SUMMONING, M.SPSUMMONING, M.FLIPSUMMONING]);
  const completed = new Set([M.SUMMONED, M.SPSUMMONED, M.FLIPSUMMONED]);
  const slot = card => card?.controller === 0 && card.location === L.MZONE ? card.sequence : null;
  const stateFor = engine => {
    let state = records.get(engine);
    if (!state || state.duel !== engine.presentationKey) {
      state = {duel: engine.presentationKey, pending: new Map(), field: new Map(), directions: new Set(), ownAttacks: new Set(), normalSeats: new Set()};
      records.set(engine, state);
    }
    return state;
  };

  function receiveRelayMessage(message) {
    const seat = this.activeSeats?.[0];
    if ((seat !== 0 && seat !== 1) || this.pvp || !Array.isArray(this.events)) {
      return original.call(this, message);
    }
    const state = stateFor(this);
    const eventStart = this.events.length;
    if (message.type === M.MOVE) {
      const from = slot(message.from), to = slot(message.to);
      if (from !== null) {
        const carried = state.field.get(from);
        const pending = state.pending.get(from);
        state.field.delete(from);
        state.pending.delete(from);
        if (to !== null) {
          state.field.delete(to);
          state.pending.delete(to);
          if (carried) state.field.set(to, carried);
          if (pending) state.pending.set(to, pending);
        }
      } else if (to !== null) {
        state.field.delete(to);
        state.pending.delete(to);
      }
    }
    if (Number.isInteger(M.SWAP) && message.type === M.SWAP) {
      const first = slot(message.card1), second = slot(message.card2);
      // Swap the summon provenance along with same-side monsters. A monster
      // that leaves our control must not credit the new occupant of its zone.
      for (const map of [state.field, state.pending]) {
        const a = map.get(first), b = map.get(second);
        if (first !== null) map.delete(first);
        if (second !== null) map.delete(second);
        if (first !== null && second !== null) {
          if (a) map.set(second, a);
          if (b) map.set(first, b);
        }
      }
    }
    if (Number.isInteger(M.SHUFFLE_SET_CARD) && message.type === M.SHUFFLE_SET_CARD) {
      // Set-card shuffles can hide a monster's identity. Drop ambiguous
      // records rather than credit a handoff to the wrong card.
      for (const card of message.cards || []) {
        for (const location of [card.from, card.to]) {
          const sequence = slot(location);
          if (sequence !== null) {
            state.field.delete(sequence);
            state.pending.delete(sequence);
          }
        }
      }
    }
    if (starts.has(message.type) && message.controller === 0 && Number.isInteger(message.sequence)) {
      state.pending.set(message.sequence, {seat, card: Number(message.code)});
    }
    const result = original.call(this, message);
    if (completed.has(message.type)) {
      const produced = this.events.slice(eventStart).filter(event => event.kind === "summon");
      const summoned = new Set(produced.map(event => Number(event.card)));
      const normal = new Set(produced.filter(event => event.method === "normal").map(event => Number(event.card)));
      for (const [sequence, setup] of state.pending) {
        if (summoned.has(setup.card)) state.field.set(sequence, setup);
        if (normal.has(setup.card) && !state.normalSeats.has(setup.seat)) {
          state.normalSeats.add(setup.seat);
          this.events.push({kind: CONTRACT_SUMMON, seat: setup.seat});
        }
      }
      state.pending.clear();
    }
    if (message.type === M.ATTACK) {
      const attackerSlot = slot(message.card);
      const setup = attackerSlot === null ? null : state.field.get(attackerSlot);
      if (setup && setup.seat !== seat && !state.directions.has(setup.seat)) {
        state.directions.add(setup.seat);
        this.events.push({kind: EVENT, setup_seat: setup.seat, attack_seat: seat, card: setup.card});
      } else if (setup?.seat === seat && !state.ownAttacks.has(seat)) {
        state.ownAttacks.add(seat);
        this.events.push({kind: OWN_ATTACK, attack_seat: seat, card: setup.card});
      }
    }
    return result;
  }
  Object.defineProperty(receiveRelayMessage, relayInstalled, {value: true});
  prototype.onMessage = receiveRelayMessage;
}



function labelRivalRewards() {
  // Rival cards use the game's saved reward-choice UI. Name it when a
  // card is revealed, without changing any of its button actions.
  const observer = new MutationObserver(() => {
    const dialog = document.querySelector("dialog[open]");
    const screen = dialog?.querySelector(".engine-rewards");
    if (!screen) {
      const cardRewards = dialog?.querySelector(".reward-screen");
      if (cardRewards?.querySelector("[data-reward-reroll]") && !cardRewards.querySelector("[data-powered-reward-hint]")) {
        const hint = document.createElement("p");
        hint.className = "muted";
        hint.dataset.poweredRewardHint = "";
        hint.textContent = "With deck fit enabled, paid rerolls favor eligible support when available. Otherwise they use the defeated deck.";
        cardRewards.querySelector(".reward-status")?.before(hint);
      }
      return;
    }
    const names = Array.from(screen.querySelectorAll(".reward-name"), name => name.textContent);
    const forge = names.some(name => name.startsWith("Forge choice ·"));
    if (!forge && !names.some(name => name.startsWith("Rival prize ·"))) return;
    const title = dialog.querySelector("h2");
    if (title && /deck choice/i.test(title.textContent)) title.textContent = forge ? "Choose a fitting card or pass" : "Choose a rival card";
    for (const button of screen.querySelectorAll("[data-reward-view]")) {
      if (button.textContent === "View Deck") button.textContent = "View Card";
    }
    if (forge) {
      for (const label of screen.querySelectorAll(".reward-name")) {
        if (label.textContent !== "Forge choice · Pass") continue;
        const view = label.closest("article")?.querySelector("[data-reward-view]");
        if (view) view.hidden = true;
      }
      if (!screen.querySelector("[data-powered-reward-hint]")) {
        const hint = document.createElement("p");
        hint.className = "muted";
        hint.dataset.poweredRewardHint = "";
        hint.textContent = "Choose one free card for your own collection, or Pass. Your teammate makes a separate choice in Tag.";
        screen.querySelector(".reward-status")?.before(hint);
      }
      for (const button of screen.querySelectorAll("[data-reward-reroll]")) button.hidden = true;
    }
  });
  const modal = document.querySelector("#modal");
  if (modal) observer.observe(modal, {subtree: true, childList: true, characterData: true});
}


function showCharacterMastery(api) {
  const pace = (api.options?.mastery_pace || "generous").split("_paths_")[0];
  const thresholds = { generous: [2, 4, 8], steady: [4, 8, 12] }[pace];
  if (!thresholds) return;
  const relicPerks = !String(api.options?.mastery_relics || "on").startsWith("off");
  const [accountWidth, accountPick] = pace === "steady" ? [2, 5] : [1, 3];
  const milestones = [
    api.options?.mastery_quick_start === "off" ? "Quick Start (off)" : "Quick Start",
    relicPerks ? "Wider relic offer" : "Wider relic offer (off)",
    relicPerks ? "One more regular relic pick" : "Extra relic pick (off)",
  ];
  const app = document.querySelector("#app");
  if (!app) return;
  const refresh = () => {
    const page = app.querySelector(".character-select-page");
    const portrait = page?.querySelector(".portrait.selected[data-character],.portrait.selected[data-tag='character']");
    const hero = page?.querySelector(".char-details .duelist-hero");
    if (!portrait || !hero) return;
    const id = Number(portrait.dataset.character ?? portrait.dataset.id);
    const character = api.content()?.characters?.[id];
    const profile = api.state()?.profile || {};
    const ledger = profile.powered_character_mastery || {};
    const xp = Math.min(12, Object.values(ledger[character?.mod_key || String(id)] || {})
      .reduce((sum, points) => sum + (Number(points) || 0), 0));
    const earned = milestones.filter((_, index) => xp >= thresholds[index]);
    const next = thresholds.findIndex(threshold => xp < threshold);
    const detail = [
      earned.length ? "Unlocked " + earned.join(", ") + "." : "",
      next < 0 ? "Mastery complete." : "Next unlock at " + thresholds[next] + " XP: " + milestones[next] + ".",
    ].filter(Boolean).join(" ");
    const clears = Number(profile.victories) || 0;
    const account = relicPerks
      ? " Account clears " + clears + " · " +
        (clears >= accountWidth ? "+4 regular options" : "+4 regular options at " + accountWidth) +
        " · " + (clears >= accountPick ? "+1 regular pick" : "+1 regular pick at " + accountPick) + "."
      : "";
    const text = "Character mastery · " + xp + " XP. " + detail + account;
    let row = hero.parentElement.querySelector("[data-powered-mastery]");
    if (!row) {
      row = document.createElement("p");
      row.dataset.poweredMastery = "";
      row.style.cssText = "margin:.5rem 0;line-height:1.35;font-size:.9rem";
      hero.after(row);
    }
    if (row.textContent !== text) row.textContent = text;
  };
  new MutationObserver(refresh).observe(app, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
  refresh();
}

const SERVICE_ACTIONS = Object.freeze({
  powered_bargain_blood: "Choose bargain",
  powered_bargain_rival: "Choose bargain",
  powered_corruption_take: "Review Reliquary",
  powered_corruption_purify: "Review purification",
  powered_corruption_approve: "Approve",
  powered_corruption_decline: "Back to rest",
  powered_bank_tag_agree: "Approve deposit",
  powered_bank_tag_25: "Review 25 each",
  powered_bank_tag_50: "Review 50 each",
  powered_bank_withdraw_25: "Withdraw 25",
  powered_bank_withdraw_50: "Withdraw 50",
  powered_bank_withdraw_all: "Withdraw available coins",
  powered_bank_keep: "Keep savings",
  powered_bank_tag_decline: "Keep the coins",
  powered_mystery_safe: "Take safe reward",
  powered_mystery_risk: "Take the risk",
  powered_mystery_alchemist_cash: "Offer materials",
  powered_mystery_accept_risk: "Accept risk",
  powered_mystery_veto_risk: "Take safe reward",
  powered_mystery_accept_cash: "Approve sale",
  powered_mystery_decline_cash: "Decline sale",
  powered_rest_heal: "Heal",
  powered_rest_refit: "Refit deck",
  powered_rest_upgrade: "Review upgrade",
  powered_rest_transform: "Review transform",
  powered_card_work_confirm: "Confirm",
  powered_card_work_cancel: "Cancel",
  powered_card_work_next: "Next card",
  powered_card_work_pass: "Pass",
  powered_path_forge: "Choose Forge",
  powered_path_merchant: "Choose Merchant",
  powered_path_rival: "Choose Rival Hunter",
  powered_starter_baseline: "Preview original",
  powered_starter_reliable: "Preview reliable",
  powered_starter_signature: "Preview signature",
  powered_starter_toolbox: "Preview toolbox",
  powered_starter_supplement: "Preview supplement",
  powered_starter_tactical: "Preview low-curve deck",
  powered_starter_confirm: "Use this deck",
  powered_starter_back: "Back to choices",
  powered_quick_standard: "Use Standard",
  powered_quick_signature: "Use Signature",
  powered_quick_toolbox: "Use Toolbox",
  powered_trial_hold: "Take Hold the Line",
  powered_trial_curve: "Take Low Curve",
  powered_trial_skip: "Play a standard run",
  powered_unfusion_approve: "Approve unfusion",
  powered_unfusion_cancel: "Back to shop",
  powered_tablet_arsenal: "Review fusion",
  powered_tablet_fortune: "Review fusion",
  powered_tablet_oath: "Review fusion",
  powered_tablet_crown: "Review fusion",
  powered_tablet_sanctuary: "Review fusion",
  powered_tablet_eye: "Review fusion",
  powered_tablet_pass: "Leave altar",
  powered_tablet_cancel: "Defer fusion",
  powered_bargain_agree: "Accept bargain",
  powered_bargain_decline: "Decline bargain",
});

function serviceAction(id) {
  if (Object.hasOwn(SERVICE_ACTIONS, id)) return SERVICE_ACTIONS[id];
  if (/^powered_tablet_result_(?:free_[1-6]|fixed_(?:arsenal|fortune|oath|crown|sanctuary|eye))$/.test(id)) {
    return "Review unfusion";
  }
  if (/^powered_tablet_confirm_(?:pair_[0-5][1-6]|bind_[0-6]|arsenal|fortune|oath|crown|sanctuary|eye)$/.test(id)) {
    return "Confirm fusion";
  }
  if (/^powered_tablet_(?:pair_[0-5][1-6]|bind_[0-6])$/.test(id)) return "Review fusion";
  return "";
}

export function bargainSummary(title) {
  const terms = /^Tag curse bargain · \+([\d,]+) team coins · Next duel: (enemy starts with [\d,]+ extra LP|team starts with [\d,]+ fewer LP)(?: · (Host review|Teammate review))?$/.exec(title);
  if (!terms) return null;
  return {
    reward: `+${terms[1]} shared coins`,
    penalty: terms[2].replace(/^./, letter => letter.toUpperCase()) + " next duel",
    status: terms[3] === "Host review" ? "Host review. Accept to send these terms to your teammate."
      : terms[3] === "Teammate review" ? "Host approved. Accept to activate the bargain, or decline to cancel it."
      : "Review the terms for your team.",
  };
}

function showBargainSummary(offer, heading, summary) {
  heading.textContent = "Tag curse bargain";
  const terms = document.createElement("dl");
  terms.style.cssText = "display:grid;grid-template-columns:auto 1fr;gap:.35rem .85rem;margin:.4rem 0 1rem";
  for (const [label, value] of [["Reward", summary.reward], ["Trade-off", summary.penalty]]) {
    const term = document.createElement("dt");
    term.textContent = label;
    term.style.fontWeight = "700";
    const description = document.createElement("dd");
    description.style.margin = "0";
    description.textContent = value;
    terms.append(term, description);
  }
  const status = document.createElement("p");
  status.textContent = summary.status;
  const approval = document.createElement("p");
  approval.textContent = "Both teammates must approve. No coins or penalty until both agree.";
  offer.prepend(terms, status, approval);
}

export function adaptServiceChoices(dialog) {
  const offer = dialog.querySelector(".relic-offer");
  if (!offer || offer.dataset.poweredServiceChoices) return;
  const prompt = offer.querySelector(":scope > p");
  const options = offer.querySelector(":scope > .relic-offer-options");
  const buttons = [...(options?.querySelectorAll('button[data-do="relic-pick"][data-relic]') || [])];
  if (!prompt || !/^Choose \d+ relics? to keep for this run\.$/.test(prompt.textContent.trim()) || !buttons.length) return;
  const unfusion = /^(Unfuse a Tablet relic|Relic fusion service)/.test(dialog.querySelector("h2")?.textContent || "");
  const labels = buttons.map(button => serviceAction(button.dataset.relic) || (unfusion ? "Review materials" : ""));
  if (labels.some(label => !label) || buttons.some(button => button.parentElement.tagName !== "ARTICLE")) return;

  const heading = dialog.querySelector("h2");
  const isBargain = buttons.length === 2 && labels.includes("Accept bargain") && labels.includes("Decline bargain");
  const summary = isBargain && bargainSummary(heading?.textContent.trim());
  if (isBargain && !summary) return;

  offer.dataset.poweredServiceChoices = "true";
  if (buttons.every(button => ["powered_quick_standard", "powered_quick_signature", "powered_quick_toolbox"].includes(button.dataset.relic))) {
    prompt.textContent = "Choose a starting deck style. You can still edit the deck before dueling.";
  } else {
    prompt.remove();
  }
  for (const [index, button] of buttons.entries()) {
    const article = button.parentElement;
    for (const price of article.querySelectorAll(":scope > small")) {
      if (/^Shop price\s+\d/.test(price.textContent.trim())) price.remove();
    }
    button.textContent = labels[index];
    if (summary || (unfusion && buttons.some(choice => choice.dataset.relic === "powered_unfusion_approve"))) {
      for (const child of article.children) {
        if (child !== button) child.hidden = true;
      }
      article.style.minHeight = "0";
    }
  }
  const reroll = offer.querySelector(':scope > footer button[data-do="relic-pick-reroll"]:disabled');
  if (reroll?.parentElement.children.length === 1) reroll.parentElement.remove();
  if (summary) showBargainSummary(offer, heading, summary);
  if (buttons.some(button => button.dataset.relic === "powered_corruption_approve")) {
    const review = document.createElement("p");
    review.textContent = heading?.textContent.endsWith("Host review")
      ? "Approve to send these terms to your teammate."
      : heading?.textContent.endsWith("Teammate review")
        ? "Your teammate approved. Approve to apply the terms to the team."
        : "Confirm to use this rest stop.";
    offer.prepend(review);
    for (const button of buttons) {
      for (const child of button.parentElement.children) {
        if (child !== button) child.style.setProperty("display", "none", "important");
      }
    }
  }
}

function showServiceChoices() {
  if (!document.documentElement) return;
  const refresh = () => document.querySelectorAll("dialog[open]").forEach(adaptServiceChoices);
  new MutationObserver(refresh).observe(document.documentElement, { childList: true, subtree: true });
  refresh();
}

function pendingForgeReceipt(run) {
  const offer = run?.reward_slots;
  const receipt = run?.duel?.id;
  return receipt && offer?.duel === receipt && offer.kind === "deck"
    && offer.pending && (offer.powered_forge_pick || offer.powered_evolution_pick) ? receipt : null;
}

export function forgeReceiptContinuation(dialog, run, handled) {
  if (!pendingForgeReceipt(run)) return null;
  const tally = dialog.querySelector(".reward-tally");
  const next = dialog.querySelector('.reward-tally button[data-do="reward-slots"]');
  if (!tally || !next || next.disabled || handled.has(tally)) return null;
  handled.add(tally);
  tally.hidden = true;
  return next;
}

function continueForgeRewards(api) {
  const handled = new WeakSet();
  let continued = null;
  const refresh = () => {
    const run = api.state?.()?.run;
    const receipt = pendingForgeReceipt(run);
    if (!receipt) {
      continued = null;
      return;
    }
    const dialog = document.querySelector("dialog[open]");
    if (dialog) {
      forgeReceiptContinuation(dialog, run, handled)?.click();
      if (run.reward_slots.powered_evolution_pick) {
        const heading = dialog.querySelector(".reward-screen.engine-rewards") && dialog.querySelector("h2");
        if (heading?.textContent === "Victory deck choice") heading.textContent = "Deck evolution";
      }
      return;
    }
    // The Solo reward-accept handler closes the modal before it redraws the
    // shop. A queued second picker has no automatic shop entry point there.
    const shop = document.querySelector(".page.shop-compact, .page.closed-shop-page");
    const step = receipt + (run.reward_slots.powered_evolution_pick ? ":evolution" : ":forge");
    if (!shop || run.history_mode === "tag" || run.stage !== "shop" || continued === step) return;
    continued = step;
    const open = document.createElement("button");
    open.type = "button";
    open.hidden = true;
    open.dataset.do = "reward-slots";
    shop.append(open);
    open.click();
    open.remove();
  };
  new MutationObserver(refresh).observe(document.documentElement, {
    childList: true, subtree: true, attributes: true, attributeFilter: ["open"],
  });
  refresh();
}

export function openingDeckSummary(run, cards) {
  const active = (run?.selected || []).map(index => cards.get(run.pool?.[index])?.data);
  if (!active.length || active.some(data => !Number.isInteger(data?.type))) return null;
  const main = active.filter(data => !(data.type & (0x40 | 0x2000 | 0x800000 | 0x4000000)));
  const monsters = main.filter(data => data.type & 1);
  if (!main.length || monsters.some(data => !Number.isInteger(data.level))) return null;
  const low = monsters.filter(data => data.level >= 1 && data.level <= 4).length;
  const high = monsters.filter(data => data.level >= 5).length;
  return `${main.length} main cards · ${low} Level 1–4 monsters · ${high} Level 5+ monsters`;
}

export function recapDuelRows(run) {
  const timeline = Array.isArray(run?.timeline) ? run.timeline : [];
  return timeline.filter(row => row && typeof row.won === "boolean" && Number.isInteger(row.duel));
}

export function runDashboard(state, content) {
  const run = state?.run;
  if (!run) return [];
  const team = run.history_mode === "tag";
  const rows = [];
  if (Number.isFinite(run.gold)) rows.push([team ? "Team wallet" : "Wallet", `${run.gold.toLocaleString()} coins`]);
  if (run.powered_path) rows.push(["Your path", `${run.powered_path.key} · rank ${run.powered_path.rank}`]);
  const pieces = new Set((run.artifacts || []).filter(id => Object.hasOwn(MILLENNIUM_PIECES, id)));
  const fusions = run.powered_tablet_results || [];
  if (pieces.size || fusions.length) {
    rows.push([team ? "Team Millennium Tablet" : "Millennium Tablet", `${pieces.size}/7 Pieces · ${fusions.length}/6 fusions`]);
    for (const fusion of fusions) rows.push([fusion.name, fusion.power]);
  }
  if (run.powered_tablet_ui?.role === "host-waiting") {
    rows.push(["Fusion pending", "Waiting for your teammate. The fusion has not been applied."]);
  }
  const expedition = run.powered_expedition;
  if (expedition) {
    const status = expedition.abandoned ? "Abandoned" : expedition.pending ? "Reward pending"
      : expedition.step === 3 ? "Complete"
        : `Step ${expedition.step}/3${expedition.payoff ? ` · ${expedition.payoff === "coins" ? "coin payoff" : "relic payoff"}` : ""}`;
    rows.push([team ? "Team expedition" : "Expedition", status]);
  }
  if (run.powered_duel_contract?.label) {
    const contract = run.powered_duel_contract;
    rows.push(["Optional duel contract", `${contract.label} · +${contract.coins} coins on success`]);
  }
  const account = run.powered_bank_overview || state.profile?.powered_coin_bank;
  if (Number.isFinite(account?.coins)) rows.push(["Your Bank savings", `${account.coins.toLocaleString()} coins`]);
  for (const payout of [run.powered_bank_payout, run.powered_bank_extra_payout]) {
    if (!payout?.rejected && Number.isFinite(payout?.coins) && payout.coins > 0) {
      rows.push([payout.automatic ? "Automatic opening Bank payout" : "Your opening Bank withdrawal",
        `${payout.coins.toLocaleString()} coins`]);
    }
  }
  const saved = run.powered_bank_terminal;
  if (Number.isFinite(saved?.saved)) {
    rows.push([team ? "Your share of leftover team coins" : "Leftover coins before banking", `${saved.share} coins`]);
    rows.push(["Saved in your Bank", `${saved.saved} coins`]);
    if (saved.overflow) rows.push(["Left outside the Bank", `${saved.overflow} coins`]);
    rows.push(["Your next automatic Bank payout", `${saved.next} coins`]);
  }
  if (run.relic_offer?.title) rows.push(["Your pending choice", run.relic_offer.title]);
  if (team && run.powered_teammate_status) rows.push(["Teammate", run.powered_teammate_status]);
  if (Array.isArray(content?.cards) && run.selected?.length) {
    const summary = openingDeckSummary(run, new Map(content.cards.map(card => [Number(card.id), card])));
    if (summary) rows.push(["Your active deck", summary]);
  }
  if (["complete", "gameover"].includes(run.stage)) {
    rows.push(["Run result", run.stage === "complete" ? "Campaign complete" : "Run ended"]);
    const timeline = recapDuelRows(run);
    const won = timeline.length ? timeline.filter(row => row.won).length
      : (run.history || []).filter(result => result.winner === 0).length;
    rows.push(["Duels won", String(won)]);
    const settled = timeline.filter(row => Number.isFinite(row.coins));
    if (settled.length) {
      const coins = settled.reduce((total, row) => total + row.coins, 0);
      rows.push(["Coins in the native duel record", coins.toLocaleString() + " coins"]);
    }
    rows.push(["Monsters upgraded", String(Object.keys(run.powered_card_upgrades || {}).length)]);
    if (Number.isInteger(run.powered_mastery?.xp_gained)) {
      rows.push(["Character mastery gained", `+${run.powered_mastery.xp_gained} XP`]);
    }
    if (run.powered_campaign_trial?.status) rows.push(["Campaign Trial", run.powered_campaign_trial.status]);
  }
  return rows;
}

export function pendingVictoryChoices(run) {
  const steps = [];
  const reward = run?.reward_slots;
  if (reward?.pending && !reward.powered_forge_pick && !reward.powered_evolution_pick) {
    steps.push(reward.kind === "deck" ? "Choose your victory prize" : "Collect your card rewards");
  }
  if (run?.powered_forge_choices?.length || (reward?.pending && reward.powered_forge_pick)) {
    steps.push("Choose a Forge card or pass");
  }
  if (run?.powered_evolution_pending || (reward?.pending && reward.powered_evolution_pick)) {
    steps.push("Choose a deck evolution or pass");
  }
  if (run?.relic_offer?.title) steps.push(run.relic_offer.title);
  return steps;
}

export function ownedEffectRows(run, content) {
  const rows = [];
  for (const id of new Set(run?.artifacts || [])) {
    const info = content?.artifacts?.[id];
    if (typeof info?.[0] === "string" && typeof info?.[2] === "string" && info[2].trim()) {
      rows.push([info[0], info[2]]);
    }
  }
  const ember = run?.powered_ember_reliquary;
  if (ember && Number.isFinite(ember.coins) && Number.isFinite(ember.enemy_lp)) {
    rows.push(["Ember Reliquary", `+${ember.coins} coins per win`
      + (ember.purified ? " · Purified" : ` · Opponent starts with +${ember.enemy_lp.toLocaleString()} LP`)]);
  }
  return rows;
}

function showRewardQueue(api) {
  const refresh = () => {
    const tally = document.querySelector("dialog[open] .reward-tally:not([hidden])");
    if (!tally || tally.querySelector("[data-powered-reward-queue]")) return;
    const steps = pendingVictoryChoices(api.state?.()?.run);
    if (!steps.length) return;
    const section = document.createElement("section");
    section.dataset.poweredRewardQueue = "";
    const heading = document.createElement("h3");
    heading.textContent = "Your next choices";
    const list = document.createElement("ol");
    for (const step of steps) {
      const item = document.createElement("li");
      item.textContent = step;
      list.append(item);
    }
    section.append(heading, list);
    tally.querySelector('button[data-do="reward-slots"]')?.before(section);
  };
  new MutationObserver(refresh).observe(document.documentElement, {
    childList:true, subtree:true, attributes:true, attributeFilter:["open"],
  });
  refresh();
}

function showRunDashboard(api) {
  const refresh = () => {
    const run = api.state?.()?.run;
    const ending = ["complete", "gameover"].includes(run?.stage);
    const anchor = document.querySelector(ending ? ".run-end[data-run-outcome], .tag-run-card" :
      '.shop-layout, .tag-shop-turn, button[data-tag="shop-lock"][data-intent="next"], .closed-shop-page .shop-next, .page .routes');
    if (!anchor || anchor.parentElement.querySelector(":scope > [data-powered-run-dashboard]")) return;
    if (!run) return;
    const launch = document.createElement("button");
    launch.type = "button";
    launch.dataset.poweredRunDashboard = "";
    launch.textContent = ending ? "Run recap" : "Run overview";
    launch.addEventListener("click", () => {
      if (document.querySelector("dialog[open]")) return;
      const panel = document.createElement("dialog");
      panel.style.cssText = "width:min(36rem,90vw);max-height:82vh;overflow:auto;border:1px solid #576574;border-radius:.8rem;padding:1rem;background:#172631;color:#edf1f4;box-shadow:0 1rem 4rem #0009";
      panel.setAttribute("aria-labelledby", "powered-run-dashboard-heading");
      const heading = document.createElement("h2");
      heading.id = "powered-run-dashboard-heading";
      heading.textContent = launch.textContent;
      const close = document.createElement("button");
      close.type = "button";
      close.textContent = "Close overview";
      close.addEventListener("click", () => panel.close());
      const list = document.createElement("dl");
      list.style.cssText = "display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr));gap:.55rem;margin:.8rem 0";
      const state = api.state?.(), content = api.content?.();
      for (const [label, value] of runDashboard(state, content)) {
        const card = document.createElement("div");
        card.style.cssText = "padding:.65rem .8rem;border:1px solid #486071;border-radius:.55rem;background:#203542;min-width:0";
        const term = document.createElement("dt");
        term.style.cssText = "color:#b8ccd5;font-size:.86em;font-weight:600";
        const detail = document.createElement("dd");
        detail.style.cssText = "margin:.3rem 0 0;overflow-wrap:anywhere";
        if (/wallet|savings|Mastery|Tablet/i.test(label)) detail.style.fontWeight = "700";
        term.textContent = label;
        detail.textContent = value;
        card.append(term, detail);
        list.append(card);
      }
      panel.append(heading, list);
      const timeline = ending ? recapDuelRows(state?.run).slice(-6) : [];
      if (timeline.length) {
        const recent = document.createElement("details");
        recent.style.cssText = "margin:.7rem 0;padding:.65rem .8rem;border:1px solid #486071;border-radius:.55rem";
        const name = document.createElement("summary");
        name.textContent = "Recent duels";
        const history = document.createElement("ol");
        for (const row of timeline) {
          const item = document.createElement("li");
          const loop = row.loop > 1 ? "Loop " + row.loop + " · " : "";
          const coins = Number.isFinite(row.coins) ? " · " + row.coins.toLocaleString() + " recorded coins" : "";
          item.textContent = loop + "Duel " + row.duel + (row.won ? " · Win" : " · Loss") + coins;
          history.append(item);
        }
        recent.append(name, history);
        panel.append(recent);
      }
      const effects = ownedEffectRows(state?.run, content);
      if (effects.length) {
        const group = document.createElement("details");
        group.style.cssText = "margin:.7rem 0;padding:.7rem .85rem;border:1px solid #486071;border-radius:.55rem";
        const label = document.createElement("summary");
        label.textContent = `Owned relic effects · ${effects.length}`;
        const rows = document.createElement("dl");
        rows.style.cssText = "display:grid;gap:.3rem;margin:.65rem 0 0";
        for (const [name, effect] of effects) {
          const term = document.createElement("dt");
          term.textContent = name;
          term.style.fontWeight = "700";
          const detail = document.createElement("dd");
          detail.style.cssText = "margin:0 0 .45rem;color:#d4e0e6;white-space:pre-line";
          detail.textContent = effect;
          rows.append(term, detail);
        }
        group.append(label, rows);
        panel.append(group);
      }
      panel.append(close);
      panel.addEventListener("close", () => {
        panel.remove();
        if (launch.isConnected) launch.focus();
      }, {once:true});
      document.body.append(panel);
      panel.showModal();
      close.focus();
    });
    anchor.before(launch);
  };
  new MutationObserver(refresh).observe(document.documentElement, {childList:true, subtree:true});
  refresh();
}

function showBank(api) {
  let saved = "";
  let pending = false;
  const refresh = () => {
    const state = api.state?.();
    const run = state?.run;
    const profile = state?.profile;
    const owner = profile?.powered_bank_account_id;
    const ledger = profile?.powered_coin_bank;
    if (!pending && run?.history_mode === "tag" && owner && ledger && api.command) {
      const receipt = JSON.stringify([owner, ledger]);
      if (receipt !== saved) {
        pending = true;
        Promise.resolve(api.command("mod:powered-runs:bank-sync", {
          powered_bank_account_id: owner, powered_coin_bank: ledger,
        })).then(result => { if (result?.saved) saved = receipt; }, () => {}).finally(() => { pending = false; });
      }
    }
    const anchor = document.querySelector('.tag-shop-turn, [data-mod-menu-button="powered-runs:bank"], [data-mod-menu-button="bank"]');
    const layout = document.querySelector(".shop-layout");
    const stock = layout?.querySelector(".shop-stock, .packs");
    const existing = document.querySelector("[data-powered-bank-shop]");
    const bank = run?.powered_bank_shop;
    if (!anchor || !stock || !bank) {
      existing?.remove();
      return;
    }
    const signature = JSON.stringify(bank);
    if (existing?.dataset.poweredBankShop === signature && existing.parentElement === stock) return;
    existing?.remove();
    const entry = document.createElement("section");
    entry.dataset.poweredBankShop = signature;
    entry.style.cssText = "box-sizing:border-box;grid-column:1 / -1;align-self:start;max-width:100%;padding:.6rem .8rem;margin:.35rem;border:1px solid #586d75;border-radius:.5rem;background:#173342;line-height:1.35;overflow-wrap:anywhere";
    const title = document.createElement("strong");
    title.textContent = `Bank · ${bank.coins} / ${bank.capacity} coins saved`;
    const note = document.createElement("div");
    const payout = !bank.capacity ? "" : bank.autoSave && bank.autoLimit
      ? ` Up to ${bank.autoLimit} coins pay out at opening. Withdraw more there or keep your savings.`
      : bank.manual ? " Choose a withdrawal when your next run starts."
      : " Savings pay out when your next run starts.";
    const terminal = bank.autoSave ? (run.history_mode === "tag"
      ? " Leftover team coins are split evenly at run end, with an odd coin going to the host. Each Bank cap applies."
      : " Leftover coins are saved at the end of the run, up to your cap.") : "";
    note.textContent = `${bank.reason}${terminal}${payout}${bank.interest ? ` Your Merchant interest is up to ${bank.interest} coins.` : ""}`;
    entry.append(title, note);
    if (bank.canOpen) {
      const open = document.createElement("button");
      open.type = "button";
      open.dataset.do = "relic-pick";
      open.dataset.relic = "powered_bank_shop_open";
      open.textContent = "Review Bank deposit";
      entry.append(open);
    }
    const heading = stock.querySelector(":scope > h3");
    if (heading) heading.after(entry);
    else stock.prepend(entry);
  };
  new MutationObserver(refresh).observe(document.documentElement, {childList:true, subtree:true});
  refresh();
}

function showShopUnfusion(api) {
  let shown = null;
  const refresh = () => {
    const run = api.state?.()?.run;
    const row = document.querySelector('.shop-layout, .tag-shop-turn, button[data-tag="shop-lock"][data-intent="next"]');
    const existing = document.querySelector("[data-powered-unfusion-shop]");
    const offer = run?.relic_offer;
    const reviewing = /^(Unfuse a Tablet relic|Relic fusion service)/.test(offer?.title || "");
    const review = run?.powered_unfusion_proposal?.entry;
    const modal = document.querySelector("dialog[open]");
    const body = modal?.querySelector(".relic-offer");
    if (reviewing && review && body?.querySelector('[data-relic="powered_unfusion_approve"]')
        && !body.querySelector("[data-powered-unfusion-review]")) {
      const terms = document.createElement("section");
      terms.dataset.poweredUnfusionReview = "";
      terms.style.cssText = "padding:.75rem;margin:.5rem 0;background:#173342;border:1px solid #586d75;border-radius:.5rem";
      terms.append(tabletFlow(api, review, review.id, review.operation !== "refuse"));
      const detail = document.createElement("p");
      detail.textContent = review.kind === "native"
        ? (review.operation === "refuse" ? "Recombine the recorded parts. This grants no repeat fusion reward."
          : "Return the recorded parts. Automatic re-fusion waits for your approval.")
        : "Release the binding. Your current Millennium Pieces stay in your inventory.";
      const cost = document.createElement("strong");
      cost.textContent = "No coin cost";
      if (review.power) {
        const power = document.createElement("p");
        power.textContent = "Power removed · " + review.power;
        terms.append(power);
      }
      const heading = modal.querySelector("h2");
      if (heading) heading.textContent = (review.operation === "refuse" ? "Re-fuse " : "Unfuse ") + review.name;
      const consent = document.createElement("p");
      consent.textContent = run.history_mode === "tag"
        ? (run.powered_unfusion_host ? "Approve to send these terms to your teammate."
          : "Your teammate approved. Confirm to apply the change for the team.")
        : "Confirm to apply this shop change.";
      terms.append(detail, consent, cost);
      body.prepend(terms);
    }
    if (!reviewing) shown = null;
    if (row && reviewing && run.history_mode !== "tag" && !document.querySelector("dialog[open]")
        && shown !== offer.title) {
      shown = offer.title;
      const resume = document.createElement("button");
      resume.type = "button";
      resume.hidden = true;
      resume.dataset.do = "shop";
      row.before(resume);
      resume.click();
      resume.remove();
    }
    const visit = run?.powered_unfusion_visit;
    const used = visit?.[0] === (run?.loop || 0) && visit?.[1] === run?.round;
    const eligible = run?.powered_tablet_results?.length || run?.powered_unfusion_native?.length;
    const visible = row && run?.stage === "shop" && (eligible || run.powered_unfusion_unsupported)
      && (run.history_mode !== "tag" || run.powered_unfusion_host)
      && !used && !reviewing && !run.powered_unfusion_proposal;
    if (!visible) {
      existing?.remove();
      return;
    }
    if (existing?.dataset.available === String(Boolean(eligible))) return;
    existing?.remove();
    if (!eligible) {
      const notice = document.createElement("small");
      notice.dataset.poweredUnfusionShop = "";
      notice.dataset.available = "false";
      notice.textContent = "Unfusion unavailable · The shop needs a recorded, reversible set of materials.";
      row.before(notice);
      return;
    }
    const open = document.createElement("button");
    open.type = "button";
    open.dataset.poweredUnfusionShop = "";
    open.dataset.available = "true";
    open.dataset.do = "relic-pick";
    open.dataset.relic = "powered_unfusion_open";
    open.textContent = run.powered_unfusion_native?.some(entry => entry.operation === "refuse")
      ? "Unfuse or re-fuse relic" : "Unfuse relic";
    open.title = "Review recorded fusion materials";
    row.before(open);
  };
  new MutationObserver(refresh).observe(document.documentElement, {childList:true, subtree:true});
  refresh();
}

const MILLENNIUM_PIECES = Object.freeze({
  powered_millennium_puzzle: {name:"Puzzle", index:0, fixed:"Arsenal Seal", mate:"Rod", effect:"+28 coins on each win", passive:"Rod · Pharaoh’s Arsenal"},
  powered_millennium_rod: {name:"Rod", index:1, fixed:"Arsenal Seal", mate:"Puzzle", effect:"+28 coins on each win", passive:"Puzzle · Pharaoh’s Arsenal"},
  powered_millennium_necklace: {name:"Necklace", index:2, fixed:"Fortune Seal", mate:"Ring", effect:"heal up to 510 LP on each win", passive:"Ring · Royal Fortune, or Eye · Seer’s Insight"},
  powered_millennium_ring: {name:"Ring", index:3, fixed:"Fortune Seal", mate:"Necklace", effect:"heal up to 510 LP on each win", passive:"Necklace · Royal Fortune"},
  powered_millennium_scales: {name:"Scales", index:4, fixed:"Guardian Seal", mate:"Key", effect:"+1 lead opening card", passive:"Key · Guardian’s Oath"},
  powered_millennium_key: {name:"Key", index:5, fixed:"Guardian Seal", mate:"Scales", effect:"+1 lead opening card", passive:"Scales · Guardian’s Oath"},
  eye: {name:"Eye", index:6, fixed:"Millennium Tablet Ascendant", effect:"+1 lead opening card, up to 900 starting LP and up to 700 less enemy starting LP", passive:"Necklace · Seer’s Insight"},
});

const TABLET_FREE_EFFECTS = [
  "Duelist’s Tribute · extra coins on each win",
  "Guardian’s Renewal · recover LP on each win",
  "Seer’s Opening · +1 lead opening card",
  "Judgment Seal · reduce enemy starting LP",
  "Royal Recovery · extra healing on boss wins",
  "Millennium Tablet Ascendant · extra card and a starting LP advantage",
];

export function tabletPreview(id, run, setting) {
  if (!Object.hasOwn(MILLENNIUM_PIECES, id)) return null;
  const piece = MILLENNIUM_PIECES[id];
  const state = run?.powered_millennium_tablet;
  const mode = ["fixed", "freeform"].includes(state?.mode) ? state.mode
    : typeof setting === "string" ? setting.endsWith("_fusion_fixed") ? "fixed" : "freeform" : "";
  const owns = Array.isArray(run?.artifacts)
    ? Object.keys(MILLENNIUM_PIECES).filter(key => run.artifacts.includes(key)) : null;
  const steps = Array.isArray(state?.steps) ? state.steps : [];
  const bound = new Set(steps.flatMap(step => step.pieces || []));
  const progress = owns && `${owns.length}/7 owned · ${steps.length}/6 fusions`;
  let recipe;
  if (steps.length === 6) {
    recipe = "Ascendant is active. The original Item powers still apply.";
  } else if (mode === "fixed" || !mode) {
    if (piece.mate) {
      const partner = Object.keys(MILLENNIUM_PIECES).find(key => MILLENNIUM_PIECES[key].name === piece.mate);
      const status = owns ? ` (${owns.includes(partner) ? "owned" : "missing"})` : "";
      recipe = `${piece.name} + ${piece.mate}${status} → ${piece.fixed} · ${piece.effect}.`;
    } else {
      const sanctuary = steps.some(step => step.recipe === "powered_tablet_sanctuary");
      const status = owns ? ` (${sanctuary ? "built" : "needs Arsenal, Fortune and Guardian seals"})` : "";
      recipe = `Eye + Sanctuary Tablet${status} → ${piece.fixed} · ${piece.effect}.`;
    }
    if (!mode) recipe = "Fixed recipe: " + recipe + " Freeform can use any two distinct owned Items.";
  } else {
    const others = (owns || []).filter(key => key !== id).map(key => MILLENNIUM_PIECES[key].name);
    const action = steps.length ? "Bind this Item once owned"
      : others.length ? `Pair with ${others.join(" or ")} once this Item is owned`
      : "Pair with a different owned Item to start";
    recipe = `${action}. Next power: ${TABLET_FREE_EFFECTS[steps.length]}.`;
  }
  if (steps.length < 6 && bound.has(piece.index)) recipe = mode === "freeform"
    ? "Already bound. Next unbound Item: " + TABLET_FREE_EFFECTS[steps.length] + "."
    : "Already bound. " + recipe;
  const passiveOff = typeof setting === "string" && setting.includes("_combos_off");
  return {
    title: "Tablet material" + (mode ? ` · ${mode === "fixed" ? "Fixed" : "Freeform"}` : ""),
    progress,
    recipe,
    passive: passiveOff ? "Automatic pair combos are off." : "Automatic pair: " + piece.passive,
    location: "Fuse at a later shop altar. Picking this Item keeps its own power.",
  };
}

export function decorateTabletPreview(target, id, run, setting) {
  const old = target.querySelector(":scope > [data-powered-tablet-preview]");
  const preview = tabletPreview(id, run, setting);
  if (!preview) {
    old?.remove();
    return;
  }
  const signature = JSON.stringify(preview);
  if (old?.dataset.poweredTabletPreview === signature) return;
  const info = old || target.ownerDocument.createElement("aside");
  info.dataset.poweredTabletPreview = signature;
  info.style.cssText = "border-left:2px solid #d7b16a;padding:.35em .5em;margin:.45em 0;color:inherit;text-align:left;font-size:.86em;line-height:1.35";
  const nodes = [];
  for (const [index,text] of [preview.title, preview.progress, preview.recipe, preview.passive, preview.location].entries()) {
    if (!text) continue;
    const node = target.ownerDocument.createElement(index === 0 ? "strong" : "span");
    node.textContent = text;
    node.style.display = "block";
    if (index === 0) node.style.color = "#f0cf8c";
    nodes.push(node);
  }
  info.replaceChildren(...nodes);
  if (!old) target.append(info);
}

function showTabletPreviews(api) {
  if (!document.documentElement) return;
  const refresh = () => {
    const run = api.state?.()?.run;
    const setting = api.options?.millennium_starters;
    mountTabletAltar(api,run);
    mountOwnedTablet(api,run);
    for (const article of document.querySelectorAll("dialog[open] .relic-offer-options > article")) {
      const choice = article.querySelector('button[data-do="relic-pick"][data-relic]');
      decorateTabletPreview(article, choice?.dataset.relic, run, setting);
    }
    for (const detail of document.querySelectorAll("dialog[open] .relic-ledger-detail [data-relic-card]")) {
      if (Object.hasOwn(MILLENNIUM_PIECES,detail.dataset.relicCard)) {
        decorateTabletPreview(detail,detail.dataset.relicCard,run,setting);
      }
    }
    for (const button of document.querySelectorAll("dialog[open] .owned-relic-icons button[data-relic]")) {
      const preview = tabletPreview(button.dataset.relic,run,setting);
      if (preview) button.title = preview.title + " · " + preview.recipe;
    }
    const chip = document.querySelector(".route-relic-chip[data-relic]:hover, .run-relic[data-relic]:hover, .route-relic-chip[data-relic]:focus-visible, .run-relic[data-relic]:focus-visible");
    const id = chip?.dataset.relic;
    const nativeName = api.content?.()?.artifacts?.[id]?.[0];
    for (const tip of document.querySelectorAll(".route-relic-hover[role=tooltip]:not(.route-pack-hover)")) {
      const detail = tip.querySelector(".route-relic-detail");
      const heading = Array.from(tip.querySelector("h3")?.childNodes || [])
        .filter(node => !node.matches?.("[data-relic-atlas-tooltip-source]"))
        .map(node => node.textContent).join("").trim();
      if (detail) decorateTabletPreview(detail, !tip.hidden && nativeName === heading ? id : null, run, setting);
    }
  };
  new MutationObserver(refresh).observe(document.documentElement, {
    childList: true, subtree: true, attributes: true, attributeFilter: ["open", "data-relic", "hidden"],
  });
  refresh();
}

const STARTER_TITLES = {
  powered_starter_baseline: "Original deck",
  powered_starter_reliable: "Reliable opening",
  powered_starter_signature: "Signature support",
  powered_starter_toolbox: "Toolbox opening",
  powered_starter_supplement: "Starter pack supplement",
  powered_starter_tactical: "Low-curve opening",
};

function starterText(summary) {
  const main = summary.monsters + summary.spells + summary.traps;
  return `${main} main · ${summary.monsters} monsters · ${summary.spells} spells · ${summary.traps} traps`
    + (summary.extra ? ` · ${summary.extra} extra` : "");
}

export function starterDisplay(run, cards) {
  const preview = run?.powered_starter_deck?.preview;
  if (!preview) return null;
  if (preview.display) return preview.display;
  // A saved preview from 0.23/0.24 already contains the authoritative indices.
  // Translate those indices to display data without reranking or editing them.
  if (!Array.isArray(run.pool) || !Array.isArray(preview.plan?.selected)) return null;
  const pool = preview.plan.card == null ? run.pool : [...run.pool, preview.plan.card];
  const collect = (indices, source) => indices.map(index => source[index]).filter(Number.isSafeInteger);
  const before = collect(run.selected || [], run.pool), after = collect(preview.plan.selected, pool);
  if (after.length !== preview.plan.selected.length || after.some(id => !cards.has(id))) return null;
  const subtract = (lhs, rhs) => {
    const remaining = new Map();
    for (const id of rhs) remaining.set(id, (remaining.get(id) || 0) + 1);
    return lhs.filter(id => {
      const count = remaining.get(id) || 0;
      if (count) remaining.set(id, count - 1);
      return !count;
    });
  };
  const type = id => Number(cards.get(id)?.data?.type) || 0;
  const extra = id => Boolean(type(id) & (0x40 | 0x2000 | 0x800000 | 0x4000000));
  const main = after.filter(id => !extra(id));
  const retained = new Set([...(run.guaranteed || []), ...(run.golden_cards || []), run.golden_card]);
  return {
    monsters: main.filter(id => type(id) & 1).length,
    spells: main.filter(id => type(id) & 2).length,
    traps: main.filter(id => type(id) & 4).length,
    extra: after.length - main.length,
    before_main: before.filter(id => !extra(id)).length,
    added: subtract(after, before),
    removed: subtract(before, after),
    retained: [...new Set(after.filter(id => retained.has(id) && before.includes(id)))],
    supplement: preview.plan.card,
  };
}

function starterCard(api, cards, id, count) {
  const item = document.createElement("button");
  item.type = "button";
  item.dataset.inspect = String(id);
  const card = cards.get(id);
  const img = document.createElement("img");
  img.width = 27;
  img.height = 39;
  img.loading = "lazy";
  img.alt = "";
  if (Number.isSafeInteger(id)) {
    const file = `assets/cards-thumb/${id}.jpg`;
    img.src = api.asset?.(file) || file;
  }
  img.addEventListener("error", () => img.remove(), {once:true});
  const name = document.createElement("span");
  name.textContent = (card?.name || String(id)) + (count > 1 ? ` ×${count}` : "");
  item.append(img, name);
  item.style.cssText = "display:inline-flex;align-items:center;gap:.35em;text-align:left;padding:.2em .45em;min-width:0;white-space:normal";
  return item;
}

function starterSection(api, cards, label, ids, color) {
  if (!ids.length) return null;
  const group = document.createElement("section");
  const name = document.createElement("strong");
  name.textContent = label;
  if (color) name.style.color = color;
  const row = document.createElement("div");
  row.style.cssText = "display:flex;flex-wrap:wrap;gap:.3rem;margin:.2rem 0 .5rem";
  const counts = new Map();
  for (const id of ids) counts.set(id, (counts.get(id) || 0) + 1);
  for (const [id, count] of counts) row.append(starterCard(api, cards, id, count));
  group.append(name, row);
  return group;
}

function renderStarterPreview(api, modal, offer, run, button) {
  const cards = new Map((api.content?.()?.cards || []).map(card => [Number(card.id), card]));
  const summary = starterDisplay(run, cards);
  if (!summary) return;
  const previous = offer.querySelector(":scope > [data-powered-starter-view]");
  const signature = JSON.stringify([run.powered_starter_deck.preview.style, summary]);
  if (previous?.dataset.poweredStarterView === signature) return;
  const heading = modal.querySelector("h2");
  const title = STARTER_TITLES[run.powered_starter_deck.preview.style];
  if (heading && title && heading.textContent !== title) heading.textContent = title;
  const panel = previous || document.createElement("div");
  panel.dataset.poweredStarterView = signature;
  panel.style.cssText = "text-align:left;max-height: min(52vh,25rem);overflow:auto;padding:.55em";
  const totals = document.createElement("p");
  totals.textContent = starterText(summary);
  const context = document.createElement("p");
  const main = summary.monsters + summary.spells + summary.traps;
  context.textContent = summary.before_main < main
    ? `Fill your starting deck from ${summary.before_main} to ${main} main cards. Existing pool cards stay in your collection.`
    : "Selected cards move in or out of your deck. Existing pool cards stay in your collection.";
  const supplemental = summary.supplement == null ? [] : [summary.supplement];
  const added = summary.added.slice();
  if (supplemental.length && added.includes(supplemental[0])) added.splice(added.indexOf(supplemental[0]),1);
  const sections = [
    starterSection(api, cards, "One new common added to your collection", supplemental, "#f0cf8c"),
    starterSection(api, cards, "Add from your existing pool", added, "#ace2bb"),
    starterSection(api, cards, "Remove from the deck", summary.removed, "#efb0a1"),
    starterSection(api, cards, "Signature and protected cards kept in the deck", summary.retained),
  ].filter(Boolean);
  if (!summary.added.length && !summary.removed.length) {
    context.textContent = "Keep the current deck. No cards are added or removed.";
  }
  panel.replaceChildren(totals, context, ...sections);
  if (!previous) offer.prepend(panel);
  for (const target of [button, offer.querySelector('button[data-relic="powered_starter_back"]')]) {
    if (!target) continue;
    for (const child of target.parentElement.children) {
      if (child !== target) child.style.setProperty("display", "none", "important");
    }
    if (target !== button) target.classList.remove("main-action");
  }
}

function showStarterPreviews(api) {
  if (!document.documentElement) return;
  const refresh = () => {
    const run = api.state?.()?.run;
    const state = run?.powered_starter_deck;
    if (!state) return;
    for (const modal of document.querySelectorAll("dialog[open]")) {
      const offer = modal.querySelector(".relic-offer");
      if (!offer) continue;
      const confirm = offer.querySelector('button[data-relic="powered_starter_confirm"]');
      if (confirm && state.preview && offer.querySelector('button[data-relic="powered_starter_back"]')) {
        renderStarterPreview(api, modal, offer, run, confirm);
      } else if (state.summaries) {
        for (const [key, summary] of Object.entries(state.summaries)) {
          if (!Object.hasOwn(STARTER_TITLES, key)) continue;
          const button = offer.querySelector(`button[data-relic="${key}"]`);
          if (!button || button.parentElement.querySelector("[data-powered-starter-style]")) continue;
          const row = document.createElement("p");
          row.dataset.poweredStarterStyle = "";
          row.textContent = starterText(summary) + (summary.supplement == null ? "" : " · Includes one new common");
          button.before(row);
        }
      }
    }
  };
  new MutationObserver(refresh).observe(document.documentElement, { childList:true, subtree:true, attributes:true, attributeFilter:["open"] });
  refresh();
}

function tabletIcon(api, id, kind, name) {
  const icon = document.createElement("span");
  icon.style.cssText = "display:inline-grid;place-items:center;width:2.3em;height:2.3em;border-radius:.4em;background:#173342;color:#ffda91";
  icon.textContent = kind === "seal" ? "◆" : name[0];
  const art = api.content?.()?.artifactInfo?.[id]?.art;
  if (art) {
    const file = "assets/relics/" + (/.(png|svg|jpe?g|webp|gif)$/i.test(art) ? encodeURIComponent(art) : art + ".jpg");
    const img = document.createElement("img");
    img.alt = "";
    img.style.cssText = "width:100%;height:100%;object-fit:contain";
    img.addEventListener("load", () => icon.replaceChildren(img), {once:true});
    img.src = api.asset?.(file) || file;
  }
  return icon;
}

function tabletFlow(api, recipe, resultId, reverse = false) {
  const flow = document.createElement("div");
  flow.style.cssText = "display:flex;align-items:center;gap:.45em;flex-wrap:wrap;margin:.35em 0";
  const card = (id, kind, name) => {
    const tile = document.createElement("span");
    tile.style.cssText = "display:inline-grid;justify-items:center;text-align:center;max-width:9em;gap:.2em";
    tile.append(tabletIcon(api,id,kind,name), name);
    return tile;
  };
  if (reverse) flow.append(card(resultId || recipe.id, "seal", recipe.name), " → ");
  for (const [index, input] of recipe.inputs.entries()) {
    if (index) flow.append(" + ");
    flow.append(card(input.id, input.kind, input.name));
  }
  if (!reverse) flow.append(" → ", card(resultId || recipe.id, "seal", recipe.name));
  return flow;
}

function tabletPanel(api, recipe, role, id) {
  const box = document.createElement("section");
  const heading = document.createElement("strong");
  heading.textContent = `Stage ${recipe.stage}/6 · ${recipe.name}`;
  const power = document.createElement("p");
  power.textContent = "New permanent power · " + recipe.power;
  const retained = document.createElement("p");
  retained.textContent = "No coin cost. Keep all original Items and their abilities."
    + (recipe.retained.length ? " Earlier powers stay active: " + recipe.retained.join(", ") + "." : "");
  box.append(heading, tabletFlow(api, recipe, id), power, retained);
  const next = {
    "host-waiting": "Waiting for your Tag teammate to accept or defer. No fusion has been applied yet.",
    "guest-review": "The host chose these terms. Confirm to complete the fusion for the team, or defer to keep things as they are.",
    "solo-review": "Confirm to bind these materials, or defer until a later shop.",
    "owned": "Owned fused relic · effects come from the Tablet.",
  }[role];
  if (next) {
    const status = document.createElement("p");
    status.textContent = next;
    box.append(status);
  }
  box.style.cssText = "padding:.55em .7em;margin:.4em 0;border-left:2px solid #d7b16a;background:#173342;border-radius:.35em;text-align:left";
  return box;
}

function mountTabletAltar(api, run) {
  const state = run?.powered_tablet_ui;
  const waiting = document.querySelector("[data-powered-tablet-await]");
  if (!state || state.role !== "host-waiting") waiting?.remove();
  if (!state) return;
  if (state.role === "host-waiting") {
    const dialog = document.querySelector("dialog[open]");
    const shop = (dialog ?? document).querySelector(".shop-layout");
    const anchor = dialog ?? document.querySelector("#app") ?? document.body;
    const signature = JSON.stringify(state.proposal);
    if (anchor && state.proposal && waiting?.dataset.poweredTabletAwait !== signature) {
      waiting?.remove();
      const summary = tabletPanel(api,state.proposal,state.role);
      summary.dataset.poweredTabletAwait = signature;
      summary.setAttribute("role","status");
      if (shop) shop.before(summary);
      else anchor.prepend(summary);
    }
  }
  for (const offer of document.querySelectorAll("dialog[open] .relic-offer")) {
    if (state.phase === "recipes" && state.recipes) {
      for (const button of offer.querySelectorAll('button[data-do="relic-pick"][data-relic]')) {
        const key = button.dataset.relic;
        if (!Object.hasOwn(state.recipes,key) || button.parentElement.querySelector("[data-powered-tablet-recipe]")) continue;
        const recipe = state.recipes[key];
        const row = tabletFlow(api,recipe);
        row.dataset.poweredTabletRecipe = "";
        const label = document.createElement("small");
        label.textContent = `Stage ${recipe.stage}/6 · ${recipe.power}`;
        for (const node of button.parentElement.children) {
          if (node !== button) node.style.setProperty("display","none","important");
        }
        button.before(row,label);
      }
    } else if (state.role !== "host-waiting" && state.proposal) {
      const accept = offer.querySelector('button[data-relic^="powered_tablet_confirm_"]');
      const defer = offer.querySelector('button[data-relic="powered_tablet_cancel"]');
      if (!accept || !defer || offer.querySelector("[data-powered-tablet-confirmation]")) continue;
      if (accept.dataset.relic !== state.proposal.recipe.replace("powered_tablet_","powered_tablet_confirm_")) continue;
      const heading = offer.closest("dialog")?.querySelector("h2");
      if (heading) heading.textContent = "Review Millennium fusion";
      const panel = tabletPanel(api,state.proposal,state.role || "solo-review");
      panel.dataset.poweredTabletConfirmation = "";
      for (const action of [accept,defer]) {
        for (const child of action.parentElement.children) {
          if (child !== action) child.style.setProperty("display","none","important");
        }
      }
      defer.classList.remove("main-action");
      offer.prepend(panel);
    }
  }
}

function mountOwnedTablet(api, run) {
  const results = Array.isArray(run?.powered_tablet_results) ? [...run.powered_tablet_results] : [];
  const reliquary = run?.powered_ember_reliquary;
  if (reliquary) {
    const status = reliquary.purified ? "Purified"
      : reliquary.qualified ? "Purification available at the next rest stop"
        : "Win while cursed with at least 4,000 LP to unlock purification at rest";
    const drawback = reliquary.purified ? "" : ` · Enemies start with +${reliquary.enemy_lp.toLocaleString()} LP`;
    results.push({
      id: "powered_ember_reliquary_owned", name: "Ember Reliquary", kind: "reliquary",
      power: `+${reliquary.coins} coins after each win${drawback}`, status,
    });
  }
  for (const ledger of document.querySelectorAll("dialog[open] .relic-ledger")) {
    const grid = ledger.querySelector(".relic-icon-grid");
    const details = ledger.querySelector(".relic-ledger-detail");
    const title = ledger.closest("dialog")?.querySelector("h2")?.textContent || "";
    const own = /^Relics$|^Run relics$/i.test(title.trim())
      || ledger.querySelector(":scope > p")?.textContent.startsWith("Permanent run relics");
    if (!grid || !details || !own) continue;
    const sig = JSON.stringify(results);
    if (ledger.dataset.poweredTabletLedger === sig) continue;
    ledger.dataset.poweredTabletLedger = sig;
    ledger.querySelectorAll("[data-powered-tablet-owned]").forEach(node => node.remove());
    if (!results.length) continue;
    let section = "";
    for (const entry of results) {
      const label = entry.kind === "reliquary" ? "Ember Reliquary" : "Millennium Tablet fusions";
      if (section !== label) {
        section = label;
        const group = document.createElement("h4");
        group.className = "relic-grid-label";
        group.dataset.poweredTabletOwned = "";
        group.textContent = section;
        grid.append(group);
      }
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.relicPick = entry.id;
      button.dataset.poweredTabletOwned = "";
      button.setAttribute("role","option");
      button.setAttribute("aria-selected","false");
      const text = entry.name + " · " + entry.power;
      button.setAttribute("aria-label",text);
      button.title = text;
      button.append(tabletIcon(api,entry.id,"seal",entry.name));
      grid.append(button);
      const detail = document.createElement("article");
      detail.className = "relic-card";
      detail.dataset.relicCard = entry.id;
      detail.dataset.poweredTabletOwned = "";
      detail.hidden = true;
      if (entry.kind === "reliquary") {
        const name = document.createElement("h3");
        name.textContent = entry.name;
        const power = document.createElement("p");
        power.textContent = entry.power;
        const status = document.createElement("p");
        status.textContent = entry.status;
        detail.append(tabletIcon(api,entry.id,"seal",entry.name),name,power,status);
      } else {
        detail.append(tabletPanel(api,entry,"owned",entry.id));
      }
      details.append(detail);
    }
  }
  for (const icons of document.querySelectorAll("dialog[open] .owned-relic-icons")) {
    const sig = JSON.stringify(results);
    if (icons.dataset.poweredTabletStrip === sig) continue;
    icons.dataset.poweredTabletStrip = sig;
    icons.querySelectorAll("[data-powered-tablet-owned]").forEach(node => node.remove());
    for (const entry of results) {
      const chip = tabletIcon(api,entry.id,"seal",entry.name);
      chip.dataset.poweredTabletOwned = "";
      chip.tabIndex = 0;
      chip.setAttribute("role","img");
      chip.setAttribute("aria-label",entry.name + " · " + entry.power);
      chip.title = entry.name + " · " + entry.power;
      icons.append(chip);
    }
  }
}
