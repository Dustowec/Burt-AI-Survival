"""Кубик и таблицы §10 ТЗ v0.7.0.

Имплементация под tests/test_dice.py.
Все решения — детерминированные, рандом только в roll_d6().
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional


# ---------------------------------------------------------------------
# Бросок
# ---------------------------------------------------------------------

def roll_d6() -> int:
    """Один бросок 1d6. Единственное место с рандомом."""
    return random.randint(1, 6)


def _clamp(value: int, lo: int = 1, hi: int = 6) -> int:
    return max(lo, min(hi, value))


def _validate_roll(roll: int) -> None:
    if not isinstance(roll, int) or not 1 <= roll <= 6:
        raise ValueError(f"roll must be int in 1..6, got {roll!r}")


# ---------------------------------------------------------------------
# Результаты
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class AttackResult:
    hit: bool
    damage: int
    self_penalty_hp: int = 0


@dataclass(frozen=True)
class BlockResult:
    incoming_damage: int
    counter_damage: int = 0
    self_penalty_hp: int = 0


@dataclass(frozen=True)
class DialogResult:
    result: str  # "fail" | "neutral" | "success"


@dataclass(frozen=True)
class DialogSecondResult:
    penalty_hp: bool = False
    angry: bool = False
    bonus: bool = False


@dataclass(frozen=True)
class MovementResult:
    result: str  # "fail_bad" | "fail" | "normal" | "good" | "great"


@dataclass(frozen=True)
class SearchResult:
    result: str  # "fail_penalty" | "fail" | "partial" | "success" | "crit"


@dataclass(frozen=True)
class CraftResult:
    result: str  # "fail" | "success" | "perfect"


@dataclass(frozen=True)
class RandomEventResult:
    result: str  # "bad" | "nothing" | "good"


@dataclass(frozen=True)
class FleeResult:
    escaped: bool
    incoming_damage: int = 0
    counter_damage: int = 0


# ---------------------------------------------------------------------
# Атака — §10
# ---------------------------------------------------------------------
# 1 — промах + −1 HP
# 2 — промах
# 3 — минимальный урон
# 4 — средний урон (при узком пуле = минимальный)
# 5 — максимальный урон
# 6 — урон ×2
#
# Порядок: модификатор сдвигает эфф. рол,
# мастерство применяется к эфф. ролу.
# Мастерство работает при modifier >= 0.
# При modifier < 0 мастерство отключается:
# «штраф возвращает промахи» (§8).
# ---------------------------------------------------------------------

def resolve_attack(
    roll: int,
    damage_min: int,
    damage_max: int,
    master: int = 0,
    modifier: int = 0,
) -> AttackResult:
    _validate_roll(roll)
    if damage_min < 0 or damage_max < 0:
        raise ValueError("damage values must be non-negative")
    if damage_min > damage_max:
        raise ValueError(
            f"damage_min ({damage_min}) > damage_max ({damage_max})"
        )

    eff_roll = _clamp(roll + modifier)
    effective_master = master if modifier >= 0 else 0

    # Промахи
    if eff_roll == 1:
        if effective_master >= 10:
            return AttackResult(hit=True, damage=damage_min)
        if effective_master >= 5:
            return AttackResult(hit=False, damage=0)
        return AttackResult(hit=False, damage=0, self_penalty_hp=1)

    if eff_roll == 2:
        if effective_master >= 10:
            return AttackResult(hit=True, damage=damage_min)
        return AttackResult(hit=False, damage=0)

    # Урон
    narrow_pool = (damage_max - damage_min) < 2

    if eff_roll == 3:
        return AttackResult(hit=True, damage=damage_min)

    if eff_roll == 4:
        if narrow_pool:
            return AttackResult(hit=True, damage=damage_min)
        return AttackResult(hit=True, damage=(damage_min + damage_max) // 2)

    if eff_roll == 5:
        return AttackResult(hit=True, damage=damage_max)

    # eff_roll == 6
    return AttackResult(hit=True, damage=damage_max * 2)


# ---------------------------------------------------------------------
# Блок / уклонение — §10
# ---------------------------------------------------------------------
# 1 — провал + макс входящий + −1 HP
# 2 — провал + макс входящий
# 3 — входящий средний
# 4 — входящий минимальный
# 5 — входящий ноль
# 6 — ноль + ответный средний (бесплатно)
# ---------------------------------------------------------------------

def resolve_block(
    roll: int,
    incoming_min: int,
    incoming_max: int,
    counter_min: Optional[int] = None,
    counter_max: Optional[int] = None,
) -> BlockResult:
    _validate_roll(roll)
    if incoming_min < 0 or incoming_max < 0:
        raise ValueError("incoming damage values must be non-negative")
    if incoming_min > incoming_max:
        raise ValueError(
            f"incoming_min ({incoming_min}) > incoming_max ({incoming_max})"
        )

    if roll == 1:
        return BlockResult(incoming_damage=incoming_max, self_penalty_hp=1)

    if roll == 2:
        return BlockResult(incoming_damage=incoming_max)

    if roll == 3:
        avg = (incoming_min + incoming_max) // 2
        return BlockResult(incoming_damage=avg)

    if roll == 4:
        return BlockResult(incoming_damage=incoming_min)

    if roll == 5:
        return BlockResult(incoming_damage=0)

    # roll == 6
    counter = 0
    if counter_min is not None and counter_max is not None:
        if counter_min > counter_max:
            raise ValueError(
                f"counter_min ({counter_min}) > counter_max ({counter_max})"
            )
        counter = (counter_min + counter_max) // 2
    return BlockResult(incoming_damage=0, counter_damage=counter)


# ---------------------------------------------------------------------
# Диалог — пары §12
# ---------------------------------------------------------------------

def resolve_dialog(roll: int, modifier: int = 0) -> DialogResult:
    _validate_roll(roll)
    eff = _clamp(roll + modifier)
    if eff <= 2:
        return DialogResult("fail")
    if eff <= 4:
        return DialogResult("neutral")
    return DialogResult("success")


def resolve_dialog_second_roll(roll: int, kind: str) -> DialogSecondResult:
    _validate_roll(roll)

    if kind == "fail":
        if roll <= 3:
            return DialogSecondResult(penalty_hp=True, angry=True)
        return DialogSecondResult()

    if kind == "success":
        if roll <= 3:
            return DialogSecondResult(bonus=True)
        return DialogSecondResult()

    raise ValueError(f"invalid kind: {kind!r}")


# ---------------------------------------------------------------------
# Движение по миру — §10
# ---------------------------------------------------------------------
# 1 — провал + плохое событие
# 2 — провал без штрафа
# 3, 4 — okay
# 5 — хорошо
# 6 — отлично + положительное событие
# ---------------------------------------------------------------------

def resolve_movement(roll: int) -> MovementResult:
    _validate_roll(roll)
    if roll == 1:
        return MovementResult("fail_bad")
    if roll == 2:
        return MovementResult("fail")
    if roll in (3, 4):
        return MovementResult("normal")
    if roll == 5:
        return MovementResult("good")
    return MovementResult("great")


# ---------------------------------------------------------------------
# Поиск — §14
# ---------------------------------------------------------------------

def resolve_search(roll: int) -> SearchResult:
    _validate_roll(roll)
    if roll == 1:
        return SearchResult("fail_penalty")
    if roll == 2:
        return SearchResult("fail")
    if roll in (3, 4):
        return SearchResult("partial")
    if roll == 5:
        return SearchResult("success")
    return SearchResult("crit")


# ---------------------------------------------------------------------
# Крафт — §10
# ---------------------------------------------------------------------

def resolve_craft(roll: int) -> CraftResult:
    _validate_roll(roll)
    if roll in (1, 2):
        return CraftResult("fail")
    if roll in (3, 4):
        return CraftResult("success")
    return CraftResult("perfect")


# ---------------------------------------------------------------------
# Случайные события — §10
# ---------------------------------------------------------------------

def resolve_random_event(roll: int) -> RandomEventResult:
    _validate_roll(roll)
    if roll in (1, 2):
        return RandomEventResult("bad")
    if roll in (3, 4):
        return RandomEventResult("nothing")
    return RandomEventResult("good")


# ---------------------------------------------------------------------
# Микро-локация при провале движения — §11
# ---------------------------------------------------------------------
# 4 типа событий (равновероятно):
#   камень   — 1-2
#   дерево   — 2-3
#   молния   — 3-4
#   гнев богов — 1×lvl (lvl = visible.level, default 1)
# ---------------------------------------------------------------------

_MICRO_EVENT_TYPES = ("stone", "tree", "lightning", "god_wrath")

# Flat damage ranges per event type (spec v0.7.0)
_MICRO_DAMAGE_RANGES = {
    "stone": (1, 2),
    "tree": (2, 3),
    "lightning": (3, 4),
}


@dataclass(frozen=True)
class MicroEventResult:
    event_type: str  # one of _MICRO_EVENT_TYPES
    damage_min: int
    damage_max: int
    flat_damage: Optional[int] = None  # None = roll rng, int = fixed damage


def resolve_micro_event(roll: int, level: int = 1) -> MicroEventResult:
    """Resolve a micro-location event (§11).

    roll: 1..6 from dice. Maps to event type.
    level: Burt's current level (for god_wrath damage).

    Returns flat damage range per spec:
      stone=1-2, tree=2-3, lightning=3-4, god_wrath=1*lvl.
    """
    _validate_roll(roll)
    if level < 1:
        level = 1

    idx = (roll - 1) % len(_MICRO_EVENT_TYPES)
    event_type = _MICRO_EVENT_TYPES[idx]

    if event_type == "god_wrath":
        return MicroEventResult(
            event_type="god_wrath",
            damage_min=0,
            damage_max=0,
            flat_damage=level,
        )

    lo, hi = _MICRO_DAMAGE_RANGES[event_type]
    return MicroEventResult(
        event_type=event_type,
        damage_min=lo,
        damage_max=hi,
    )


def calculate_micro_damage(
    micro_event: MicroEventResult, rng,
) -> int:
    """Pick a deterministic value from the flat damage range.

    For flat_damage set (god_wrath), returns the fixed value directly.
    Otherwise rolls rng() within [damage_min, damage_max].
    """
    if micro_event.flat_damage is not None:
        return micro_event.flat_damage
    return micro_event.damage_min + (rng() - 1) % (
        micro_event.damage_max - micro_event.damage_min + 1
    )


# ---------------------------------------------------------------------
# Плохие события при провале движения (roll=1) — §10 (HANDOFF-9.5)
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class BadMovementEventResult:
    event_type: str        # "trap" | "sprain" | "ambush" | "nothing"
    description: str       # readable English text
    extra_damage: int = 0  # added on top of micro-location damage
    starts_combat: bool = False


def resolve_bad_movement_event(
    roll: int,
    level: int = 1,
    rng=None,
    is_dangerous: bool = False,
) -> BadMovementEventResult:
    """Resolve a bad movement event (§10, HANDOFF-9.5).

    roll: 1..6 from dice (separate from movement roll).
    level: Burt's current level (unused here, reserved for future).
    rng: callable returning 1..6. Defaults to dice.roll_d6.
    is_dangerous: whether the current location type is in _ENCOUNTER_LOCATIONS.

    Table:
      roll 1 → trap:     extra_damage = rng() (1..6),   starts_combat = False
      roll 2 → sprain:   extra_damage = rng() (1..3),   starts_combat = False
      roll 3 → ambush:
          if is_dangerous: starts_combat = True, extra_damage = 0
          else:            fallback to trap (same as roll 1)
      roll 4-6 → nothing: zero values, starts_combat = False
    """
    _validate_roll(roll)
    if rng is None:
        rng = roll_d6
    if level < 1:
        level = 1

    if roll == 1:
        extra = rng()  # 1..6
        return BadMovementEventResult(
            event_type="trap",
            description="Ты наступил на ловушку.",
            extra_damage=extra,
        )

    if roll == 2:
        extra = min(rng(), 3)  # 1..3
        return BadMovementEventResult(
            event_type="sprain",
            description="Ты подвернул ногу.",
            extra_damage=extra,
        )

    if roll == 3:
        if is_dangerous:
            return BadMovementEventResult(
                event_type="ambush",
                description="Ты попал в засаду!",
                starts_combat=True,
            )
        # Safe location: fallback to trap
        extra = rng()  # 1..6
        return BadMovementEventResult(
            event_type="trap",
            description="Ты наступил на ловушку.",
            extra_damage=extra,
        )

    # rolls 4-6: nothing
    return BadMovementEventResult(
        event_type="nothing",
        description="",
    )


# ---------------------------------------------------------------------
# Положительные события при движении — §10 (HANDOFF-9.3)
# 5 → лут: coin = 1 (фиксировано)
# 6 → blessing: hp_restore = rng() (1..3), mp_restore = rng() (1..2)
# 1–4 → nothing (на случай прямого вызова; в loop вызывается только 5–6)
# ---------------------------------------------------------------------

_POSITIVE_EVENT_TYPES = ("loot", "blessing", "nothing")


@dataclass(frozen=True)
class MovementEventResult:
    event_type: str  # "loot" | "blessing" | "nothing"
    description: str
    coin: int = 0
    hp_restore: int = 0
    mp_restore: int = 0


def resolve_movement_event(
    roll: int,
    level: int = 1,
    rng=None,
    hp_max: int = 10,
    mp_max: int = 3,
) -> MovementEventResult:
    """Resolve a great-movement positive event (§10).

    roll: 1..6 from dice. Only 5–6 produce positive events.
    level: Burt's current level (unused here, reserved for future).
    rng: callable returning 1..6. Defaults to dice.roll_d6.
    hp_max / mp_max: caps for blessing restoration.
    """
    _validate_roll(roll)
    if rng is None:
        rng = roll_d6
    if level < 1:
        level = 1
    if hp_max < 1:
        hp_max = 1
    if mp_max < 1:
        mp_max = 1

    if roll == 5:
        return MovementEventResult(
            event_type="loot",
            description="Ты находишь немного монет.",
            coin=1,
        )

    if roll == 6:
        hp_rest = min(rng(), hp_max)  # 1..3 capped by hp_max
        mp_rest = min(rng(), mp_max)  # 1..2 capped by mp_max
        return MovementEventResult(
            event_type="blessing",
            description="Благословение восстанавливает твои силы.",
            hp_restore=hp_rest,
            mp_restore=mp_rest,
        )

    # rolls 1–4: nothing
    return MovementEventResult(
        event_type="nothing",
        description="",
        coin=0,
        hp_restore=0,
        mp_restore=0,
    )


# ---------------------------------------------------------------------
# Побег — §23
# ---------------------------------------------------------------------
# 1 — провал + враг бьёт бесплатно макс
# 2 — провал + враг бьёт бесплатно мин
# 3-4 — ушёл, но враг может ударить (hit_roll >= 4)
# 5 — ушёл
# 6 — ушёл + нанёс врагу мин
# ---------------------------------------------------------------------

def resolve_flee(
    roll: int,
    incoming_min: int,
    incoming_max: int,
    hit_roll: Optional[int] = None,
    counter_min: Optional[int] = None,
    counter_max: Optional[int] = None,
) -> FleeResult:
    _validate_roll(roll)
    if incoming_min < 0 or incoming_max < 0:
        raise ValueError("incoming damage values must be non-negative")
    if incoming_min > incoming_max:
        raise ValueError(
            f"incoming_min ({incoming_min}) > incoming_max ({incoming_max})"
        )

    if roll == 1:
        return FleeResult(escaped=False, incoming_damage=incoming_max)

    if roll == 2:
        return FleeResult(escaped=False, incoming_damage=incoming_min)

    if roll in (3, 4):
        if hit_roll is None:
            raise ValueError("hit_roll is required for flee roll 3-4")
        _validate_roll(hit_roll)
        damage = incoming_min if hit_roll >= 4 else 0
        return FleeResult(escaped=True, incoming_damage=damage)

    if roll == 5:
        return FleeResult(escaped=True)

    # roll == 6
    counter = 0
    if counter_min is not None:
        if counter_min < 0:
            raise ValueError("counter_min must be non-negative")
        if counter_max is not None and counter_min > counter_max:
            raise ValueError(
                f"counter_min ({counter_min}) > counter_max ({counter_max})"
            )
        counter = counter_min
    return FleeResult(escaped=True, counter_damage=counter)