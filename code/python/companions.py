"""Optional interoperability with recognized Shop Upgrades handlers."""

from functools import wraps
import sys

from . import card_work


def single_price(run, price):
    hooks = sys.modules.get("mods.m_shop_upgrades.hooks")
    pricing = getattr(hooks, "price", None)
    return pricing(run, "single", price) if callable(pricing) else price


def protect_pawn_cards():
    pawn = sys.modules.get("mods.m_shop_upgrades.pawn")
    original = getattr(pawn, "protected", None)
    if not callable(original) or getattr(original, "_powered_protected_cards", False):
        return

    @wraps(original)
    def protected(run):
        upgraded = run.get(card_work.UPGRADES) or {}
        altered = {i for i, card in enumerate(run.get("pool") or ()) if str(card) in upgraded}
        return original(run) | card_work.protected_indexes(run) | altered

    protected._powered_protected_cards = True
    pawn.protected = protected
