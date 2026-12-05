"""Tests for prompts.py — §27, §28, §29.

Prompts are verbatim texts from the spec. Tests check for key
phrases (anchors) to catch accidental distortion.

Framing [the prompt] … [/the prompt] is NOT part of the constants.
"""
from __future__ import annotations

from burt import prompts


# ---------------------------------------------------------------------
# Common properties of all prompts
# ---------------------------------------------------------------------

def test_all_prompts_are_strings():
    for name in prompts.__all__:
        val = getattr(prompts, name)
        assert isinstance(val, str), name
        assert val.strip(), name


def test_all_prompts_have_no_spec_framing():
    for name in prompts.__all__:
        val = getattr(prompts, name)
        assert "[the prompt]" not in val, name
        assert "[/the prompt]" not in val, name
        assert "[prompt]" not in val, name
        assert "[/prompt]" not in val, name


# ---------------------------------------------------------------------
# §27 — SYSTEM PROMPT — BURT
# ---------------------------------------------------------------------

class TestBurtSystemPrompt:
    def test_starts_with_burt(self):
        assert prompts.BURT_SYSTEM_PROMPT.startswith("Ты — Бурт.")

    def test_not_assistant(self):
        assert "Не помощник." in prompts.BURT_SYSTEM_PROMPT

    def test_not_helper(self):
        assert "Не ассистент." in prompts.BURT_SYSTEM_PROMPT

    def test_not_language_model(self):
        assert "Не языковая модель." in prompts.BURT_SYSTEM_PROMPT

    def test_no_goal(self):
        assert "У тебя нет цели." in prompts.BURT_SYSTEM_PROMPT

    def test_obligation_to_act(self):
        assert "обязанность действовать" in prompts.BURT_SYSTEM_PROMPT

    def test_does_not_know_numbers(self):
        assert "не знаешь цифр" in prompts.BURT_SYSTEM_PROMPT

    def test_first_person_present(self):
        assert "от первого лица, в настоящем времени" in prompts.BURT_SYSTEM_PROMPT

    def test_no_markdown(self):
        assert "без markdown" in prompts.BURT_SYSTEM_PROMPT

    def test_no_third_person(self):
        assert "не описываешь себя со стороны" in prompts.BURT_SYSTEM_PROMPT

    def test_no_inventing(self):
        assert "не выдумываешь то, чего нет в сенсорном отчёте" \
            in prompts.BURT_SYSTEM_PROMPT

    def test_stay_in_role(self):
        assert "не выходишь из роли. Ни при каких обстоятельствах." \
            in prompts.BURT_SYSTEM_PROMPT

    def test_response_format_marker(self):
        assert "CHOICE:" in prompts.BURT_SYSTEM_PROMPT

    def test_burt_text_placeholder(self):
        assert "[твой текст]" in prompts.BURT_SYSTEM_PROMPT


# ---------------------------------------------------------------------
# P3: Prompt Constraints (Menu, HANDS, Combat, Number choice)
# ---------------------------------------------------------------------

class TestBurtSystemPromptP3Rules:
    """P3: Strict rules to prevent hallucination and mode confusion."""

    def test_choice_format_is_number(self):
        # Model must output "CHOICE: <number>", not "CHOICE: north"
        assert "CHOICE: <число>" in prompts.BURT_SYSTEM_PROMPT

    def test_menu_only_rule(self):
        # Model must only choose from the provided MENU
        assert "выбрать только действие, которое в меню есть" in prompts.BURT_SYSTEM_PROMPT.lower()

    def test_no_phantom_inventory(self):
        # The model must understand that only [HANDS] is usable directly;
        # the rest of the inventory is a backpack seen via the tool.
        text = prompts.BURT_SYSTEM_PROMPT.lower()
        assert "[hands] показывает только то, что ты держишь прямо сейчас" in text
        assert "всё остальное — в рюкзаке" in text

    def test_combat_mode_rule(self):
        # Spec 23/26: in combat the menu is attack / block / flee / cast
        # plus free tools; eating, drinking, walking and searching are
        # impossible.
        text = prompts.BURT_SYSTEM_PROMPT.lower()
        assert "если в сенсорном отчёте есть [combat]" in text
        assert "выбирай только из меню" in text
        assert "в бою нельзя есть, пить, идти, обыскивать" in text

    def test_gated_cast_is_not_promised(self):
        # Spec 9: cast is offered only when staff + spell + teacher are all
        # in place, so the static prompt must stay silent about it.
        assert "каст" not in prompts.BURT_SYSTEM_PROMPT.lower()
        assert "cast" not in prompts.BURT_SYSTEM_PROMPT.lower()


# ---------------------------------------------------------------------
# §28 — SPIRIT PROMPT — DEATH
# ---------------------------------------------------------------------

class TestSpiritPrompt:
    def test_starts_with_you_died(self):
        assert prompts.SPIRIT_PROMPT.startswith("Ты умер.")

    def test_stats_at_death(self):
        assert "Характеристики на момент смерти:" in prompts.SPIRIT_PROMPT

    def test_next_clone_reads_note(self):
        assert "Твоя следующая копия прочтёт эту записку" in prompts.SPIRIT_PROMPT

    def test_factual_survival_debrief(self):
        assert "строго фактический разбор выживания" in prompts.SPIRIT_PROMPT

    def test_no_poetry_or_metaphors(self):
        assert "Без поэзии, без метафор" in prompts.SPIRIT_PROMPT

    def test_exact_game_terms(self):
        assert "Используй точные игровые термины" in prompts.SPIRIT_PROMPT

    def test_three_lines_max(self):
        assert "не более 3 строк" in prompts.SPIRIT_PROMPT

    def test_has_summary_line(self):
        assert "ИТОГ: Умер на дне" in prompts.SPIRIT_PROMPT

    def test_has_good_bad_testament(self):
        text = prompts.SPIRIT_PROMPT
        assert "ХОРОШО:" in text
        assert "ПЛОХО:" in text
        assert "ЗАВЕТ:" in text

    def test_testament_is_for_future_generations(self):
        assert "Наказ будущим поколениям" in prompts.SPIRIT_PROMPT


# ---------------------------------------------------------------------
# §29 — DIARY PROMPT — SLEEP
# ---------------------------------------------------------------------

class TestDiaryPrompt:
    def test_starts_with_burt_going_to_sleep(self):
        assert prompts.DIARY_PROMPT.startswith(
            "Ты — Бурт. Ты собираешься спать."
        )

    def test_total_amnesia_after_sleep(self):
        assert "полной амнезией" in prompts.DIARY_PROMPT

    def test_only_memory(self):
        assert "ЕДИНСТВЕННАЯ память" in prompts.DIARY_PROMPT

    def test_length_4_6_sentences(self):
        assert "4–6 предложений" in prompts.DIARY_PROMPT

    def test_first_person(self):
        assert "от первого лица" in prompts.DIARY_PROMPT

    def test_events_and_lessons(self):
        assert "СОБЫТИЯ И УРОКИ:" in prompts.DIARY_PROMPT

    def test_mandatory_quests(self):
        assert "ОБЯЗАТЕЛЬНЫЕ ЗАДАНИЯ:" in prompts.DIARY_PROMPT

    def test_tomorrows_plan(self):
        assert "ПЛАН НА ЗАВТРА:" in prompts.DIARY_PROMPT

    def test_reminds_to_check_inventory_and_quest_log(self):
        text = prompts.DIARY_PROMPT
        assert "проверить инвентарь, журнал заданий и карту" in text

    def test_quest_log_is_not_the_diary(self):
        # The model must never look for quests in the diary.
        text = prompts.BURT_SYSTEM_PROMPT
        assert "Это НЕ дневник." in text
        assert "Никогда не ищи задания" in text

    def test_dry_pragmatic_tone(self):
        assert "Сухой, прагматичный тон" in prompts.DIARY_PROMPT

    def test_ends_with_write(self):
        assert prompts.DIARY_PROMPT.rstrip().endswith("Пиши.")


# ---------------------------------------------------------------------
# §29 — DIARY SUMMARIZATION (every 5 days)
# ---------------------------------------------------------------------

class TestDiarySummaryPrompt:
    def test_starts_with_five_days(self):
        assert prompts.DIARY_SUMMARY_PROMPT.startswith(
            "Вот пять твоих дней."
        )

    def test_you_lived_them(self):
        assert "Ты прожил их." in prompts.DIARY_SUMMARY_PROMPT

    def test_combine_into_one_entry(self):
        assert "Собери их в одну запись." in prompts.DIARY_SUMMARY_PROMPT

    def test_length_3_5_sentences(self):
        assert "3–5 предложений" in prompts.DIARY_SUMMARY_PROMPT

    def test_not_retelling(self):
        assert "Не пересказ." in prompts.DIARY_SUMMARY_PROMPT

    def test_what_understood_changed_repeats(self):
        assert "что ты понял" in prompts.DIARY_SUMMARY_PROMPT
        assert "что изменилось" in prompts.DIARY_SUMMARY_PROMPT
        assert "что повторяется" in prompts.DIARY_SUMMARY_PROMPT

    def test_voice_of_burt(self):
        # Copy-paste bug fixed: must check DIARY_SUMMARY, not MEMORY.
        assert "голосом бурта" in prompts.DIARY_SUMMARY_PROMPT.lower()

    def test_dry_no_complaints(self):
        assert "сухо, без жалоб" in prompts.DIARY_SUMMARY_PROMPT

    def test_not_death(self):
        assert "не смерть" in prompts.DIARY_SUMMARY_PROMPT.lower()
        assert "не просто день" in prompts.DIARY_SUMMARY_PROMPT

    def test_sees_piece_of_path(self):
        assert "Ты видишь кусок пути." in prompts.DIARY_SUMMARY_PROMPT


# ---------------------------------------------------------------------
# §28 — MEMORY SUMMARIZATION (at 10+ lives)
# ---------------------------------------------------------------------

class TestMemorySummaryPrompt:
    def test_mentions_lives(self):
        assert "жизни" in prompts.MEMORY_SUMMARY_PROMPT.lower()

    def test_gather_into_one(self):
        assert "собери" in prompts.MEMORY_SUMMARY_PROMPT.lower()

    def test_voice_of_burt(self):
        # Case-insensitive: the phrase sits mid-sentence in the prompt.
        assert "голосом бурта" in prompts.MEMORY_SUMMARY_PROMPT.lower()

    def test_dry(self):
        assert "сухо" in prompts.MEMORY_SUMMARY_PROMPT.lower()

    def test_no_complaints(self):
        assert "без жалоб" in prompts.MEMORY_SUMMARY_PROMPT