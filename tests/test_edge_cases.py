import unittest
from datetime import datetime

from note_properties.search import (
    Condition,
    ConditionGroup,
    evaluate_condition,
    evaluate_group,
)
from note_properties.properties import PropertyValue


class TestEdgeCases(unittest.TestCase):

    def setUp(self):
        self.properties = {
            'name': PropertyValue.of('Заметка'),
            'size': PropertyValue.of(100),
            'created_date': PropertyValue.of(
                datetime.fromisoformat(
                    '2026-12-21T12:00:00+03:00'
                )
            ),
            'creation_date': PropertyValue.of(
                datetime.fromisoformat(
                    '2026-12-21T12:00:00+03:00'
                )
            ),
            'journal_date': PropertyValue.not_applicable(),
            'btime': PropertyValue.failure('Ошибка чтения'),
            'internal_title': PropertyValue.absent(),
        }

    def test_ranges(self):
        cases = [
            (
                'Размер равен нижней границе',
                Condition(
                    'size', 'between',
                    value=100, upper_value=200,
                ),
                True,
            ),
            (
                'Размер равен верхней границе',
                Condition(
                    'size', 'between',
                    value=50, upper_value=100,
                ),
                True,
            ),
            (
                'Размер внутри диапазона',
                Condition(
                    'size', 'between',
                    value=50, upper_value=150,
                ),
                True,
            ),
            (
                'Размер вне диапазона',
                Condition(
                    'size', 'between',
                    value=101, upper_value=200,
                ),
                False,
            ),
            (
                'Размер не между',
                Condition(
                    'size', 'not_between',
                    value=101, upper_value=200,
                ),
                True,
            ),
            (
                'Размер не между, но равен границе',
                Condition(
                    'size', 'not_between',
                    value=100, upper_value=200,
                ),
                False,
            ),
            (
                'Дата равна обеим границам',
                Condition(
                    'created_date',
                    'between',
                    value=datetime.fromisoformat(
                        '2026-12-21T12:00:00+03:00'
                    ),
                    upper_value=datetime.fromisoformat(
                        '2026-12-21T12:00:00+03:00'
                    ),
                ),
                True,
            ),
        ]

        for label, condition, expected in cases:
            with self.subTest(case=label):
                result = evaluate_condition(
                    condition,
                    self.properties,
                )
                self.assertEqual(result, expected)

    def test_group_states(self):
        group_and = ConditionGroup('AND')
        group_and.add(Condition('journal_date', 'is_na'))
        group_and.add(Condition('btime', 'is_error'))

        self.assertTrue(
            evaluate_group(group_and, self.properties)
        )

        group_or = ConditionGroup('OR')
        group_or.add(Condition('journal_date', 'is_present'))
        group_or.add(Condition('btime', 'is_error'))

        self.assertTrue(
            evaluate_group(group_or, self.properties)
        )

        group_nested = ConditionGroup('AND')
        group_nested.add(
            Condition('name', 'contains', value='ЗАМЕТКА')
        )

        nested = ConditionGroup('OR')
        nested.add(Condition('journal_date', 'is_present'))
        nested.add(Condition('internal_title', 'is_absent'))

        group_nested.add(nested)

        self.assertTrue(
            evaluate_group(group_nested, self.properties)
        )

    def test_invalid_conditions(self):
        cases = [
            (
                'Несовместимые свойства',
                Condition(
                    'name',
                    'eq',
                    right_property='size',
                ),
                'Несовместимые типы свойств',
            ),
            (
                'Неизвестный оператор',
                Condition('size', 'contains', value='100'),
                'Недопустимый оператор: contains',
            ),
            (
                'Обратный порядок границ',
                Condition(
                    'size', 'between',
                    value=200, upper_value=100,
                ),
                'Нижняя граница больше верхней',
            ),
            (
                'Нет верхней границы',
                Condition('size', 'between', value=50),
                'Не задана верхняя граница',
            ),
            (
                'Нет значения',
                Condition('name', 'contains'),
                'Не задано значение условия',
            ),
        ]

        for label, condition, expected_message in cases:
            with self.subTest(case=label):
                with self.assertRaisesRegex(
                    ValueError,
                    f'^{expected_message}$',
                ):
                    evaluate_condition(
                        condition,
                        self.properties,
                    )


if __name__ == '__main__':
    unittest.main()
