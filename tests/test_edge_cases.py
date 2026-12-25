from datetime import datetime
from search import (
    Condition,
    ConditionGroup,
    evaluate_condition,
    evaluate_group,
)
from properties import PropertyValue


properties = {
    'name': PropertyValue.of('Заметка'),
    'size': PropertyValue.of(100),
    'created_date': PropertyValue.of(
        datetime.fromisoformat('2026-12-21T12:00:00+03:00')
    ),
    'creation_date': PropertyValue.of(
        datetime.fromisoformat('2026-12-21T12:00:00+03:00')
    ),
    'journal_date': PropertyValue.not_applicable(),
    'btime': PropertyValue.failure('Ошибка чтения'),
    'internal_title': PropertyValue.absent(),
}


def check(label, condition, expected):
    result = evaluate_condition(condition, properties)
    status = 'OK' if result == expected else 'ОШИБКА'

    print(
        f'{status}: {label}: '
        f'получено {result}, ожидалось {expected}'
    )


print('=== ДИАПАЗОНЫ ===')

check(
    'Размер равен нижней границе',
    Condition('size', 'between', value=100, upper_value=200),
    True,
)

check(
    'Размер равен верхней границе',
    Condition('size', 'between', value=50, upper_value=100),
    True,
)

check(
    'Размер внутри диапазона',
    Condition('size', 'between', value=50, upper_value=150),
    True,
)

check(
    'Размер вне диапазона',
    Condition('size', 'between', value=101, upper_value=200),
    False,
)

check(
    'Размер не между',
    Condition('size', 'not_between', value=101, upper_value=200),
    True,
)

check(
    'Размер не между, но равен границе',
    Condition('size', 'not_between', value=100, upper_value=200),
    False,
)

check(
    'Дата равна обеим границам',
    Condition(
        'created_date',
        'between',
        value=datetime.fromisoformat('2026-12-21T12:00:00+03:00'),
        upper_value=datetime.fromisoformat('2026-12-21T12:00:00+03:00'),
    ),
    True,
)


print('\n=== СОСТОЯНИЯ В ГРУППАХ ===')

group_and = ConditionGroup('AND')
group_and.add(Condition('journal_date', 'is_na'))
group_and.add(Condition('btime', 'is_error'))

print(
    'AND: N/A и ERROR:',
    evaluate_group(group_and, properties),
)

group_or = ConditionGroup('OR')
group_or.add(Condition('journal_date', 'is_present'))
group_or.add(Condition('btime', 'is_error'))

print(
    'OR: VALUE или ERROR:',
    evaluate_group(group_or, properties),
)

group_nested = ConditionGroup('AND')
group_nested.add(Condition('name', 'contains', value='ЗАМЕТКА'))

nested = ConditionGroup('OR')
nested.add(Condition('journal_date', 'is_present'))
nested.add(Condition('internal_title', 'is_absent'))

group_nested.add(nested)

print(
    'Вложенная группа:',
    evaluate_group(group_nested, properties),
)


print('\n=== ОШИБОЧНЫЕ УСЛОВИЯ ===')

invalid_conditions = [
    (
        'Несовместимые свойства',
        Condition(
            'name',
            'eq',
            right_property='size',
        ),
    ),
    (
        'Неизвестный оператор',
        Condition('size', 'contains', value='100'),
    ),
    (
        'Обратный порядок границ',
        Condition('size', 'between', value=200, upper_value=100),
    ),
    (
        'Нет верхней границы',
        Condition('size', 'between', value=50),
    ),
    (
        'Нет значения',
        Condition('name', 'contains'),
    ),
]


for label, condition in invalid_conditions:
    try:
        evaluate_condition(condition, properties)
    except ValueError as error:
        print(f'OK: {label}: {error}')
    else:
        print(f'ОШИБКА: {label}: исключение не возникло')
