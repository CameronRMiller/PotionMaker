"""Find cheapest 3-ingredient combinations for potion crafting."""

from __future__ import annotations

import itertools
from typing import Iterable

from potion_maker.models import Combination, Ingredient, Potion, PotionType


def _scores(combat: int, utility: int, whimsy: int) -> dict[PotionType, int]:
    return {"combat": combat, "utility": utility, "whimsy": whimsy}


def craftable_options(combat: int, utility: int, whimsy: int) -> list[tuple[PotionType, int]]:
    """
    Types the crafter may choose when the mix is done.
    On ties, every stat tied for highest is a valid choice.
    """
    scores = _scores(combat, utility, whimsy)
    top = max(scores.values())
    return [(t, scores[t]) for t, v in scores.items() if v == top]


def can_craft_potion(
    combat: int,
    utility: int,
    whimsy: int,
    potion_type: PotionType,
    required_score: int,
) -> bool:
    """Target type must equal required score AND be tied for highest."""
    scores = _scores(combat, utility, whimsy)
    return scores[potion_type] == required_score and scores[potion_type] == max(scores.values())


def _combo_key(ingredients: list[Ingredient]) -> tuple[str, str, str]:
    names = sorted(i.name for i in ingredients)
    return (names[0], names[1], names[2])


def all_combinations(
    ingredients: list[Ingredient],
    *,
    max_results: int | None = 500,
) -> Iterable[Combination]:
    """Generate all 3-ingredient mixes (each ingredient at most once)."""
    if len(ingredients) < 3:
        return
    iterator = itertools.combinations(ingredients, 3)

    seen: set[tuple[str, str, str]] = set()
    count = 0
    for trio in iterator:
        c = sum(i.combat for i in trio)
        u = sum(i.utility for i in trio)
        w = sum(i.whimsy for i in trio)
        cost = sum(i.cost for i in trio)
        options = tuple(craftable_options(c, u, w))
        key = _combo_key(list(trio))
        if key in seen:
            continue
        seen.add(key)
        primary_type, primary_score = options[0]
        yield Combination(
            ingredients=key,
            combat=c,
            utility=u,
            whimsy=w,
            cost=cost,
            dominant_type=primary_type,
            dominant_score=primary_score,
            craftable_options=options,
        )
        count += 1
        if max_results and count >= max_results * 10:
            break


def combos_for_potion(
    ingredients: list[Ingredient],
    potion: Potion,
    *,
    max_results: int = 200,
) -> list[Combination]:
    """Mixes where the crafter can choose to make this potion (works on ties)."""
    target_type = potion.potion_type
    target_score = potion.required_score
    matches: list[Combination] = []

    for combo in all_combinations(ingredients, max_results=None):
        if can_craft_potion(combo.combat, combo.utility, combo.whimsy, target_type, target_score):
            matches.append(combo)

    matches.sort(key=lambda x: (x.cost, x.ingredients))
    return matches[:max_results]


def combos_for_slot(
    ingredients: list[Ingredient],
    potion_type: PotionType,
    required_score: int,
    *,
    max_results: int = 200,
) -> list[Combination]:
    matches: list[Combination] = []
    for combo in all_combinations(ingredients, max_results=None):
        if can_craft_potion(combo.combat, combo.utility, combo.whimsy, potion_type, required_score):
            matches.append(combo)
    matches.sort(key=lambda x: (x.cost, x.ingredients))
    return matches[:max_results]


def find_undiscovered_slots(potions: list[Potion]) -> list[Potion]:
    """Potion slots marked ??? in the COMMON POTIONS sheet."""
    undiscovered = [p for p in potions if not p.discovered]
    return sorted(undiscovered, key=lambda p: (p.potion_type, p.required_score))


def _potion_dict(potion: Potion) -> dict:
    return {
        "name": potion.name,
        "type": potion.potion_type,
        "required_score": potion.required_score,
        "effect": potion.effect,
    }


def _potion_key(potion: Potion) -> tuple[str, PotionType, int]:
    return (potion.name, potion.potion_type, potion.required_score)


def analyze_stock(
    ingredients: list[Ingredient],
    potions: list[Potion],
    owned_qty: dict[str, int],
) -> dict:
    """
    Cheapest way to craft each discovered potion from current stock.

    Owned ingredients add nothing to the gold you still have to spend.
    A potion is craftable now when that extra gold is 0.
    Each potion is judged on its own and does not consume stock reserved by another.
    """
    cost_by_name = {i.name: i.cost for i in ingredients}
    discovered = [p for p in potions if p.discovered]
    by_slot: dict[tuple[PotionType, int], list[Potion]] = {}
    for potion in discovered:
        by_slot.setdefault((potion.potion_type, potion.required_score), []).append(potion)

    # potion key -> (spend, total_cost, combo, missing names)
    best: dict[tuple[str, PotionType, int], tuple[float, float, Combination, tuple[str, ...]]] = {}
    # (missing ingredient, potion key) -> cheapest one-purchase combo
    one_away: dict[tuple[str, tuple[str, PotionType, int]], tuple[float, Combination]] = {}

    if len(ingredients) >= 3 and discovered:
        for combo in all_combinations(ingredients, max_results=None):
            names = combo.ingredients
            missing = tuple(n for n in names if owned_qty.get(n, 0) < 1)
            spend = round(sum(cost_by_name.get(n, 0.0) for n in missing), 2)
            total = round(combo.cost, 2)
            for potion_type, score in combo.craftable_options:
                for potion in by_slot.get((potion_type, score), ()):
                    key = _potion_key(potion)
                    rank = (spend, total, names)
                    prev = best.get(key)
                    if prev is None or rank < (prev[0], prev[1], prev[2].ingredients):
                        best[key] = (spend, total, combo, missing)
                    if len(missing) == 1:
                        ukey = (missing[0], key)
                        prev_one = one_away.get(ukey)
                        if prev_one is None or (total, names) < (prev_one[0], prev_one[1].ingredients):
                            one_away[ukey] = (total, combo)

    def _entry(potion: Potion, spend: float, combo: Combination, missing: tuple[str, ...]) -> dict:
        return {
            "potion": _potion_dict(potion),
            "combo": combo_to_dict(combo),
            "marginalCost": spend,
            "missing": [
                {"name": n, "cost": round(cost_by_name.get(n, 0.0), 2)} for n in missing
            ],
            "using": [
                {"name": n, "quantity": owned_qty.get(n, 0)}
                for n in combo.ingredients
                if owned_qty.get(n, 0) >= 1
            ],
        }

    craftable: list[dict] = []
    needs_more: list[dict] = []
    for potion in discovered:
        info = best.get(_potion_key(potion))
        if info is None:
            continue
        spend, _total, combo, missing = info
        entry = _entry(potion, spend, combo, missing)
        if spend == 0:
            craftable.append(entry)
        elif len(missing) != 1:
            needs_more.append(entry)

    craftable.sort(key=lambda e: (e["combo"]["cost"], e["potion"]["name"].lower()))
    needs_more.sort(
        key=lambda e: (
            e["marginalCost"],
            e["potion"]["type"],
            e["potion"]["required_score"],
            e["potion"]["name"].lower(),
        )
    )

    craftable_keys = {_potion_key_from_entry(e) for e in craftable}
    unlocks: dict[str, list[dict]] = {}
    for (ing_name, key), (_total, combo) in one_away.items():
        if key in craftable_keys:
            continue
        potion = next(p for p in discovered if _potion_key(p) == key)
        unlocks.setdefault(ing_name, []).append(
            {
                "potion": _potion_dict(potion),
                "combo": combo_to_dict(combo),
            }
        )

    stock_up: list[dict] = []
    for ing_name, unlocked in unlocks.items():
        unlocked.sort(
            key=lambda e: (
                e["potion"]["type"],
                e["potion"]["required_score"],
                e["potion"]["name"].lower(),
            )
        )
        stock_up.append(
            {
                "name": ing_name,
                "cost": round(cost_by_name.get(ing_name, 0.0), 2),
                "potionsUnlocked": len(unlocked),
                "potions": unlocked,
            }
        )
    stock_up.sort(key=lambda e: (-e["potionsUnlocked"], e["cost"], e["name"].lower()))

    return {
        "craftable": craftable,
        "stockUp": stock_up,
        "further": needs_more,
    }


def _potion_key_from_entry(entry: dict) -> tuple[str, str, int]:
    potion = entry["potion"]
    return (potion["name"], potion["type"], potion["required_score"])


def combo_to_dict(c: Combination) -> dict:
    opts = [{"type": t, "score": s} for t, s in c.craftable_options]
    return {
        "ingredients": list(c.ingredients),
        "combat": c.combat,
        "utility": c.utility,
        "whimsy": c.whimsy,
        "cost": round(c.cost, 2),
        "dominant_type": c.dominant_type,
        "dominant_score": c.dominant_score,
        "craftable_options": opts,
        "is_tied": len(opts) > 1,
    }
