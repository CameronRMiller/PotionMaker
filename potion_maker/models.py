from dataclasses import dataclass
from typing import Literal

PotionType = Literal["combat", "utility", "whimsy"]


@dataclass(frozen=True)
class Ingredient:
    name: str
    combat: int
    utility: int
    whimsy: int
    cost: float
    ingredient_type: str = ""

    @property
    def total_cost(self) -> float:
        return self.cost


@dataclass(frozen=True)
class Potion:
    name: str
    potion_type: PotionType
    required_score: int
    effect: str = ""
    discovered: bool = True

    @property
    def slot_key(self) -> tuple[PotionType, int]:
        return (self.potion_type, self.required_score)


@dataclass(frozen=True)
class Combination:
    ingredients: tuple[str, str, str]
    combat: int
    utility: int
    whimsy: int
    cost: float
    dominant_type: PotionType
    dominant_score: int
    craftable_options: tuple[tuple[PotionType, int], ...] = ()

    def ingredient_list(self) -> list[str]:
        return list(self.ingredients)
