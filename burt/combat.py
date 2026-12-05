"""
Combat — §23 spec v0.7.0.

Combat opening (before any menu is shown):
  0. Free strike (enemy initiative only): each living enemy strikes by
     attack table, no block. Resolved by open_combat() /
     resolve_free_strike() at the moment combat starts, so "Ambush!"
     and the enemy hits are reported on the SAME step that opened
     combat — never after Burt has already picked an action.

Round order (resolve_round, one call = one Burt action + enemy answers):
  1. Burt's turn: attack / block / flee / cast.
  2. Enemy turns in order:
     - attack and flee: enemy attack table, own roll;
     - block: block table, own roll, counter on 6 → same enemy.
  3. Round++.

resolve_round() never opens combat: it assumes the free strike has
already been resolved. If it has not (legacy caller), it resolves it
first as a fallback and marks that in events_tech.

Pure core: no I/O, no asyncio, no LLM.
Dice are rolled by rng — a function returning 1..6.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable, Optional

from burt import dice
from burt.bestiary import ENEMIES, Enemy

Rng = Callable[[], int]


# ─── Data ──────────────────────────────────────────────────

@dataclass
class EnemyInstance:
    """A concrete enemy in combat."""

    id: str
    key: str
    hp: int
    hp_max: int
    mp: int = 0
    mp_max: int = 0
    alive: bool = True

    # Dragon.
    turns_taken: int = 0
    breaths_used: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "key": self.key,
            "hp": self.hp,
            "hp_max": self.hp_max,
            "mp": self.mp,
            "mp_max": self.mp_max,
            "alive": self.alive,
            "turns_taken": self.turns_taken,
            "breaths_used": self.breaths_used,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "EnemyInstance":
        return cls(
            id=d["id"],
            key=d["key"],
            hp=d["hp"],
            hp_max=d["hp_max"],
            mp=d.get("mp", 0),
            mp_max=d.get("mp_max", 0),
            alive=d.get("alive", True),
            turns_taken=d.get("turns_taken", 0),
            breaths_used=d.get("breaths_used", 0),
        )


@dataclass
class CombatState:
    enemies: list[EnemyInstance]
    initiative: str
    free_strike_done: bool = False
    round: int = 1
    active: bool = True

    def to_dict(self) -> dict:
        return {
            "enemies": [e.to_dict() for e in self.enemies],
            "initiative": self.initiative,
            "free_strike_done": self.free_strike_done,
            "round": self.round,
            "active": self.active,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "CombatState":
        return cls(
            enemies=[EnemyInstance.from_dict(e) for e in d["enemies"]],
            initiative=d["initiative"],
            free_strike_done=d.get("free_strike_done", False),
            round=d.get("round", 1),
            active=d.get("active", True),
        )


@dataclass
class BurtStats:
    """Burt's snapshot for combat. Assembled by the orchestrator."""

    hp: int
    hp_max: int
    mp: int = 0
    mp_max: int = 0
    damage_min: int = 1
    damage_max: int = 2
    master: int = 0
    modifier: int = 0
    spells_available: bool = False
    # §20/§9: which weapon the orchestrator picked and the cast profile.
    weapon: str = "fists"
    cast_damage_min: int = 3
    cast_damage_max: int = 6
    cast_master: int = 0
    cast_modifier: int = 0


@dataclass
class RoundResult:
    combat: CombatState
    burt: BurtStats
    events_llm: list[str] = field(default_factory=list)
    events_tech: list[str] = field(default_factory=list)
    outcome: str = "ongoing"
    # True when Burt's chosen action actually resolved this round.
    # Free-strike death keeps it False: no strike was made.
    burt_acted: bool = False


# ─── Combat creation ───────────────────────────────────────

def start_combat(enemy_keys: list[str], initiative: str) -> CombatState:
    if not enemy_keys:
        raise ValueError("enemy_keys must not be empty")
    if initiative not in ("burt", "enemy"):
        raise ValueError(f"invalid initiative: {initiative!r}")

    counters: dict[str, int] = {}
    enemies: list[EnemyInstance] = []
    for key in enemy_keys:
        template = ENEMIES.get(key)
        if template is None:
            raise ValueError(f"unknown enemy: {key!r}")
        counters[key] = counters.get(key, 0) + 1
        enemies.append(EnemyInstance(
            id=f"{key}_{counters[key]}",
            key=key,
            hp=template.hp_max,
            hp_max=template.hp_max,
            mp=template.mp_max,
            mp_max=template.mp_max,
        ))

    return CombatState(
        enemies=enemies,
        initiative=initiative,
        free_strike_done=(initiative != "enemy"),
    )


# ─── Helpers ───────────────────────────────────────────────

def _clamp_hp(hp: int) -> int:
    """HP never drops below 0 (validate_state invariant)."""
    return max(0, hp)


def _alive(combat: CombatState) -> list[EnemyInstance]:
    return [e for e in combat.enemies if e.alive]


def _find(combat: CombatState, enemy_id: str) -> EnemyInstance:
    for e in combat.enemies:
        if e.id == enemy_id:
            return e
    raise ValueError(f"no enemy with id {enemy_id!r}")


def _template(enemy: EnemyInstance) -> Enemy:
    return ENEMIES[enemy.key]


def _kill(enemy: EnemyInstance) -> None:
    enemy.hp = 0
    enemy.alive = False


# ─── Burt's turn ───────────────────────────────────────────

def _burt_attack(
    combat: CombatState,
    burt: BurtStats,
    target_id: str,
    rng: Rng,
    events_llm: list[str],
    events_tech: list[str],
) -> BurtStats:
    target = _find(combat, target_id)
    if not target.alive:
        raise ValueError(f"target {target_id!r} is not alive")

    roll = rng()
    result = dice.resolve_attack(
        roll, burt.damage_min, burt.damage_max,
        master=burt.master, modifier=burt.modifier,
    )
    events_tech.append(
        f"burt attack {target_id}: roll={roll} hit={result.hit} "
        f"dmg={result.damage} self_penalty={result.self_penalty_hp}"
    )

    name = _template(target).name
    if result.hit:
        target.hp -= result.damage
        if target.hp <= 0:
            _kill(target)
            events_llm.append(f"Ты убил {name}.")
        else:
            events_llm.append(f"Ты попал в {name}.")
    else:
        events_llm.append(f"Ты промахнулся по {name}.")

    return replace(burt, hp=_clamp_hp(burt.hp - result.self_penalty_hp))


def _burt_block(
    events_llm: list[str],
    events_tech: list[str],
) -> None:
    events_llm.append("Ты занимаешь оборонительную позицию.")
    events_tech.append("burt action: block")


def _burt_flee(
    combat: CombatState,
    burt: BurtStats,
    rng: Rng,
    events_llm: list[str],
    events_tech: list[str],
) -> tuple[BurtStats, str]:
    if any(_template(e).tags and "no_flee" in _template(e).tags
           for e in _alive(combat)):
        raise ValueError("нельзя сбежать от дракона")

    roll = rng()
    first = _alive(combat)[0]
    t = _template(first)

    if roll in (3, 4):
        total_incoming = 0
        for enemy in _alive(combat):
            hit_roll = rng()
            res = dice.resolve_flee(
                roll,
                incoming_min=t.damage_min,
                incoming_max=t.damage_max,
                hit_roll=hit_roll,
            )
            total_incoming += res.incoming_damage
            events_tech.append(
                f"flee hit_roll vs {enemy.id}: {hit_roll} "
                f"→ {res.incoming_damage}"
            )
        events_tech.append(f"flee roll={roll} escaped=True")
        events_llm.append("Ты сбежал.")
        return replace(burt, hp=_clamp_hp(burt.hp - total_incoming)), "burt_fled"

    res = dice.resolve_flee(
        roll,
        incoming_min=t.damage_min,
        incoming_max=t.damage_max,
        counter_min=t.damage_min,
        counter_max=t.damage_max,
    )
    events_tech.append(
        f"flee roll={roll} escaped={res.escaped} "
        f"incoming={res.incoming_damage} counter={res.counter_damage}"
    )

    if res.escaped:
        if res.counter_damage:
            target = _alive(combat)[0]
            target.hp -= res.counter_damage
            if target.hp <= 0:
                _kill(target)
        events_llm.append("Ты сбежал.")
        return replace(burt, hp=_clamp_hp(burt.hp - res.incoming_damage)), "burt_fled"

    events_llm.append("Failed to flee.")
    return replace(burt, hp=_clamp_hp(burt.hp - res.incoming_damage)), "ongoing"


def _burt_cast(
    combat: CombatState,
    burt: BurtStats,
    rng: Rng,
    events_llm: list[str],
    events_tech: list[str],
) -> BurtStats:
    """Burt casts a spell (§9): 1 MP, damage 3-6, no self-penalty.

    All spells are mechanically identical. Target is the first living
    enemy; there is no target selection in the cast menu.
    """
    if not burt.spells_available:
        raise ValueError("spells not available")
    if burt.mp < 1:
        raise ValueError("not enough MP to cast (need 1)")

    alive = _alive(combat)
    if not alive:
        raise ValueError("no living targets to cast at")

    target = alive[0]
    burt = replace(burt, mp=burt.mp - 1)

    roll = rng()
    result = dice.resolve_attack(
        roll,
        burt.cast_damage_min,
        burt.cast_damage_max,
        master=burt.cast_master,
        modifier=burt.cast_modifier,
    )
    events_tech.append(
        f"burt cast at {target.id}: roll={roll} hit={result.hit} "
        f"dmg={result.damage} mp={burt.mp}"
    )

    name = _template(target).name
    if result.hit:
        target.hp -= result.damage
        if target.hp <= 0:
            _kill(target)
            events_llm.append(f"Твоё заклинание убивает {name}.")
        else:
            events_llm.append(f"Твоё заклинание попадает в {name}.")
    else:
        events_llm.append(f"Твоё заклинание промахнулось по {name}.")

    return burt


# ─── Enemy turn ────────────────────────────────────────────

def _try_cast(
    enemy: EnemyInstance,
    template: Enemy,
    burt: BurtStats,
    rng: Rng,
    events_llm: list[str],
    events_tech: list[str],
) -> tuple[BurtStats, bool]:
    has_spell = (
        template.spell_damage_min is not None
        and template.spell_damage_max is not None
    )
    if not has_spell or enemy.mp < template.spell_cost:
        return burt, False

    enemy.mp -= template.spell_cost
    roll = rng()
    attack = dice.resolve_attack(
        roll, template.spell_damage_min, template.spell_damage_max,
    )
    events_tech.append(
        f"{enemy.id} try_cast: roll={roll} hit={attack.hit} "
        f"dmg={attack.damage} mp={enemy.mp}"
    )
    if not attack.hit:
        events_llm.append(f"{template.name} missed with a spell.")
        return burt, True
    events_llm.append(f"{template.name} метает огонь.")
    return replace(burt, hp=_clamp_hp(burt.hp - attack.damage)), True


def _try_melee(
    enemy: EnemyInstance,
    template: Enemy,
    burt: BurtStats,
    rng: Rng,
    events_llm: list[str],
    events_tech: list[str],
) -> BurtStats:
    roll = rng()
    modifier = -1 if "staff_penalty" in template.tags else 0
    attack = dice.resolve_attack(
        roll, template.damage_min, template.damage_max,
        master=0, modifier=modifier,
    )
    events_tech.append(
        f"{enemy.id} try_melee: roll={roll} modifier={modifier} "
        f"hit={attack.hit} dmg={attack.damage}"
    )
    if not attack.hit:
        events_llm.append(f"{template.name} промахнулся.")
        return burt
    events_llm.append(f"{template.name} попадает в тебя.")
    return replace(burt, hp=_clamp_hp(burt.hp - attack.damage))


def _enemy_spell(
    enemy: EnemyInstance,
    template: Enemy,
    burt: BurtStats,
    rng: Rng,
    block_roll: Optional[int],
    events_llm: list[str],
    events_tech: list[str],
) -> BurtStats:
    spell_min = template.spell_damage_min
    spell_max = template.spell_damage_max

    enemy.mp -= template.spell_cost
    attack_roll = rng()
    attack = dice.resolve_attack(attack_roll, spell_min, spell_max)

    if block_roll is not None:
        block = dice.resolve_block(
            block_roll, spell_min, spell_max,
            counter_min=spell_min, counter_max=spell_max,
        )
        events_tech.append(
            f"{enemy.id} spell vs block: "
            f"attack={attack_roll} hit={attack.hit} "
            f"block_roll={block_roll} "
            f"incoming={block.incoming_damage} "
            f"self_penalty={block.self_penalty_hp} "
            f"counter={block.counter_damage}"
        )
        outgoing_damage = block.incoming_damage if attack.hit else 0
        if block.counter_damage:
            enemy.hp -= block.counter_damage
            if enemy.hp <= 0:
                _kill(enemy)
        events_llm.append(f"{template.name} метает огонь, ты блокируешь.")
        return replace(
            burt,
            hp=_clamp_hp(burt.hp - outgoing_damage - block.self_penalty_hp),
        )

    events_tech.append(
        f"{enemy.id} spell: roll={attack_roll} hit={attack.hit} "
        f"dmg={attack.damage} mp={enemy.mp}"
    )
    if not attack.hit:
        events_llm.append(f"{template.name} промахнулся огнём.")
        return burt
    events_llm.append(f"{template.name} метает огонь.")
    return replace(burt, hp=_clamp_hp(burt.hp - attack.damage))


def _enemy_melee(
    enemy: EnemyInstance,
    template: Enemy,
    burt: BurtStats,
    rng: Rng,
    block_roll: Optional[int],
    events_llm: list[str],
    events_tech: list[str],
) -> BurtStats:
    if block_roll is not None:
        block = dice.resolve_block(
            block_roll,
            template.damage_min,
            template.damage_max,
            counter_min=template.damage_min,
            counter_max=template.damage_max,
        )
        events_tech.append(
            f"block vs {enemy.id}: roll={block_roll} "
            f"incoming={block.incoming_damage} "
            f"self_penalty={block.self_penalty_hp} "
            f"counter={block.counter_damage}"
        )
        if block.counter_damage:
            enemy.hp -= block.counter_damage
            if enemy.hp <= 0:
                _kill(enemy)
        events_llm.append(f"{template.name} атакует, ты блокируешь.")
        return replace(
            burt,
            hp=_clamp_hp(burt.hp - block.incoming_damage - block.self_penalty_hp),
        )

    roll = rng()
    modifier = -1 if "staff_penalty" in template.tags else 0
    attack = dice.resolve_attack(
        roll, template.damage_min, template.damage_max,
        master=0, modifier=modifier,
    )
    events_tech.append(
        f"{enemy.id} attack: roll={roll} modifier={modifier} "
        f"hit={attack.hit} dmg={attack.damage}"
    )
    if not attack.hit:
        events_llm.append(f"{template.name} промахнулся.")
        return burt
    events_llm.append(f"{template.name} попадает в тебя.")
    return replace(burt, hp=_clamp_hp(burt.hp - attack.damage))


def _enemy_turn(
    enemy: EnemyInstance,
    burt: BurtStats,
    rng: Rng,
    block_roll: Optional[int],
    events_llm: list[str],
    events_tech: list[str],
) -> BurtStats:
    template = _template(enemy)

    if template.spell_damage_min is not None and enemy.mp > 0:
        return _enemy_spell(
            enemy, template, burt, rng, block_roll, events_llm, events_tech,
        )

    use_breath = (
        template.breath_max > 0
        and enemy.turns_taken % 3 == 0
        and enemy.breaths_used < template.breath_max
    )
    if use_breath:
        enemy.breaths_used += 1
        roll = rng()
        attack = dice.resolve_attack(
            roll,
            template.breath_damage_min,
            template.breath_damage_max,
        )
        events_tech.append(
            f"{enemy.id} breath: roll={roll} hit={attack.hit} "
            f"dmg={attack.damage}"
        )
        if not attack.hit:
            events_llm.append("Дракон промахнулся дыханием.")
            return burt
        events_llm.append("Дракон дышит огнём.")
        return replace(burt, hp=_clamp_hp(burt.hp - attack.damage))

    return _enemy_melee(
        enemy, template, burt, rng, block_roll, events_llm, events_tech,
    )


# ─── Combat opening (free strike) ──────────────────────────

def resolve_free_strike(
    combat: CombatState,
    burt: BurtStats,
    rng: Rng,
    opening_text: str = "Засада!",
) -> RoundResult:
    """Step 0 of combat: enemy free strike on ambush (§23).

    The orchestrator MUST call this right after start_combat(), on the
    same step where combat was triggered — before printing the combat
    menu and before the LLM narration. That way the step log reads
    "[COMBAT] / Ambush! / wolf hits you." and the following Burt action
    produces only its own exchange.

    No round is consumed: combat.round stays 1 and it is Burt's turn.
    Idempotent — a no-op when initiative is Burt's or the free strike
    is already done, so calling it twice cannot deal damage twice.
    Consumes exactly the same rng rolls as the old inline free strike.

    opening_text is the first LLM event. Monsters keep the default
    "Ambush!"; the NPC orchestrator passes "The guard attacks!" and
    similar lines (§34).
    """
    events_llm: list[str] = []
    events_tech: list[str] = []

    if not combat.active or combat.free_strike_done:
        return RoundResult(combat=combat, burt=burt, outcome="ongoing")

    events_llm.append(opening_text)
    for enemy in _alive(combat):
        if burt.hp <= 0:
            break
        burt = _enemy_turn(
            enemy, burt, rng, block_roll=None,
            events_llm=events_llm, events_tech=events_tech,
        )
    combat.free_strike_done = True

    if burt.hp <= 0:
        combat.active = False
        return RoundResult(
            combat=combat, burt=burt,
            events_llm=events_llm, events_tech=events_tech,
            outcome="burt_died",
        )

    return RoundResult(
        combat=combat, burt=burt,
        events_llm=events_llm, events_tech=events_tech,
        outcome="ongoing",
    )


def open_combat(
    enemy_keys: list[str],
    initiative: str,
    burt: BurtStats,
    rng: Rng,
    opening_text: str = "Засада!",
) -> RoundResult:
    """start_combat() + free strike in one call.

    Convenience entry point for the orchestrator: emit "[COMBAT]", then
    result.events_llm, then handle result.outcome ("burt_died" means the
    ambush killed Burt and no menu must be shown), then inject the menu.
    opening_text is forwarded to resolve_free_strike().
    """
    combat = start_combat(enemy_keys, initiative)
    return resolve_free_strike(combat, burt, rng, opening_text)


# ─── Round ─────────────────────────────────────────────────

def resolve_round(
    combat: CombatState,
    burt: BurtStats,
    action: str,
    target_id: Optional[str],
    rng: Rng,
) -> RoundResult:
    events_llm: list[str] = []
    events_tech: list[str] = []

    if not combat.active:
        return RoundResult(combat=combat, burt=burt, outcome="ongoing")

    # Free strike belongs to combat opening (resolve_free_strike), which
    # the orchestrator calls before the menu. Fallback for legacy callers
    # only: keeps the old behaviour instead of silently losing the ambush.
    if combat.initiative == "enemy" and not combat.free_strike_done:
        events_tech.append(
            "free strike fallback: combat was not opened via "
            "open_combat/resolve_free_strike"
        )
        opening = resolve_free_strike(combat, burt, rng)
        burt = opening.burt
        events_llm.extend(opening.events_llm)
        events_tech.extend(opening.events_tech)
        if opening.outcome == "burt_died":
            return RoundResult(
                combat=combat, burt=burt,
                events_llm=events_llm, events_tech=events_tech,
                outcome="burt_died",
            )

    # Burt's turn.
    outcome = "ongoing"
    block_chosen = False

    if action == "attack":
        if target_id is None:
            raise ValueError("target_id is required for attack")
        burt = _burt_attack(
            combat, burt, target_id, rng, events_llm, events_tech,
        )
    elif action == "block":
        block_chosen = True
        _burt_block(events_llm, events_tech)
    elif action == "flee":
        burt, outcome = _burt_flee(
            combat, burt, rng, events_llm, events_tech,
        )
    elif action == "cast":
        burt = _burt_cast(
            combat, burt, rng, events_llm, events_tech,
        )
    else:
        raise ValueError(f"unknown action: {action!r}")

    # From here on Burt's action really happened (attack/block/flee/cast).
    burt_acted = True

    if outcome == "burt_fled":
        combat.active = False
        return RoundResult(
            combat=combat, burt=burt,
            events_llm=events_llm, events_tech=events_tech,
            outcome="burt_fled", burt_acted=burt_acted,
        )

    if not _alive(combat):
        combat.active = False
        return RoundResult(
            combat=combat, burt=burt,
            events_llm=events_llm, events_tech=events_tech,
            outcome="burt_won", burt_acted=burt_acted,
        )

    if action == "flee":
        for enemy in _alive(combat):
            if burt.hp <= 0:
                break
            t = _template(enemy)
            has_spell = (
                t.spell_damage_min is not None
                and t.spell_damage_max is not None
            )
            if has_spell and enemy.mp >= t.spell_cost:
                burt, _ = _try_cast(
                    enemy, t, burt, rng, events_llm, events_tech,
                )
            else:
                burt = _try_melee(
                    enemy, t, burt, rng, events_llm, events_tech,
                )
                enemy.turns_taken += 1

    if action != "flee":
        for enemy in _alive(combat):
            if burt.hp <= 0:
                break
            block_roll = rng() if block_chosen else None
            burt = _enemy_turn(
                enemy, burt, rng, block_roll=block_roll,
                events_llm=events_llm, events_tech=events_tech,
            )
            enemy.turns_taken += 1

    # Result.
    if burt.hp <= 0:
        combat.active = False
        return RoundResult(
            combat=combat, burt=burt,
            events_llm=events_llm, events_tech=events_tech,
            outcome="burt_died", burt_acted=burt_acted,
        )

    if not _alive(combat):
        combat.active = False
        return RoundResult(
            combat=combat, burt=burt,
            events_llm=events_llm, events_tech=events_tech,
            outcome="burt_won", burt_acted=burt_acted,
        )

    combat.round += 1
    return RoundResult(
        combat=combat, burt=burt,
        events_llm=events_llm, events_tech=events_tech,
        outcome="ongoing", burt_acted=burt_acted,
    )