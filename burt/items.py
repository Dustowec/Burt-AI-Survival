"""Item registry - search items only. Full unification is a separate task."""
from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    name: str
    display: str
    category: str  # "food" | "junk" | "weapon"
    hp_restore: int = 0


ITEMS: dict[str, Item] = {
    # Food - search
    "berries":    Item("berries",    "Ягоды",      "food", hp_restore=1),
    "mushrooms":  Item("mushrooms",  "Грибы",      "food", hp_restore=1),
    "roots":      Item("roots",      "Коренья",    "food", hp_restore=1),
    "moss":       Item("moss",       "Мох",        "food", hp_restore=1),
    "fish":       Item("fish",       "Рыба",       "food", hp_restore=1),
    # Food - existing (MUST be here, else has_food breaks for starting bread)
    "bread":      Item("bread",      "Хлеб",       "food", hp_restore=1),
    "food":       Item("food",       "Еда",        "food", hp_restore=1),
    "dried_fish": Item("dried_fish", "Вяленая рыба", "food", hp_restore=1),
    # Junk - search
    "shell":      Item("shell",      "Ракушка",    "junk"),
    # Weapons - search
    "club":              Item("club",              "Дубина",   "weapon"),
    "low_quality_sword": Item("low_quality_sword", "Низкокачественный меч",
                              "weapon"),
    "spear":             Item("spear",             "Копьё",    "weapon"),
}


def is_food(name: str) -> bool:
    it = ITEMS.get((name or "").lower())
    return it is not None and it.category == "food"


def is_junk(name: str) -> bool:
    it = ITEMS.get((name or "").lower())
    return it is not None and it.category == "junk"
