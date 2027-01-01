"""Decode the shared Millennium setting without changing existing values."""

from typing import NamedTuple


class Settings(NamedTuple):
    starters: str
    combos: int
    caches: int
    fusion: str


def parse(value):
    fusion = "fixed" if value.endswith("_fusion_fixed") else "freeform"
    value = value.removesuffix("_fusion_fixed")
    base, _, combos = value.removesuffix("_caches_off").partition("_combos_")
    return Settings(base, {"off": 0, "standard": 1}.get(combos, 2),
                    0 if value.endswith("_caches_off") else 1 if combos == "standard" else 2,
                    fusion)


def current():
    import mod_events
    return parse(mod_events.options().get("powered-runs", {}).get("millennium_starters", "mixed"))
