from datetime import datetime

from . import search as search_module
from .properties import PropertyValue
from .search import (
    PROPERTY_DEFINITIONS,
    OPERATORS,
    get_operators,
    properties_are_compatible,
    Condition,
    ConditionGroup,
    SearchState,
)


print('=== СВОЙСТВА ===')

for key, definition in PROPERTY_DEFINITIONS.items():
    print(
        key,
        '—',
        definition['label'],
        '| тип:',
        definition['type'],
    )
    print('  Операторы:', get_operators(key))


print('\n=== СОВМЕСТИМОСТЬ ===')

print(
    'Создано / Creation-Date:',
    properties_are_compatible('created_date', 'creation_date'),
)

print(
    'Имя / Размер:',
    properties_are_compatible('name', 'size'),
)


print('\n=== УСЛОВИЯ ===')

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

print(group)

print('\n=== ПОИСК С ОТНОСИТЕЛЬНЫМ ПЕРИОДОМ ===')

# Тестовая заметка.
class TestRecord:
    name = 'Тестовая заметка'


record = TestRecord()


# Минимальная имитация notebook.pages.walk().
class TestPages:
    def walk(self):
        return [record]


class TestNotebook:
    pages = TestPages()


# Подменяем только получение свойств заметки.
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

original_collect_properties = search_module.collect_properties

original_collect_selected_properties = (
    search_module.collect_selected_properties
)

try:
    search_module.collect_properties = (
        lambda record, notebook: test_properties
    )

    search_module.collect_selected_properties = (
        lambda record, notebook, required_properties:
        test_properties
    )

    state = SearchState()

    state.conditions.add(
        Condition(
            'created_date',
            'eq',
            relative_period='today',
        )
    )

    results = state.run(TestNotebook())

    print('Найдено заметок:', len(results))
    print(
        'Результат:',
        'OK' if len(results) == 1 else 'ОШИБКА',
    )

finally:
    search_module.collect_properties = original_collect_properties
    search_module.collect_selected_properties = (
        original_collect_selected_properties
    )
