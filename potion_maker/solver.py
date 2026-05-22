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
