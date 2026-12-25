import locale

from zim.newfs import FilePath
from zim.notebook import build_notebook

from search import (
    SearchState,
    Condition,
)

locale.setlocale(locale.LC_TIME, '')

notebook, _ = build_notebook(
    FilePath('/home/nick/0 Дела')
)

state = SearchState()

# Первый тест: пустая группа AND.
# Она должна находить все страницы.
results = state.run(notebook)

print('Всего найдено страниц:', len(results))
print('Ошибок:', state.last_error)

for record, properties in results[:10]:
    print(
        record.name,
        '|',
        properties['name'],
        '|',
        properties['size'],
    )

# Второй тест: поиск по имени.
state.conditions.add(
    Condition(
        property_key='name',
        operator='contains',
        value='проверка',
    )
)

results = state.run(notebook)

print('\nПоиск по имени «проверка»')
print('Найдено:', len(results))

for record, properties in results:
    print(record.name)

