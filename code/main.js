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
  "bank_cap": "150",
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
  powered_starter_confirm: "Use this deck",
  powered_starter_back: "Back to choices",
  powered_quick_standard: "Use Standard",
  powered_quick_signature: "Use Signature",
  powered_quick_toolbox: "Use Toolbox",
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
  const labels = buttons.map(button => serviceAction(button.dataset.relic));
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
    if (summary) {
      for (const child of article.children) {
        if (child !== button) child.hidden = true;
      }
      article.style.minHeight = "0";
    }
  }
  const reroll = offer.querySelector(':scope > footer button[data-do="relic-pick-reroll"]:disabled');
  if (reroll?.parentElement.children.length === 1) reroll.parentElement.remove();
  if (summary) showBargainSummary(offer, heading, summary);
}

function showServiceChoices() {
  if (!document.documentElement) return;
  const refresh = () => document.querySelectorAll("dialog[open]").forEach(adaptServiceChoices);
  new MutationObserver(refresh).observe(document.documentElement, { childList: true, subtree: true });
  refresh();
}
