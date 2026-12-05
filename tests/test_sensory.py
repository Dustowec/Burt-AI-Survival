"""Тесты sensory.py — §25.

Сенсорный отчёт — plain-text, секции в квадратных скобках.
Собирается из visible state (§30).

Формат (§25):
    [STATE]
    HP: 12/20 | MP: 3/5
    Сыт: да
    Дата: 7 day
    Эффекты: благословение

    [LOCATION]
    Лесная тропа
    Выходы: север, восток, юг

    [HANDS]
    Sword — 1 шт.

    [WALLET]
    50 монет

    [SKILLS]
    Владение дубиной 1/10
"""

import config
from burt import sensory


# ---------------------------------------------------------------------
# Хелпер: базовый visible по §30
# ---------------------------------------------------------------------

def _visible(**overrides):
    base = {
        "hp": 12, "hp_max": 20,
        "mp": 3, "mp_max": 5,
        "eat": True,
        "sleep_counter": 15,
        "date": "7 day",
        "effects": [],
        "location": {
            "name": "Лесная тропа",
            "exits": ["north", "east", "south"],
        },
        "inventory": [],
        "wallet": {"coin": 0},
        "skills_visible": [],
        "state": "exploring",
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------
# Структура вывода
# ---------------------------------------------------------------------

class TestStructure:
    def test_returns_string(self):
        assert isinstance(sensory.format_sensory_report(_visible()), str)

    def test_has_all_five_sections(self):
        out = sensory.format_sensory_report(_visible())
        for header in ("[STATE]", "[LOCATION]", "[HANDS]",
                       "[WALLET]", "[SKILLS]"):
            assert header in out

    def test_sections_separated_by_blank_line(self):
        out = sensory.format_sensory_report(_visible())
        assert "\n\n[LOCATION]" in out
        assert "\n\n[HANDS]" in out
        assert "\n\n[WALLET]" in out
        assert "\n\n[SKILLS]" in out

    def test_no_trailing_newline(self):
        out = sensory.format_sensory_report(_visible())
        assert not out.endswith("\n")

    def test_section_order(self):
        out = sensory.format_sensory_report(_visible())
        idx = [
            out.index("[STATE]"),
            out.index("[LOCATION]"),
            out.index("[HANDS]"),
            out.index("[WALLET]"),
            out.index("[SKILLS]"),
        ]
        assert idx == sorted(idx)


# ---------------------------------------------------------------------
# [STATE]
# ---------------------------------------------------------------------

class TestStateSection:
    def test_hp_numbers_mode(self):
        out = sensory.format_sensory_report(_visible(hp=12, hp_max=20))
        assert "HP: 12/20" in out

    def test_mp_always_numbers(self):
        out = sensory.format_sensory_report(_visible(mp=3, mp_max=5))
        assert "MP: 3/5" in out

    def test_hp_and_mp_on_same_line(self):
        out = sensory.format_sensory_report(_visible())
        assert "HP: 12/20 | MP: 3/5" in out

    def test_level_line_when_level_present(self):
        out = sensory.format_sensory_report(_visible(level=1, xp=5))
        assert "Уровень: 1 | Опыт: 5/10" in out

    def test_no_level_line_without_level_field(self):
        out = sensory.format_sensory_report(_visible())
        assert "Уровень:" not in out

    def test_hunger_full(self):
        out = sensory.format_sensory_report(_visible(eat=True))
        assert "Сыт: да" in out
        assert "Сон:" not in out

    def test_hunger_hungry(self):
        out = sensory.format_sensory_report(_visible(eat=False))
        assert "Сыт: нет (голоден)" in out
        assert "Сон:" not in out

    def test_no_sleep_line_in_state(self):
        """Sleep: строка НЕ должна выводиться в [STATE]."""
        out = sensory.format_sensory_report(
            _visible(eat=True, sleep_counter=15)
        )
        assert "Сон:" not in out

    def test_date_shown(self):
        out = sensory.format_sensory_report(_visible(date="7 day"))
        assert "Дата: 7 day" in out

    def test_effects_empty_no_line(self):
        out = sensory.format_sensory_report(_visible(effects=[]))
        assert "Эффекты:" not in out

    def test_effect_blessed_translated(self):
        out = sensory.format_sensory_report(_visible(effects=["blessed"]))
        assert "Эффекты: благословение" in out

    def test_effect_cursed_translated(self):
        out = sensory.format_sensory_report(_visible(effects=["cursed"]))
        assert "Эффекты: проклятие" in out

    def test_effects_multiple(self):
        out = sensory.format_sensory_report(
            _visible(effects=["blessed", "cursed"])
        )
        assert "Эффекты: благословение, проклятие" in out

    def test_english_blessed(self):
        out = sensory.format_sensory_report(_visible(effects=["blessed"]))
        assert "благословение" in out

    def test_english_cursed(self):
        out = sensory.format_sensory_report(_visible(effects=["cursed"]))
        assert "проклятие" in out


# ---------------------------------------------------------------------
# [STATE] — качественный HP (§24)
# ---------------------------------------------------------------------

class TestStateHpQualitative:
    def _out(self, monkeypatch, hp, hp_max):
        monkeypatch.setattr(config, "HP_DISPLAY", "qualitative")
        return sensory.format_sensory_report(
            _visible(hp=hp, hp_max=hp_max)
        )

    def test_full_hp(self, monkeypatch):
        assert "HP: хорошо" in self._out(monkeypatch, 20, 20)

    def test_exactly_80_percent(self, monkeypatch):
        assert "HP: хорошо" in self._out(monkeypatch, 16, 20)

    def test_just_below_80(self, monkeypatch):
        assert "HP: сносно" in self._out(monkeypatch, 15, 20)

    def test_exactly_50_percent(self, monkeypatch):
        assert "HP: сносно" in self._out(monkeypatch, 10, 20)

    def test_just_below_50(self, monkeypatch):
        assert "HP: опасно, мало HP" in self._out(monkeypatch, 9, 20)

    def test_exactly_25_percent(self, monkeypatch):
        assert "HP: опасно, мало HP" in self._out(monkeypatch, 5, 20)

    def test_just_below_25(self, monkeypatch):
        assert "HP: критически" in self._out(monkeypatch, 4, 20)

    def test_zero_hp(self, monkeypatch):
        assert "HP: критически" in self._out(monkeypatch, 0, 20)

    def test_mp_still_numbers(self, monkeypatch):
        monkeypatch.setattr(config, "HP_DISPLAY", "qualitative")
        out = sensory.format_sensory_report(
            _visible(hp=4, hp_max=20, mp=3, mp_max=5)
        )
        assert "MP: 3/5" in out


# ---------------------------------------------------------------------
# [STATE] — SHOW_DATE
# ---------------------------------------------------------------------

class TestStateFlags:
    def test_show_date_false_hides_date(self, monkeypatch):
        monkeypatch.setattr(config, "SHOW_DATE", False)
        out = sensory.format_sensory_report(_visible(date="7 day"))
        assert "Дата:" not in out


# ---------------------------------------------------------------------
# [LOCATION]
# ---------------------------------------------------------------------

class TestLocationSection:
    def test_location_name(self):
        out = sensory.format_sensory_report(
            _visible(location={"name": "Лесная тропа", "exits": ["north"]})
        )
        assert "Лесная тропа" in out

    def test_exits_translated(self):
        out = sensory.format_sensory_report(
            _visible(location={
                "name": "X",
                "exits": ["north", "east", "south"],
            })
        )
        assert "Выходы: север, восток, юг" in out

    def test_exits_all_four(self):
        out = sensory.format_sensory_report(
            _visible(location={
                "name": "X",
                "exits": ["north", "east", "south", "west"],
            })
        )
        assert "Выходы: север, восток, юг, запад" in out

    def test_english_directions(self):
        out = sensory.format_sensory_report(
            _visible(location={
                "name": "X",
                "exits": ["north", "east", "south", "west"],
            })
        )
        for ru in ("север", "восток", "юг", "запад"):
            assert ru in out

    def test_single_exit(self):
        out = sensory.format_sensory_report(
            _visible(location={"name": "X", "exits": ["south"]})
        )
        assert "Выходы: юг" in out

    def test_no_exits_no_line(self):
        # защита: если выходов нет (в норме не бывает), строку не выводим
        out = sensory.format_sensory_report(
            _visible(location={"name": "X", "exits": []})
        )
        assert "Выходы:" not in out


# ---------------------------------------------------------------------
# [HANDS]
# ---------------------------------------------------------------------

class TestInventorySection:
    def _chunk(self, out):
        idx = out.index("[HANDS]")
        return out[idx:].split("[WALLET]")[0]

    def test_empty_shows_pusto(self):
        out = sensory.format_sensory_report(
            _visible(inventory=[], hands={"weapon": None, "item": None})
        )
        assert "пусто" in self._chunk(out)

    def test_weapon_slot(self):
        out = sensory.format_sensory_report(_visible(
            inventory=[{"name": "sword", "count": 1}],
            hands={"weapon": "sword", "item": None},
        ))
        assert "[weapon] Sword — 1 шт." in out

    def test_item_slot(self):
        out = sensory.format_sensory_report(_visible(
            inventory=[{"name": "bread", "count": 2}],
            hands={"weapon": None, "item": "bread"},
        ))
        assert "[item] Bread — 2 шт." in out

    def test_backpack_is_hidden_from_base_report(self):
        out = sensory.format_sensory_report(_visible(
            inventory=[{"name": "mushrooms", "count": 3}],
            hands={"weapon": None, "item": None},
        ))
        assert "mushrooms" not in out.lower()
        assert "пусто" in self._chunk(out)

    def test_backpack_is_visible_in_inventory_tool(self):
        out = sensory.format_inventory(_visible(
            inventory=[{"name": "mushrooms", "count": 3}],
            hands={"weapon": None, "item": None},
        ))
        assert "[BACKPACK]" in out
        assert "Mushrooms — 3 шт." in out



# ---------------------------------------------------------------------
# [WALLET]
# ---------------------------------------------------------------------

class TestWalletSection:
    def _out(self, **wallet):
        return sensory.format_sensory_report(_visible(wallet=wallet))

    def _chunk(self, out):
        idx = out.index("[WALLET]")
        return out[idx:].split("[SKILLS]")[0]

    def test_empty(self):
        out = self._out(coin=0)
        assert "пусто" in self._chunk(out)

    def test_coin_rendered(self):
        out = self._out(coin=50)
        assert "50 монет" in self._chunk(out)


# ---------------------------------------------------------------------
# [SKILLS]
# ---------------------------------------------------------------------

class TestSkillsSection:
    def _chunk(self, out):
        return out[out.index("[SKILLS]"):]

    def test_empty_shows_pusto(self):
        out = sensory.format_sensory_report(_visible(skills_visible=[]))
        assert "пусто" in self._chunk(out)

    def test_single_skill(self):
        out = sensory.format_sensory_report(
            _visible(skills_visible=[
                {"name": "Владение дубиной", "level": 1, "max": 10},
            ])
        )
        assert "Владение дубиной 1/10" in out

    def test_two_skills(self):
        out = sensory.format_sensory_report(
            _visible(skills_visible=[
                {"name": "Владение дубиной", "level": 2, "max": 10},
                {"name": "Скрытность", "level": 1, "max": 10},
            ])
        )
        assert "Владение дубиной 2/10" in out
        assert "Скрытность 1/10" in out

    def test_order_preserved(self):
        out = sensory.format_sensory_report(
            _visible(skills_visible=[
                {"name": "А", "level": 1, "max": 10},
                {"name": "Б", "level": 1, "max": 10},
            ])
        )
        assert out.index("А 1/10") < out.index("Б 1/10")


# ---------------------------------------------------------------------
# Полный отчёт — пример из §25
# ---------------------------------------------------------------------

class TestFullReport:
    def test_effects_poisoned_rendered(self):
        v = _visible(effects=["poisoned"])
        out = sensory.format_sensory_report(v)
        assert "Эффекты: отравление" in out

    def test_example_from_spec(self):
        visible = _visible(
            hp=12, hp_max=20,
            mp=3, mp_max=5,
            eat=True,
            sleep_counter=15,
            date="7 day",
            effects=["blessed"],
            location={
                "name": "Лесная тропа",
                "exits": ["north", "east", "south"],
            },
            inventory=[
                {"name": "sword", "count": 1},
                {"name": "bread", "count": 2},
            ],
            hands={"weapon": "sword", "item": "bread"},
            wallet={"coin": 35},
            skills_visible=[
                {"name": "Владение дубиной", "level": 1, "max": 10},
            ],
        )
        expected = (
            "[STATE]\n"
            "HP: 12/20 | MP: 3/5\n"
            "Сыт: да\n"
            "Дата: 7 day\n"
            "Эффекты: благословение\n"
            "\n"
            "[LOCATION]\n"
            "Лесная тропа\n"
            "Выходы: север, восток, юг\n"
            "\n"
            "[HANDS]\n"
            "[weapon] Sword — 1 шт.\n"
            "[item] Bread — 2 шт.\n"
            "\n"
            "[WALLET]\n"
            "35 монет\n"
            "\n"
            "[SKILLS]\n"
            "Владение дубиной 1/10"
        )
        assert sensory.format_sensory_report(visible) == expected