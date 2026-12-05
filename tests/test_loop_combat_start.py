"""Tests for combat start in loop.py — O1/O2/O3/O4.

Covered:
- _start_combat: writes hidden["combat"], sets current_mode, returns report.
- Movement roll (§10): 1-2 fail (stay), 3-6 pass.
- On-entry encounter (§23, O1): dangerous 1-2 attack, 3-6 quiet;
  thicket -> ambush; safe -> no encounter.
- New node generation via world.enter_node (§17).
- Combat report appears in events on start.
- O4 deferred: no attack_* in exploring menu.

All docstrings/comments in English. No Cyrillic literals.
"""

import pytest

from burt.loop import (
    Action, ActionResult, build_menu, execute_action,
    _start_combat, _maybe_start_combat_on_enter,
    _enter_new_node, _handle_movement_failure,
    CombatStart,
)
from burt.combat import start_combat
from burt.bestiary import ENEMIES
from burt import world


# ─── Helpers ───────────────────────────────────────────────

def make_state():
    """Base state: exploring, world-graph start, ready for go_."""
    from burt import world
    return {
        "visible": {
            "hp": 10, "hp_max": 10, "mp": 3, "mp_max": 3,
            "eat": True, "sleep_counter": 5, "date": "1 day",
            "effects": [],
            "location": {
                "name": "Crossroads",
                "exits": ["north", "east", "south", "west"],
            },
            "inventory": [], "wallet": {"coin": 50},
            "skills_visible": [],
        },
        "hidden": {
            "current_mode": "exploring",
            "current_node_id": "start",
            "location_graph": world.create_start_graph(),
            "combat": None,
            "hp_raw": 10, "mp_raw": 3,
            "spells": {"element": None, "alignment": None},
            "step": 0, "day": 1,
        },
    }


def _seq_rng(values):
    """rng returning values in order; stays on the last one.

    Values must be non-empty. Each call advances, last value repeats.
    """
    values = list(values)
    if not values:
        raise ValueError("_seq_rng needs at least one value")
    state = {"i": 0}

    def _rng():
        i = min(state["i"], len(values) - 1)
        state["i"] += 1
        return values[i]

    return _rng


def _start_node_exits(st):
    """Convenience: get exit -> id mapping of the start node."""
    return st["hidden"]["location_graph"]["start"]["exits"]


# ─── TestStartCombat ───────────────────────────────────────

class TestStartCombat:
    def test_writes_hidden_combat(self):
        st = make_state()
        _start_combat(["wolf"], "enemy", st["hidden"], st["visible"], _seq_rng([1]))
        assert st["hidden"]["combat"] is not None
        assert st["hidden"]["combat"]["enemies"][0]["key"] == "wolf"

    def test_sets_current_mode_combat(self):
        st = make_state()
        _start_combat(["wolf"], "enemy", st["hidden"], st["visible"], _seq_rng([1]))
        assert st["hidden"]["current_mode"] == "combat"

    def test_returns_combat_report(self):
        st = make_state()
        result = _start_combat(
            ["wolf"], "enemy", st["hidden"], st["visible"], _seq_rng([1]),
        )
        assert isinstance(result, CombatStart)
        combined = "\n".join(result.events)
        assert "[COMBAT]" in combined
        assert "волк" in combined.lower()

    def test_initiative_enemy_preserved(self):
        st = make_state()
        _start_combat(["wolf"], "enemy", st["hidden"], st["visible"], _seq_rng([1]))
        assert st["hidden"]["combat"]["initiative"] == "enemy"
        # enemy initiative -> free strike already resolved in _start_combat.
        assert st["hidden"]["combat"]["free_strike_done"] is True

    def test_initiative_burt_preserved(self):
        st = make_state()
        _start_combat(["wolf"], "burt", st["hidden"], st["visible"], _seq_rng([1]))
        assert st["hidden"]["combat"]["initiative"] == "burt"
        assert st["hidden"]["combat"]["free_strike_done"] is True

    def test_empty_enemy_keys_raises(self):
        st = make_state()
        with pytest.raises(ValueError):
            _start_combat([], "enemy", st["hidden"], st["visible"], _seq_rng([1]))


class TestStartCombatTz10:
    """TZ-10: cap spawn to 1 enemy while Burt level < 5."""

    def _run(self, visible_level, enemy_keys):
        st = make_state()
        if visible_level is not None:
            st["visible"]["level"] = visible_level
        _start_combat(enemy_keys, "enemy", st["hidden"], st["visible"], _seq_rng([1]))
        return st["hidden"]["combat"]["enemies"]

    def test_spawn_capped_at_level_1(self):
        enemies = self._run(1, ["wolf", "wolf", "wolf"])
        assert len(enemies) == 1
        assert enemies[0]["key"] == "wolf"

    def test_spawn_capped_at_level_4(self):
        enemies = self._run(4, ["goblin", "goblin", "goblin"])
        assert len(enemies) == 1
        assert enemies[0]["key"] == "goblin"

    def test_spawn_uncapped_at_level_5(self):
        enemies = self._run(5, ["wolf", "wolf", "wolf"])
        assert len(enemies) == 3
        assert all(e["key"] == "wolf" for e in enemies)

    def test_spawn_capped_preserves_first(self):
        enemies = self._run(1, ["wolf", "goblin", "wolf"])
        assert len(enemies) == 1
        assert enemies[0]["key"] == "wolf"

    def test_spawn_single_enemy_unchanged(self):
        enemies = self._run(1, ["wolf"])
        assert len(enemies) == 1
        assert enemies[0]["key"] == "wolf"

    def test_spawn_empty_level_uses_default(self):
        # no "level" in visible -> default 1 < 5 -> capped to 1
        enemies = self._run(None, ["wolf", "wolf"])
        assert len(enemies) == 1
        assert enemies[0]["key"] == "wolf"


class TestTz10EncounterConsistency:
    """TZ-10: reveal/menu/combat must agree (single enemy at lvl<5)."""

    def test_pending_encounter_capped_at_level_4(self):
        st = make_state()
        st["visible"]["level"] = 4
        # forest roll=1 -> spawn_random: type=4 (wolf), size=2 (pack of 2 wolves).
        rng = _seq_rng([1, 4, 2])
        result = _maybe_start_combat_on_enter(
            "forest", st["hidden"], st["visible"], rng,
        )
        assert result is None
        pe = st["hidden"]["pending_encounter"]
        assert isinstance(pe, dict)
        assert pe["enemy_keys"] == ["wolf"]  # capped to 1

    def test_ambush_capped_at_level_4(self):
        st = make_state()
        st["visible"]["level"] = 4
        # ambush: type=1 (wolf), size=1 (3 wolves) -> capped to 1 in combat.
        rng = _seq_rng([1, 1])
        _maybe_start_combat_on_enter(
            "thicket", st["hidden"], st["visible"], rng,
        )
        assert st["hidden"]["current_mode"] == "combat"
        assert len(st["hidden"]["combat"]["enemies"]) == 1
        assert st["hidden"]["combat"]["enemies"][0]["key"] == "wolf"

    def test_ambush_uncapped_at_level_5(self):
        st = make_state()
        st["visible"]["level"] = 5
        rng = _seq_rng([1, 1])
        _maybe_start_combat_on_enter(
            "thicket", st["hidden"], st["visible"], rng,
        )
        assert len(st["hidden"]["combat"]["enemies"]) == 3


# ─── TestMovementRoll ──────────────────────────────────────

class TestMovementRoll:
    # Start node has preset neighbours (all typed, entered=False):
    #   north -> road, east -> thicket, south -> forest, west -> river.
    # We use north (road) here: safe -> no encounter on entry.

    def test_roll_1_stays_in_place(self):
        st = make_state()
        execute_action(
            Action("go_north", "Go"), st,
            rng=_seq_rng([1]),
        )
        assert st["hidden"]["current_node_id"] == "start"
        assert st["hidden"]["step"] == 1

    def test_roll_2_stays_in_place(self):
        st = make_state()
        execute_action(
            Action("go_north", "Go"), st,
            rng=_seq_rng([2]),
        )
        assert st["hidden"]["current_node_id"] == "start"
        assert st["hidden"]["step"] == 1

    def test_roll_3_moves(self):
        st = make_state()
        execute_action(
            Action("go_north", "Go"), st,
            rng=_seq_rng([3, 4, 4, 4, 4]),
        )
        assert st["hidden"]["current_node_id"] != "start"

    def test_roll_4_moves(self):
        st = make_state()
        execute_action(
            Action("go_north", "Go"), st,
            rng=_seq_rng([4, 4, 4, 4, 4]),
        )
        assert st["hidden"]["current_node_id"] != "start"

    def test_roll_5_moves(self):
        st = make_state()
        execute_action(
            Action("go_north", "Go"), st,
            rng=_seq_rng([5, 4, 4, 4, 4]),
        )
        assert st["hidden"]["current_node_id"] != "start"

    def test_roll_6_moves(self):
        st = make_state()
        execute_action(
            Action("go_north", "Go"), st,
            rng=_seq_rng([6, 4, 4, 4, 4]),
        )
        assert st["hidden"]["current_node_id"] != "start"


# ─── TestOnEntryEncounter ──────────────────────────────────

class TestOnEntryEncounter:
    # South -> forest (dangerous). rng seq:
    #   [move, count, dirs, type, size, encounter_roll, ...]
    # East -> thicket (ambush). rng seq:
    #   [move, count, dirs, type, size, ambush_type, ambush_size]

    def test_forest_encounter_roll_1_creates_pending(self):
        st = make_state()
        # Tutorial gate: level 2+ restores the normal table.
        st["visible"]["level"] = 2
        # move=4, node rolls=4,4,4,4, encounter=1 -> attack,
        # spawn_random: type=4 (wolf), size=6 (1 wolf).
        rng = _seq_rng([4, 4, 4, 4, 4, 1, 4, 6])
        result = execute_action(Action("go_south", "Go"), st, rng=rng)
        # TZ-9: no immediate combat, pending_encounter created
        assert st["hidden"]["current_mode"] == "exploring"
        assert st["hidden"]["combat"] is None
        pe = st["hidden"]["pending_encounter"]
        assert isinstance(pe, dict)
        assert pe["enemy_keys"] == ["wolf"]
        assert st["hidden"]["encounter_revealed"] is False

    def test_forest_encounter_roll_2_creates_pending(self):
        st = make_state()
        rng = _seq_rng([4, 4, 4, 4, 4, 2, 4, 6])
        execute_action(Action("go_south", "Go"), st, rng=rng)
        # TZ-9: pending created, no immediate combat
        assert st["hidden"]["current_mode"] == "exploring"
        pe = st["hidden"]["pending_encounter"]
        assert isinstance(pe, dict)

    def test_forest_encounter_roll_3_quiet(self):
        st = make_state()
        rng = _seq_rng([4, 4, 4, 4, 4, 3])
        execute_action(Action("go_south", "Go"), st, rng=rng)
        assert st["hidden"]["current_mode"] == "exploring"
        assert st["hidden"]["combat"] is None

    def test_forest_encounter_roll_4_quiet(self):
        st = make_state()
        rng = _seq_rng([4, 4, 4, 4, 4, 4])
        execute_action(Action("go_south", "Go"), st, rng=rng)
        assert st["hidden"]["current_mode"] == "exploring"

    def test_thicket_always_ambush(self):
        st = make_state()
        # TZ-10: level 5 -> uncapped, keep full pack (thicket ambush mechanics).
        st["visible"]["level"] = 5
        # move=4, node rolls=4,4,4,4, ambush: type=1 (wolf), size=1 (3 wolves).
        rng = _seq_rng([4, 4, 4, 4, 4, 1, 1])
        result = execute_action(Action("go_east", "Go"), st, rng=rng)
        assert st["hidden"]["current_mode"] == "combat"
        assert st["hidden"]["combat"]["initiative"] == "enemy"
        assert len(st["hidden"]["combat"]["enemies"]) == 3
        assert any("[COMBAT]" in ev for ev in result.events)

    def test_river_no_encounter(self):
        """River is safe: _maybe_start_combat_on_enter returns None."""
        st = make_state()
        result = _maybe_start_combat_on_enter(
            "river", st["hidden"], st["visible"], lambda: 1,
        )
        assert result is None
        assert st["hidden"]["current_mode"] == "exploring"
        assert st["hidden"]["combat"] is None

    def test_village_no_encounter(self):
        st = make_state()
        result = _maybe_start_combat_on_enter(
            "village", st["hidden"], st["visible"], lambda: 1,
        )
        assert result is None
        assert st["hidden"]["current_mode"] == "exploring"


# ─── TestNewNodeGeneration ─────────────────────────────────

class TestNewNodeGeneration:
    def test_new_node_gets_type(self):
        st = make_state()
        south_id = _start_node_exits(st)["south"]
        st["hidden"]["location_graph"][south_id]["type"] = None
        # move=4, count=4, dirs=4, type=1 (forest), size=4, encounter=3.
        rng = _seq_rng([4, 4, 4, 1, 4, 3])
        execute_action(Action("go_south", "Go"), st, rng=rng)
        assert st["hidden"]["location_graph"][south_id]["type"] == "forest"

    def test_new_node_gets_exits(self):
        st = make_state()
        south_id = _start_node_exits(st)["south"]
        st["hidden"]["location_graph"][south_id]["type"] = None
        # count=6 -> 4 exits (all directions); back edge (south) is
        # already occupied -> only 3 new neighbours get linked.
        rng = _seq_rng([4, 6, 1, 1, 4, 3])
        execute_action(Action("go_south", "Go"), st, rng=rng)
        node = st["hidden"]["location_graph"][south_id]
        linked = [d for d, t in node["exits"].items() if t]
        assert len(linked) >= 2  # back edge + at least one new

    def test_enter_new_node_raises_on_already_entered(self):
        st = make_state()
        graph = st["hidden"]["location_graph"]
        start_node = graph["start"]
        assert start_node["entered"] is True
        with pytest.raises(ValueError):
            _enter_new_node(graph, "start", lambda: 4)

    def test_enter_new_node_with_roll_type_5_does_not_crash(self):
        """roll_type=5 needs roll_size in 1..3; our helper normalizes."""
        st = make_state()
        graph = st["hidden"]["location_graph"]
        south_id = _start_node_exits(st)["south"]
        # Reset node to be new.
        graph[south_id]["type"] = None
        graph[south_id]["entered"] = False
        # rng: count=4, dirs=4, type=5, size_roll=4 -> normalized to 1..3.
        rng = _seq_rng([4, 4, 5, 4])
        _enter_new_node(graph, south_id, rng)
        assert graph[south_id]["type"] in ("swamp", "river", "road")
        assert graph[south_id]["entered"] is True


# ─── TestCombatReportInEvents ──────────────────────────────

class TestCombatReportInEvents:
    def test_pending_encounter_created_on_forest_entry(self):
        st = make_state()
        # South -> forest, encounter roll=1.
        rng = _seq_rng([4, 4, 4, 4, 4, 1, 4, 6])
        result = execute_action(Action("go_south", "Go"), st, rng=rng)
        # TZ-9: no [COMBAT] in events, pending created
        combat_events = [ev for ev in result.events if "[COMBAT]" in ev]
        assert len(combat_events) == 0
        pe = st["hidden"]["pending_encounter"]
        assert isinstance(pe, dict)

    def test_combat_mode_persists_after_attack(self):
        # Use thicket ambush (still starts combat immediately)
        st = make_state()
        rng = _seq_rng([4, 4, 4, 4, 4, 1, 1])
        execute_action(Action("go_east", "Go"), st, rng=rng)
        assert st["hidden"]["current_mode"] == "combat"
        # One round of block (rng=5: enemy misses) -> still combat.
        execute_action(Action("block", "Block"), st, rng=lambda: 5)
        assert st["hidden"]["current_mode"] == "combat"


# ─── TestTodos ─────────────────────────────────────────────

class TestTodos:
    def test_no_attack_in_exploring_menu(self):
        """O4 deferred: Burt does not initiate combat from exploring."""
        st = make_state()
        keys = [a.key for a in build_menu(st["visible"], st)]
        assert not any(k.startswith("attack_") for k in keys)

    def test_movement_failure_returns_result_and_increments_step(self):
        st = make_state()
        result = _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"], lambda: 1,
        )
        assert isinstance(result, ActionResult)
        assert st["hidden"]["step"] == 1
        assert len(result.events) >= 1

    def test_movement_failure_bad_returns_result(self):
        st = make_state()
        result = _handle_movement_failure(
            "north", "fail_bad", st["hidden"], st["visible"], lambda: 1,
        )
        assert isinstance(result, ActionResult)
        assert st["hidden"]["step"] == 1


# ─── TestMicroLocation ─────────────────────────────────────

class TestMicroLocation:
    """Tests for micro-location on movement failure (§11)."""

    def test_movement_failure_creates_micro_location(self):
        st = make_state()
        result = _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"], lambda: 1,
        )
        micro = st["hidden"].get("micro_location")
        assert micro is not None
        assert micro["active"] is True
        assert micro["source_node"] == "start"
        assert micro["direction"] == "north"

    def test_movement_failure_applies_damage(self):
        st = make_state()
        # stone event (roll=1) -> 1d6, tree (roll=2) -> 2d6, etc.
        st["visible"]["hp"] = 10
        result = _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"],
            lambda: 1,  # stone
        )
        assert st["visible"]["hp"] < 10  # damage applied
        assert st["hidden"]["hp_raw"] == st["visible"]["hp"]

    def test_movement_failure_stores_event_type(self):
        st = make_state()
        # roll=1 -> stone, roll=2 -> tree, roll=3 -> lightning, roll=4 -> god_wrath
        for roll, expected in [(1, "stone"), (2, "tree"), (3, "lightning"), (4, "god_wrath")]:
            st = make_state()
            _handle_movement_failure(
                "north", "fail", st["hidden"], st["visible"],
                lambda r=roll: r,
            )
            assert st["hidden"]["micro_location"]["event_type"] == expected

    def test_movement_failure_stores_target_node(self):
        st = make_state()
        north_id = _start_node_exits(st)["north"]
        _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"], lambda: 1,
        )
        assert st["hidden"]["micro_location"]["target_node"] == north_id

    def test_go_back_returns_to_source(self):
        st = make_state()
        _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"], lambda: 1,
        )
        north_id = _start_node_exits(st)["north"]
        execute_action(Action("go_back", "Back"), st, rng=lambda: 1)
        assert st["hidden"]["current_node_id"] == "start"
        assert st["hidden"]["micro_location"]["active"] is False

    def test_go_back_increments_step(self):
        st = make_state()
        _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"], lambda: 1,
        )
        step_before = st["hidden"]["step"]
        execute_action(Action("go_back", "Back"), st, rng=lambda: 1)
        assert st["hidden"]["step"] == step_before + 1

    def test_go_forward_moves_to_target(self):
        st = make_state()
        north_id = _start_node_exits(st)["north"]
        # Pre-generate the north node so forward works
        graph = st["hidden"]["location_graph"]
        if not graph[north_id].get("entered", False):
            world.enter_node(graph, north_id, 4, 4, 4, 4)
        _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"], lambda: 1,
        )
        execute_action(Action("go_forward", "Forward"), st, rng=lambda: 1)
        assert st["hidden"]["current_node_id"] == north_id
        assert st["hidden"]["micro_location"]["active"] is False

    def test_go_forward_increments_step(self):
        st = make_state()
        north_id = _start_node_exits(st)["north"]
        graph = st["hidden"]["location_graph"]
        if not graph[north_id].get("entered", False):
            world.enter_node(graph, north_id, 4, 4, 4, 4)
        _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"], lambda: 1,
        )
        step_before = st["hidden"]["step"]
        execute_action(Action("go_forward", "Forward"), st, rng=lambda: 1)
        assert st["hidden"]["step"] == step_before + 1

    def test_build_menu_shows_micro_exits(self):
        st = make_state()
        _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"], lambda: 1,
        )
        actions = build_menu(st["visible"], st)
        keys = [a.key for a in actions]
        assert "go_back" in keys
        assert "go_forward" in keys
        assert "osmotret" not in keys
        assert len([k for k in keys if k.startswith("go_")]) == 2

    def test_go_back_without_micro_location_returns_error(self):
        st = make_state()
        result = execute_action(
            Action("go_back", "Back"), st, rng=lambda: 1,
        )
        assert len(result.events) >= 1
        assert "микролокации" in result.events[0].lower()

    def test_go_forward_without_micro_location_returns_error(self):
        st = make_state()
        result = execute_action(
            Action("go_forward", "Forward"), st, rng=lambda: 1,
        )
        assert len(result.events) >= 1
        assert "микролокации" in result.events[0].lower()

    def test_go_back_updates_location_name(self):
        st = make_state()
        _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"], lambda: 1,
        )
        execute_action(Action("go_back", "Back"), st, rng=lambda: 1)
        # Should be back at start node name
        assert st["visible"]["location"]["name"] == "Перекрёсток"

    def test_movement_failure_event_in_result(self):
        st = make_state()
        result = _handle_movement_failure(
            "north", "fail", st["hidden"], st["visible"], lambda: 1,
        )
        # Event message should contain direction and event type
        assert len(result.events) >= 1
        assert "north" in result.events[0]
        assert "stone" in result.events[0]

    def test_god_wrath_damage_uses_level(self):
        from burt.dice import resolve_micro_event, calculate_micro_damage
        # roll=4 -> god_wrath, level=5 -> flat_damage=5
        event = resolve_micro_event(4, level=5)
        assert event.event_type == "god_wrath"
        damage = calculate_micro_damage(event, lambda: 0)  # rng not called (flat)
        assert damage == 5

    def test_stone_damage_flat(self):
        from burt.dice import resolve_micro_event, calculate_micro_damage
        event = resolve_micro_event(1, level=1)
        assert event.event_type == "stone"
        assert event.damage_min == 1
        assert event.damage_max == 2
        # flat 1-2: 1+(rng-1)%2 → rng=1→1, rng=2→2, rng=3→1, rng=4→2
        assert calculate_micro_damage(event, lambda: 1) == 1
        assert calculate_micro_damage(event, lambda: 4) == 2

    def test_tree_damage_flat(self):
        from burt.dice import resolve_micro_event, calculate_micro_damage
        event = resolve_micro_event(2, level=1)
        assert event.event_type == "tree"
        assert event.damage_min == 2
        assert event.damage_max == 3
        # flat 2-3: 2+(rng-1)%2 → rng=1→2, rng=2→3, rng=3→2, rng=4→3
        assert calculate_micro_damage(event, lambda: 1) == 2
        assert calculate_micro_damage(event, lambda: 4) == 3

    def test_lightning_damage_flat(self):
        from burt.dice import resolve_micro_event, calculate_micro_damage
        event = resolve_micro_event(3, level=1)
        assert event.event_type == "lightning"
        assert event.damage_min == 3
        assert event.damage_max == 4
        # flat 3-4: 3+(rng-1)%2 → rng=1→3, rng=2→4, rng=3→3, rng=4→4
        assert calculate_micro_damage(event, lambda: 1) == 3
        assert calculate_micro_damage(event, lambda: 2) == 4


# ---------------------------------------------------------------------
# TZ-7: go_forward initializes unentered target node
# ---------------------------------------------------------------------


def _setup_micro_for_go_forward(st, target_id, target_type=None,
                                target_entered=False):
    """Set up micro_location pointing to target_id with back-edge south."""
    g = st["hidden"]["location_graph"]
    if target_id not in g:
        g[target_id] = world._empty_node(target_type, target_entered)
        g[target_id]["exits"]["south"] = "start"
        g["start"]["exits"]["north"] = target_id
    st["hidden"]["micro_location"] = {
        "active": True,
        "source_node": "start",
        "target_node": target_id,
        "direction": "north",
        "event_type": "trap",
        "damage": 0,
    }
    return st


class TestGoForwardInitTZ7:
    """TZ-7: go_forward must initialize unentered target nodes."""

    def test_go_forward_initializes_unentered_target(self):
        """Unentered target (type=None): _enter_new_node runs, type set,
        exits > back-edge, name readable."""
        st = _setup_micro_for_go_forward(
            make_state(), "node_5", target_type=None, target_entered=False,
        )
        # _enter_new_node: 4 rng (count, dirs, type, size)
        # _maybe_start_combat_on_enter: 1 rng (field encounter roll)
        rng = _seq_rng([5, 4, 3, 4, 5])
        # count=5 -> 4 exits (all directions)
        # dirs=4 (ignored for 4 exits)
        # type=3 -> field
        # size=4 (ignored for type=3)
        # encounter roll=5 (>2, no combat)
        result = execute_action(Action("go_forward", "Go forward"), st, rng=rng)

        node = st["hidden"]["location_graph"]["node_5"]
        assert node["entered"] is True
        assert node["type"] is not None
        assert node["type"] != ""  # type set by _enter_new_node
        # > 1 exit means init created new exits beyond the back-edge
        live_exits = [d for d, t in node["exits"].items() if t]
        assert len(live_exits) > 1
        assert st["visible"]["location"]["name"] != "node_5"
        assert st["visible"]["location"]["exits"] == live_exits

    def test_go_forward_preserves_already_entered_target(self):
        """Already entered target: no re-init, no crash, type/exits preserved."""
        st = _setup_micro_for_go_forward(
            make_state(), "node_5", target_type="village", target_entered=True,
        )
        # Pre-populate exits as if target was already visited
        st["hidden"]["location_graph"]["node_5"]["exits"]["east"] = "node_77"
        existing_exits = dict(st["hidden"]["location_graph"]["node_5"]["exits"])

        # village is not an encounter location, but NPC spawn (§32) rolls
        # for the villagers, so rng is consumed there.
        rng = _seq_rng([3, 2, 5, 1, 6, 1, 6])
        result = execute_action(Action("go_forward", "Go forward"), st, rng=rng)

        node = st["hidden"]["location_graph"]["node_5"]
        assert node["type"] == "village"  # not overwritten
        assert node["entered"] is True
        assert node["exits"] == existing_exits  # not re-generated

    def test_go_forward_triggers_ambush_in_thicket(self):
        """Unentered thicket target: _enter_new_node runs first (sets entered),
        then _maybe_start_combat_on_enter fires ambush. Before fix, loc_type
        was '' and ambush never triggered."""
        st = _setup_micro_for_go_forward(
            make_state(), "node_5", target_type="thicket", target_entered=False,
        )
        # _enter_new_node: 4 rng (count, dirs, type=preset skipped, size)
        # spawn_ambush: 2 rng
        rng = _seq_rng([3, 4, 3, 4, 3, 3])
        # count=3 -> 3 exits, dirs=4
        # type=3 (ignored, thicket preset), size=4
        # spawn_ambush: rng()=3 -> wolf (<=3), rng()=3 -> pack_size=2
        result = execute_action(Action("go_forward", "Go forward"), st, rng=rng)

        assert st["hidden"]["current_mode"] == "combat"
        assert st["hidden"]["combat"] is not None
        combined = "\n".join(result.events)
        assert "[COMBAT]" in combined


# ---------------------------------------------------------------------
# TZ-6: micro-event flat damage (stone=1-2, tree=2-3, lightning=3-4,
#       god_wrath=level, no dice_count)
# ---------------------------------------------------------------------


def _assertion_rng():
    """rng that raises AssertionError if called."""
    def _rng():
        raise AssertionError("rng should not be called for flat damage")
    return _rng


class TestMicroEventFlatDamageTZ6:
    """TZ-6: flat damage ranges, no dice_count, flat_damage field."""

    def test_stone_damage_range(self):
        from burt.dice import resolve_micro_event, calculate_micro_damage
        # _seq_rng([1]) -> 1, _seq_rng([4]) -> 2
        event = resolve_micro_event(1, level=1)
        assert event.event_type == "stone"
        assert event.flat_damage is None

        assert calculate_micro_damage(event, lambda: 1) == 1
        assert calculate_micro_damage(event, lambda: 4) == 2

    def test_tree_damage_range(self):
        from burt.dice import resolve_micro_event, calculate_micro_damage
        # _seq_rng([1]) -> 2, _seq_rng([4]) -> 3
        event = resolve_micro_event(2, level=1)
        assert event.event_type == "tree"
        assert event.flat_damage is None

        assert calculate_micro_damage(event, lambda: 1) == 2
        assert calculate_micro_damage(event, lambda: 4) == 3

    def test_lightning_damage_range(self):
        from burt.dice import resolve_micro_event, calculate_micro_damage
        # _seq_rng([1]) -> 3, _seq_rng([4]) -> 4
        event = resolve_micro_event(3, level=1)
        assert event.event_type == "lightning"
        assert event.flat_damage is None

        assert calculate_micro_damage(event, lambda: 1) == 3
        assert calculate_micro_damage(event, lambda: 4) == 4

    def test_god_wrath_flat_no_rng(self):
        from burt.dice import resolve_micro_event, calculate_micro_damage
        event = resolve_micro_event(roll=4, level=3)
        assert event.event_type == "god_wrath"
        assert event.flat_damage == 3

        # rng should NOT be called
        damage = calculate_micro_damage(event, _assertion_rng())
        assert damage == 3

    def test_god_wrath_level_scaling(self):
        from burt.dice import resolve_micro_event, calculate_micro_damage
        event = resolve_micro_event(roll=4, level=5)
        assert event.event_type == "god_wrath"
        assert event.flat_damage == 5

        damage = calculate_micro_damage(event, _assertion_rng())
        assert damage == 5

    def test_old_dice_fields_removed(self):
        from burt.dice import resolve_micro_event
        event = resolve_micro_event(roll=1, level=1)
        assert not hasattr(event, "dice_count")
        assert not hasattr(event, "dice_count")