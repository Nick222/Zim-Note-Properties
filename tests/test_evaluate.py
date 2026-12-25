from datetime import datetime
import unittest

from note_properties.search import (
    Condition,
    ConditionGroup,
    calculate_relative_bounds,
    evaluate_condition,
    evaluate_group,
)
from note_properties.properties import PropertyValue


class TestEvaluate(unittest.TestCase):

    def setUp(self):
        self.properties = {
            'name': PropertyValue.of('Мои размышления'),
            'internal_title': PropertyValue.of('Размышления'),
            'created_date': PropertyValue.of(
                datetime.fromisoformat('2026-12-21T00:00:01+03:00')
            ),
            'creation_date': PropertyValue.of(
                datetime.fromisoformat('2026-12-21T18:06:05+03:00')
            ),
            'size': PropertyValue.of(205),
            'journal_date': PropertyValue.not_applicable(),
            'btime': PropertyValue.failure('Тестовая ошибка'),
        }

    def test_tag_conditions(self):
        tag_properties = dict(self.properties)
        tag_properties['tags'] = PropertyValue.of([
            'важное',
            'работа',
            'архив',
        ])

        empty_tag_properties = dict(self.properties)
        empty_tag_properties['tags'] = PropertyValue.of([])

        tests = [
            (
                'Содержит выбранный тег',
                Condition('tags', 'contains_tag', tags=['работа']),
                tag_properties,
                True,
            ),
            (
                'Не содержит выбранный тег',
                Condition('tags', 'not_contains_tag', tags=['личное']),
                tag_properties,
                True,
            ),
            (
                'Содержит любой из выбранных тегов',
                Condition(
                    'tags',
                    'contains_any',
                    tags=['личное', 'работа'],
                ),
                tag_properties,
                True,
            ),
            (
                'Содержит все выбранные теги',
                Condition(
                    'tags',
                    'contains_all',
                    tags=['важное', 'работа'],
                ),
                tag_properties,
                True,
            ),
            (
                'Не содержит все выбранные теги',
                Condition(
                    'tags',
                    'contains_all',
                    tags=['важное', 'личное'],
                ),
                tag_properties,
                False,
            ),
            (
                'Не имеет тегов',
                Condition('tags', 'has_no_tags'),
                tag_properties,
                False,
            ),
            (
                'Пустой список — не имеет тегов',
                Condition('tags', 'has_no_tags'),
                empty_tag_properties,
                True,
            ),
            (
                'Пустой список не содержит выбранный тег',
                Condition('tags', 'not_contains_tag', tags=['работа']),
                empty_tag_properties,
                True,
            ),
        ]

        for label, condition, properties, expected in tests:
            with self.subTest(condition=label):
                self.assertEqual(
                    evaluate_condition(condition, properties),
                    expected,
                )

    def test_individual_conditions(self):
        tests = [
            (
                'Имя содержит (другой регистр)',
                Condition('name', 'contains', value='РАЗМЫШЛЕНИЯ'),
                True,
            ),
            (
                'Создано раньше Creation-Date',
                Condition(
                    'created_date',
                    'before',
                    right_property='creation_date',
                ),
                False,
            ),
            (
                'Размер больше 100',
                Condition('size', 'gt', value=100),
                True,
            ),
            (
                'Дата журнала — N/A',
                Condition('journal_date', 'is_na'),
                True,
            ),
            (
                'btime — Error',
                Condition('btime', 'is_error'),
                True,
            ),
            (
                'Дата журнала присутствует',
                Condition('journal_date', 'is_present'),
                False,
            ),
            (
                'Создано раньше отсутствующей даты',
                Condition(
                    'created_date',
                    'before',
                    right_property='journal_date',
                ),
                False,
            ),
        ]

        for label, condition, expected in tests:
            with self.subTest(condition=label):
                self.assertEqual(
                    evaluate_condition(condition, self.properties),
                    expected,
                )

    def test_nested_groups(self):
        group = ConditionGroup('AND')

        group.add(
            Condition('name', 'contains', value='РАЗМЫШЛЕНИЯ')
        )

        nested = ConditionGroup('OR')
        nested.add(
            Condition('size', 'gt', value=1000)
        )
        nested.add(
            Condition('size', 'gt', value=200)
        )

        group.add(nested)

        self.assertTrue(
            evaluate_group(group, self.properties)
        )

    def test_date_ranges(self):
        tests = [
            (
                'Creation-Date внутри диапазона',
                Condition(
                    'creation_date',
                    'between',
                    value=datetime.fromisoformat(
                        '2026-12-21T18:00:00+03:00'
                    ),
                    upper_value=datetime.fromisoformat(
                        '2026-12-21T19:00:00+03:00'
                    ),
                ),
            ),
            (
                'Creation-Date вне диапазона',
                Condition(
                    'creation_date',
                    'not_between',
                    value=datetime.fromisoformat(
                        '2026-12-21T19:00:00+03:00'
                    ),
                    upper_value=datetime.fromisoformat(
                        '2026-12-21T20:00:00+03:00'
                    ),
                ),
            ),
            (
                'mtime внутри диапазона',
                Condition(
                    'mtime',
                    'between',
                    value=datetime.fromisoformat(
                        '2026-12-21T18:00:00+03:00'
                    ),
                    upper_value=datetime.fromisoformat(
                        '2026-12-21T19:00:00+03:00'
                    ),
                ),
            ),
            (
                'mtime вне диапазона',
                Condition(
                    'mtime',
                    'not_between',
                    value=datetime.fromisoformat(
                        '2026-12-21T19:00:00+03:00'
                    ),
                    upper_value=datetime.fromisoformat(
                        '2026-12-21T20:00:00+03:00'
                    ),
                ),
            ),
            (
                'Создано внутри диапазона',
                Condition(
                    'created_date',
                    'between',
                    value=datetime.fromisoformat(
                        '2026-12-20T00:00:00+03:00'
                    ),
                    upper_value=datetime.fromisoformat(
                        '2026-12-22T00:00:00+03:00'
                    ),
                ),
            ),
            (
                'Создано вне диапазона',
                Condition(
                    'created_date',
                    'not_between',
                    value=datetime.fromisoformat(
                        '2026-12-22T00:00:00+03:00'
                    ),
                    upper_value=datetime.fromisoformat(
                        '2026-12-23T00:00:00+03:00'
                    ),
                ),
            ),
            (
                'Дата журнала внутри диапазона',
                Condition(
                    'journal_date',
                    'between',
                    value=datetime.fromisoformat(
                        '2026-12-20T00:00:00+03:00'
                    ),
                    upper_value=datetime.fromisoformat(
                        '2026-12-22T00:00:00+03:00'
                    ),
                ),
            ),
            (
                'Дата журнала вне диапазона',
                Condition(
                    'journal_date',
                    'not_between',
                    value=datetime.fromisoformat(
                        '2026-12-22T00:00:00+03:00'
                    ),
                    upper_value=datetime.fromisoformat(
                        '2026-12-23T00:00:00+03:00'
                    ),
                ),
            ),
        ]

        range_properties = dict(self.properties)
        range_properties['mtime'] = PropertyValue.of(
            datetime.fromisoformat(
                '2026-12-21T18:30:00+03:00'
            )
        )

        calendar_properties = dict(range_properties)
        calendar_properties['journal_date'] = PropertyValue.of(
            datetime.fromisoformat(
                '2026-12-21T00:00:00+03:00'
            )
        )

        for label, condition in tests:
            with self.subTest(condition=label):
                self.assertTrue(
                    evaluate_condition(condition, calendar_properties)
                )

    def test_relative_periods(self):
        now = datetime.fromisoformat(
            '2026-12-24T05:00:00+03:00'
        )

        tests = [
            ('Сегодня', 'created_date', 'today',
             '2026-12-24T00:00:01+03:00', True),

            ('Вчера', 'created_date', 'yesterday',
             '2026-12-23T00:00:01+03:00', True),

            ('Эта неделя', 'journal_date', 'this_week',
             '2026-12-21T00:00:00+03:00', True),

            ('Прошлая неделя', 'journal_date', 'last_week',
             '2026-12-20T00:00:00+03:00', True),

            ('Граница прошлой недели', 'journal_date', 'last_week',
             '2026-12-21T00:00:00+03:00', False),

            ('Этот месяц', 'created_date', 'this_month',
             '2026-12-01T00:00:01+03:00', True),

            ('Прошлый месяц', 'created_date', 'last_month',
             '2026-11-30T00:00:01+03:00', True),

            ('Последние 6 часов', 'creation_date', 'last_6_hours',
             '2026-12-24T02:00:00+03:00', True),

            ('За пределами последних 6 часов', 'creation_date',
             'last_6_hours', '2026-12-23T22:00:00+03:00', False),
        ]

        for label, property_key, period, value, expected in tests:
            with self.subTest(period=label):
                condition = Condition(
                    property_key,
                    'eq',
                    relative_period=period,
                )

                test_properties = dict(self.properties)
                test_properties[property_key] = PropertyValue.of(
                    datetime.fromisoformat(value)
                )

                bounds = {
                    id(condition): calculate_relative_bounds(
                        property_key,
                        period,
                        now,
                    )
                }

                self.assertEqual(
                    evaluate_condition(
                        condition,
                        test_properties,
                        bounds,
                    ),
                    expected,
                )


if __name__ == '__main__':
    unittest.main()
