import unittest

from enterprise_sales_ai_lab.agents import _canonicalize_structured_text, _format_contract


class TestOutputContract(unittest.TestCase):
    def test_markdown_decorated_headings_are_accepted(self):
        text = """**EXECUTIVE BRIEF**

### Цель
Проверить пилот.

### Подтверждённый контекст
Факты подтверждены.

### Предлагаемый пилот
Ограниченный запуск.

### Измеримые KPI
Baseline и target согласуются до запуска.

### Риски и ограничения
Решение подтверждает человек.

### Следующие шаги
Назначить владельца.
"""
        contract = _format_contract(
            text,
            [
                "EXECUTIVE BRIEF",
                "Цель",
                "Подтверждённый контекст",
                "Предлагаемый пилот",
                "Измеримые KPI",
                "Риски и ограничения",
                "Следующие шаги",
            ],
            finish_reason="stop",
        )
        self.assertTrue(contract["valid"])
        self.assertTrue(contract["structure_valid"])
        self.assertTrue(contract["finish_reason_valid"])
        self.assertTrue(contract["markdown_normalized"])

    def test_length_finish_reason_is_never_valid(self):
        text = """EXECUTIVE BRIEF
Цель
Подтверждённый контекст
Предлагаемый пилот
Измеримые KPI
Риски и ограничения
Следующие шаги
"""
        contract = _format_contract(
            text,
            [
                "EXECUTIVE BRIEF",
                "Цель",
                "Подтверждённый контекст",
                "Предлагаемый пилот",
                "Измеримые KPI",
                "Риски и ограничения",
                "Следующие шаги",
            ],
            finish_reason="length",
        )
        self.assertFalse(contract["structure_valid"])
        self.assertFalse(contract["finish_reason_valid"])
        self.assertFalse(contract["valid"])
        self.assertIn("Цель", contract["empty_sections"])

    def test_inline_alias_headings_are_canonicalized(self):
        text, details = _canonicalize_structured_text(
            "**EXECUTIVE BRIEF**\n\nЦель: Проверить пилот.\n\nПилот: Ограниченный запуск.\n\nKPI: Согласовать baseline.\n\n**",
            ["EXECUTIVE BRIEF", "Цель", "Предлагаемый пилот", "Измеримые KPI"],
        )
        self.assertIn("Предлагаемый пилот\nОграниченный запуск.", text)
        self.assertIn("Измеримые KPI\nСогласовать baseline.", text)
        self.assertNotIn("**", text)
        self.assertTrue(details["alias_normalized"])
        self.assertTrue(details["trailing_noise_removed"])
        self.assertTrue(_format_contract(text,["EXECUTIVE BRIEF", "Цель", "Предлагаемый пилот", "Измеримые KPI"],finish_reason="stop")["valid"])

    def test_empty_section_is_not_green(self):
        contract = _format_contract(
            "EXECUTIVE BRIEF\n\nЦель\n\nПредлагаемый пилот\nПилот есть.",
            ["EXECUTIVE BRIEF", "Цель", "Предлагаемый пилот"], finish_reason="stop",
        )
        self.assertFalse(contract["valid"])
        self.assertEqual(contract["empty_sections"], ["Цель"])

    def test_missing_sections_can_be_filled_only_from_trusted_defaults(self):
        text, details = _canonicalize_structured_text(
            "EXECUTIVE BRIEF\n\nПилот: Проверить гипотезу.",
            ["EXECUTIVE BRIEF", "Цель", "Подтверждённый контекст", "Предлагаемый пилот"],
            section_defaults={"Цель": "Сократить цикл подготовки.", "Подтверждённый контекст": "Выручка 145 млрд ₽; две активные возможности."},
        )
        self.assertEqual(details["filled_sections"], ["Цель", "Подтверждённый контекст"])
        self.assertIn("Подтверждённый контекст\nВыручка 145 млрд ₽", text)
        self.assertTrue(_format_contract(text,["EXECUTIVE BRIEF", "Цель", "Подтверждённый контекст", "Предлагаемый пилот"],finish_reason="stop")["valid"])


if __name__ == "__main__":
    unittest.main()
