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


class _MixHit:
    __slots__ = ("combo", "missing", "spend", "total")

    def __init__(self, combo: Combination, missing: tuple[str, ...], spend: float, total: float):
        self.combo = combo
        self.missing = missing
        self.spend = spend
        self.total = total


def _keep_hit(pool: list[_MixHit], hit: _MixHit, rank, limit: int = 6) -> None:
    """Keep the best few unique mixes under rank, lowest first."""
    for index, existing in enumerate(pool):
        if existing.combo.ingredients == hit.combo.ingredients:
            if rank(hit) < rank(existing):
                pool[index] = hit
                pool.sort(key=rank)
            return
    pool.append(hit)
    pool.sort(key=rank)
    if len(pool) > limit:
        del pool[limit:]


def _mix_path(
    hit: _MixHit,
    cost_by_name: dict[str, float],
    owned_qty: dict[str, int],
) -> dict:
    missing = hit.missing
    using = tuple(name for name in hit.combo.ingredients if name not in missing)
    return {
        "combo": combo_to_dict(hit.combo),
        "marginalCost": hit.spend,
        "missing": [{"name": name, "cost": round(cost_by_name.get(name, 0.0), 2)} for name in missing],
        "using": [{"name": name, "quantity": owned_qty.get(name, 0)} for name in using],
        "ownedCount": len(using),
    }


def catalog_potions(
    ingredients: list[Ingredient],
    potions: list[Potion],
    owned_qty: dict[str, int],
) -> list[dict]:
    """
    For every potion, known or not, the mix that costs the least to finish
    with current stock and the mix with the lowest sheet price.

    A handful of other strong mixes are kept so a potion is not a single answer.
    Each potion is judged on its own and does not consume stock reserved by another.
    """
    cost_by_name = {item.name: item.cost for item in ingredients}
    by_slot: dict[tuple[PotionType, int], list[Potion]] = {}
    for potion in potions:
        by_slot.setdefault((potion.potion_type, potion.required_score), []).append(potion)

    by_spend: dict[tuple[str, PotionType, int], list[_MixHit]] = {}
    by_sheet: dict[tuple[str, PotionType, int], list[_MixHit]] = {}

    def spend_rank(hit: _MixHit):
        return (hit.spend, hit.total, hit.combo.ingredients)

    def sheet_rank(hit: _MixHit):
        return (hit.total, hit.spend, hit.combo.ingredients)

    if len(ingredients) >= 3 and potions:
        for combo in all_combinations(ingredients, max_results=None):
            names = combo.ingredients
            missing = tuple(name for name in names if owned_qty.get(name, 0) < 1)
            spend = round(sum(cost_by_name.get(name, 0.0) for name in missing), 2)
            total = round(combo.cost, 2)
            hit = _MixHit(combo, missing, spend, total)
            for potion_type, score in combo.craftable_options:
                for potion in by_slot.get((potion_type, score), ()):
                    key = _potion_key(potion)
                    _keep_hit(by_spend.setdefault(key, []), hit, spend_rank)
                    _keep_hit(by_sheet.setdefault(key, []), hit, sheet_rank)

    type_order = {"combat": 0, "utility": 1, "whimsy": 2}
    ordered = sorted(
        potions,
        key=lambda potion: (
            type_order.get(potion.potion_type, 9),
            potion.required_score,
            potion.name.lower(),
        ),
    )

    catalog: list[dict] = []
    for potion in ordered:
        key = _potion_key(potion)
        spend_hits = by_spend.get(key) or []
        sheet_hits = by_sheet.get(key) or []
        with_stock = _mix_path(spend_hits[0], cost_by_name, owned_qty) if spend_hits else None
        cheapest = _mix_path(sheet_hits[0], cost_by_name, owned_qty) if sheet_hits else None
        seen: set[tuple[str, str, str]] = set()
        if with_stock:
            seen.add(tuple(with_stock["combo"]["ingredients"]))
        if cheapest:
            seen.add(tuple(cheapest["combo"]["ingredients"]))
        alternatives: list[dict] = []
        for hit in list(spend_hits) + list(sheet_hits):
            if hit.combo.ingredients in seen:
                continue
            seen.add(hit.combo.ingredients)
            alternatives.append(_mix_path(hit, cost_by_name, owned_qty))
            if len(alternatives) == 4:
                break
        catalog.append(
            {
                "potion": _potion_dict(potion),
                "discovered": potion.discovered,
                "withStock": with_stock,
                "cheapest": cheapest,
                "alternatives": alternatives,
                "ownedCount": with_stock["ownedCount"] if with_stock else 0,
                "marginalCost": with_stock["marginalCost"] if with_stock else None,
                "sheetCost": cheapest["combo"]["cost"] if cheapest else None,
                "ready": bool(with_stock and with_stock["marginalCost"] == 0),
            }
        )
    return catalog


def stocking_list(
    ingredients: list[Ingredient],
    potions: list[Potion],
    owned_qty: dict[str, int] | None = None,
) -> dict:
    """
    Cheapest set of known ingredients that can still make every potion.

    One of each is enough: potions are judged one at a time and do not share stock.
    The set is compared with what you are holding, but owning something does not
    change which ingredients belong on the list.
    """
    owned = owned_qty or {}
    cost_by_name = {item.name: item.cost for item in ingredients}
    stats = {item.name: item for item in ingredients}
    by_slot: dict[tuple[PotionType, int], list[Potion]] = {}
    for potion in potions:
        by_slot.setdefault((potion.potion_type, potion.required_score), []).append(potion)

    triple_potions: dict[tuple[str, str, str], set[tuple[str, PotionType, int]]] = {}
    potion_triples: dict[tuple[str, PotionType, int], list[tuple[str, str, str]]] = {}
    if len(ingredients) >= 3 and potions:
        for combo in all_combinations(ingredients, max_results=None):
            names = combo.ingredients
            keys: list[tuple[str, PotionType, int]] = []
            for potion_type, score in combo.craftable_options:
                for potion in by_slot.get((potion_type, score), ()):
                    key = _potion_key(potion)
                    keys.append(key)
                    potion_triples.setdefault(key, []).append(names)
            if keys:
                triple_potions.setdefault(names, set()).update(keys)

    needed = set(potion_triples)

    def covered_by(chosen: set[str]) -> set[tuple[str, PotionType, int]]:
        hit: set[tuple[str, PotionType, int]] = set()
        for names, keys in triple_potions.items():
            if all(name in chosen for name in names):
                hit.update(keys)
        return hit

    def covers_all(chosen: set[str]) -> bool:
        return needed <= covered_by(chosen)

    selected: set[str] = set()
    covered: set[tuple[str, PotionType, int]] = set()
    guard = 0
    while needed - covered and guard < 80:
        guard += 1
        best_rank = None
        best_names: tuple[str, str, str] | None = None
        for names, keys in triple_potions.items():
            newly = keys - covered
            if not newly:
                continue
            marginal = round(sum(cost_by_name[name] for name in names if name not in selected), 2)
            rank = (marginal / len(newly), marginal, -len(newly), names)
            if best_rank is None or rank < best_rank:
                best_rank = rank
                best_names = names
        if best_names is None:
            break
        selected.update(best_names)
        covered = covered_by(selected)

    changed = True
    while changed:
        changed = False
        for name in sorted(selected, key=lambda item: (-cost_by_name[item], item.lower())):
            trial = selected - {name}
            if covers_all(trial):
                selected = trial
                changed = True
                break

    for _ in range(8):
        swapped = False
        for name in sorted(selected, key=lambda item: (-cost_by_name[item], item.lower())):
            for other, other_cost in sorted(cost_by_name.items(), key=lambda item: (item[1], item[0].lower())):
                if other in selected or other_cost >= cost_by_name[name]:
                    continue
                trial = (selected - {name}) | {other}
                if covers_all(trial):
                    selected = trial
                    swapped = True
                    break
            if swapped:
                break
        if not swapped:
            break

    covered = covered_by(selected)
    use_counts: dict[str, int] = {name: 0 for name in selected}
    for key, triples in potion_triples.items():
        inside = [names for names in triples if all(name in selected for name in names)]
        if not inside:
            continue
        chosen = min(inside, key=lambda names: (round(sum(cost_by_name[name] for name in names), 2), names))
        for name in chosen:
            use_counts[name] = use_counts.get(name, 0) + 1

    rows = []
    for name in selected:
        item = stats[name]
        quantity = int(owned.get(name, 0))
        rows.append(
            {
                "name": name,
                "cost": round(item.cost, 2),
                "combat": item.combat,
                "utility": item.utility,
                "whimsy": item.whimsy,
                "quantity": quantity,
                "owned": quantity >= 1,
                "potions": use_counts.get(name, 0),
            }
        )
    rows.sort(key=lambda row: (row["owned"], row["cost"], row["name"].lower()))

    uncovered = []
    for potion in potions:
        if _potion_key(potion) in covered:
            continue
        uncovered.append(
            {
                "name": potion.name,
                "type": potion.potion_type,
                "required_score": potion.required_score,
                "discovered": potion.discovered,
            }
        )
    uncovered.sort(key=lambda row: (row["type"], row["required_score"], row["name"].lower()))

    buy_cost = round(sum(row["cost"] for row in rows if not row["owned"]), 2)
    return {
        "ingredients": rows,
        "totalCost": round(sum(row["cost"] for row in rows), 2),
        "buyCost": buy_cost,
        "haveCount": sum(1 for row in rows if row["owned"]),
        "covered": len(covered),
        "uncovered": uncovered,
    }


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
