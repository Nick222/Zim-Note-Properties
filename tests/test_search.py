import unittest
from datetime import datetime
from unittest.mock import patch

import note_properties.search as search_module
from note_properties.properties import PropertyValue
from note_properties.search import (
    PROPERTY_DEFINITIONS,
    Condition,
    ConditionGroup,
    SearchState,
    get_operators,
    properties_are_compatible,
)


class TestSearch(unittest.TestCase):

    def test_property_definitions(self):
        expected_properties = {
            'name': ('text', (
                'eq', 'ne', 'contains', 'not_contains',
                'starts_with', 'ends_with', 'is_present',
                'is_absent', 'is_na', 'is_error',
            )),
            'notebook': ('text', (
                'eq', 'ne', 'contains', 'not_contains',
                'starts_with', 'ends_with', 'is_present',
                'is_absent', 'is_na', 'is_error',
            )),
            'location': ('text', (
                'eq', 'ne', 'contains', 'not_contains',
                'starts_with', 'ends_with', 'is_present',
                'is_absent', 'is_na', 'is_error',
            )),
            'full_path': ('text', (
                'eq', 'ne', 'contains', 'not_contains',
                'starts_with', 'ends_with', 'is_present',
                'is_absent', 'is_na', 'is_error',
            )),
            'internal_title': ('text', (
                'eq', 'ne', 'contains', 'not_contains',
                'starts_with', 'ends_with', 'is_present',
                'is_absent', 'is_na', 'is_error',
            )),
            'created_date': ('date', (
                'eq', 'before', 'after', 'between',
                'not_between', 'is_present', 'is_absent',
                'is_na', 'is_error',
            )),
            'creation_date': ('date', (
                'eq', 'before', 'after', 'between',
                'not_between', 'is_present', 'is_absent',
                'is_na', 'is_error',
            )),
            'btime': ('date', (
                'eq', 'before', 'after', 'between',
                'not_between', 'is_present', 'is_absent',
                'is_na', 'is_error',
            )),
            'mtime': ('date', (
                'eq', 'before', 'after', 'between',
                'not_between', 'is_present', 'is_absent',
                'is_na', 'is_error',
            )),
            'ctime': ('date', (
                'eq', 'before', 'after', 'between',
                'not_between', 'is_present', 'is_absent',
                'is_na', 'is_error',
            )),
            'journal_date': ('date', (
                'eq', 'before', 'after', 'between',
                'not_between', 'is_present', 'is_absent',
                'is_na', 'is_error',
            )),
            'page_kind': ('text', (
                'eq', 'ne', 'is_present', 'is_absent',
                'is_na', 'is_error',
            )),
            'size': ('number', (
                'eq', 'ne', 'gt', 'lt', 'between',
                'not_between', 'is_present', 'is_absent',
                'is_na', 'is_error',
            )),
            'tags': ('tags', (
                'contains_tag', 'not_contains_tag',
                'contains_any', 'contains_all',
                'has_no_tags', 'has_tags',
            )),
        }

        self.assertEqual(
            set(PROPERTY_DEFINITIONS),
            set(expected_properties),
        )

        for key, (expected_type, expected_operators) in (
            expected_properties.items()
        ):
            with self.subTest(property_key=key):
                definition = PROPERTY_DEFINITIONS[key]

                self.assertEqual(
                    definition['type'],
                    expected_type,
                )
                self.assertEqual(
                    get_operators(key),
                    expected_operators,
                )

    def test_property_compatibility(self):
        self.assertTrue(
            properties_are_compatible(
                'created_date',
                'creation_date',
            )
        )

        self.assertFalse(
            properties_are_compatible(
                'name',
                'size',
            )
        )

    def test_condition_group_structure(self):
        condition1 = Condition(
            property_key='created_date',
            operator='before',
            right_property='creation_date',
        )

        condition2 = Condition(
            property_key='name',
            operator='contains',
            value='Отчёт',
        )

        group = ConditionGroup('AND')
        group.add(condition1)
        group.add(condition2)

        nested = ConditionGroup('OR')
        nested.add(
            Condition('size', 'gt', value=1000)
        )
        nested.add(
            Condition('size', 'lt', value=100)
        )

        group.add(nested)

        self.assertEqual(group.operator, 'AND')
        self.assertEqual(len(group.children), 3)

        self.assertIs(group.children[0], condition1)
        self.assertIs(group.children[1], condition2)
        self.assertIs(group.children[2], nested)

        self.assertEqual(nested.operator, 'OR')
        self.assertEqual(len(nested.children), 2)

        self.assertEqual(
            nested.children[0].value,
            1000,
        )
        self.assertEqual(
            nested.children[1].value,
            100,
        )

    def test_search_with_relative_period(self):
        class TestRecord:
            name = 'Тестовая заметка'

        record = TestRecord()

        class TestPages:
            def walk(self):
                return [record]

        class TestNotebook:
            pages = TestPages()

        now = datetime.now().astimezone()

        test_properties = {
            'created_date': PropertyValue.of(
                now.replace(
                    hour=0,
                    minute=0,
                    second=1,
                    microsecond=0,
                )
            ),
        }

        with (
            patch.object(
                search_module,
                'collect_properties',
                return_value=test_properties,
            ),
            patch.object(
                search_module,
                'collect_selected_properties',
                return_value=test_properties,
            ),
        ):
            state = SearchState()

            state.conditions.add(
                Condition(
                    'created_date',
                    'eq',
                    relative_period='today',
                )
            )

            results = state.run(TestNotebook())

            self.assertEqual(len(results), 1)
            self.assertIs(results[0][0], record)
            self.assertIs(results[0][1], test_properties)


if __name__ == '__main__':
    unittest.main()
