from datetime import datetime, timedelta
from .search import (
    Condition,
    ConditionGroup,
    calculate_relative_bounds,
    evaluate_condition,
    evaluate_group,
)
from .properties import PropertyValue


properties = {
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


tests = [
    (
        'Имя содержит (другой регистр)',
        Condition('name', 'contains', value='РАЗМЫШЛЕНИЯ'),
    ),
    (
        'Создано раньше Creation-Date',
        Condition(
            'created_date',
            'before',
            right_property='creation_date',
        ),
    ),
    (
        'Размер больше 100',
        Condition('size', 'gt', value=100),
    ),
    (
        'Дата журнала — N/A',
        Condition('journal_date', 'is_na'),
    ),
    (
        'btime — Error',
        Condition('btime', 'is_error'),
    ),
    (
        'Дата журнала присутствует',
        Condition('journal_date', 'is_present'),
    ),
    (
        'Создано раньше отсутствующей даты',
        Condition(
            'created_date',
            'before',
            right_property='journal_date',
        ),
    ),
]

print('\n=== УСЛОВИЯ ПО ТЕГАМ ===')

tag_properties = dict(properties)
tag_properties['tags'] = PropertyValue.of([
    'важное',
    'работа',
    'архив',
])

tag_tests = [
    (
        'Содержит выбранный тег',
        Condition('tags', 'contains_tag', tags=['работа']),
        True,
    ),
    (
        'Не содержит выбранный тег',
        Condition('tags', 'not_contains_tag', tags=['личное']),
        True,
    ),
    (
        'Содержит любой из выбранных тегов',
        Condition(
            'tags',
            'contains_any',
            tags=['личное', 'работа'],
        ),
        True,
    ),
    (
        'Содержит все выбранные теги',
        Condition(
            'tags',
            'contains_all',
            tags=['важное', 'работа'],
        ),
        True,
    ),
    (
        'Не содержит все выбранные теги',
        Condition(
            'tags',
            'contains_all',
            tags=['важное', 'личное'],
        ),
        False,
    ),
    (
        'Не имеет тегов',
        Condition('tags', 'has_no_tags'),
        False,
    ),
]

empty_tag_properties = dict(properties)
empty_tag_properties['tags'] = PropertyValue.of([])

tag_tests.extend([
    (
        'Пустой список — не имеет тегов',
        Condition('tags', 'has_no_tags'),
        True,
    ),
    (
        'Пустой список не содержит выбранный тег',
        Condition('tags', 'not_contains_tag', tags=['работа']),
        True,
    ),
])

for label, condition, expected in tag_tests:
    test_properties = (
        empty_tag_properties
        if label.startswith('Пустой список')
        else tag_properties
    )

    result = evaluate_condition(condition, test_properties)

    print(
        f'{label} => {result} '
        f'({"OK" if result == expected else "ОШИБКА"})'
    )


print('=== ОТДЕЛЬНЫЕ УСЛОВИЯ ===')

for label, condition in tests:
    print(
        label,
        '=>',
        evaluate_condition(condition, properties),
    )


print('\n=== ВЛОЖЕННЫЕ ГРУППЫ ===')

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

print('Результат группы:', evaluate_group(group, properties))

print('\n=== ДИАПАЗОНЫ ДАТ И ВРЕМЕНИ ===')

date_range_tests = [
    (
        'Creation-Date внутри диапазона',
        Condition(
            'creation_date',
            'between',
            value=datetime.fromisoformat('2026-12-21T18:00:00+03:00'),
            upper_value=datetime.fromisoformat('2026-12-21T19:00:00+03:00'),
        ),
    ),
    (
        'Creation-Date вне диапазона',
        Condition(
            'creation_date',
            'not_between',
            value=datetime.fromisoformat('2026-12-21T19:00:00+03:00'),
            upper_value=datetime.fromisoformat('2026-12-21T20:00:00+03:00'),
        ),
    ),
    (
        'mtime внутри диапазона',
        Condition(
            'mtime',
            'between',
            value=datetime.fromisoformat('2026-12-21T18:00:00+03:00'),
            upper_value=datetime.fromisoformat('2026-12-21T19:00:00+03:00'),
        ),
    ),
    (
        'mtime вне диапазона',
        Condition(
            'mtime',
            'not_between',
            value=datetime.fromisoformat('2026-12-21T19:00:00+03:00'),
            upper_value=datetime.fromisoformat('2026-12-21T20:00:00+03:00'),
        ),
    ),

    (
        'Создано внутри диапазона',
        Condition(
            'created_date',
            'between',
            value=datetime.fromisoformat('2026-12-20T00:00:00+03:00'),
            upper_value=datetime.fromisoformat('2026-12-22T00:00:00+03:00'),
        ),
    ),
    (
        'Создано вне диапазона',
        Condition(
            'created_date',
            'not_between',
            value=datetime.fromisoformat('2026-12-22T00:00:00+03:00'),
            upper_value=datetime.fromisoformat('2026-12-23T00:00:00+03:00'),
        ),
    ),
    (
        'Дата журнала внутри диапазона',
        Condition(
            'journal_date',
            'between',
            value=datetime.fromisoformat('2026-12-20T00:00:00+03:00'),
            upper_value=datetime.fromisoformat('2026-12-22T00:00:00+03:00'),
        ),
    ),
    (
        'Дата журнала вне диапазона',
        Condition(
            'journal_date',
            'not_between',
            value=datetime.fromisoformat('2026-12-22T00:00:00+03:00'),
            upper_value=datetime.fromisoformat('2026-12-23T00:00:00+03:00'),
        ),
    ),
]

range_properties = dict(properties)
range_properties['mtime'] = PropertyValue.of(
    datetime.fromisoformat('2026-12-21T18:30:00+03:00')
)

calendar_properties = dict(range_properties)
calendar_properties['journal_date'] = PropertyValue.of(
    datetime.fromisoformat('2026-12-21T00:00:00+03:00')
)

for label, condition in date_range_tests:
    print(
        label,
        '=>',
        evaluate_condition(condition, calendar_properties),
    )

print('\n=== ОТНОСИТЕЛЬНЫЕ ПЕРИОДЫ ===')

now = datetime.fromisoformat('2026-12-24T05:00:00+03:00')

relative_tests = [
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

    ('За пределами последних 6 часов', 'creation_date', 'last_6_hours',
     '2026-12-23T22:00:00+03:00', False),
]

for label, property_key, period, value, expected in relative_tests:

    condition = Condition(
        property_key,
        'eq',
        relative_period=period,
    )

    test_properties = dict(properties)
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

    result = evaluate_condition(
        condition,
        test_properties,
        bounds,
    )

    print(
        f'{label}: {result} '
        f'({"OK" if result == expected else "ОШИБКА"})'
    )

