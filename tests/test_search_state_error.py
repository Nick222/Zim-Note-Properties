import locale
import search

from zim.newfs import FilePath
from zim.notebook import build_notebook

locale.setlocale(locale.LC_TIME, '')

notebook, _ = build_notebook(
    FilePath('/home/nick/0 Дела')
)

state = search.SearchState()

# Сначала получаем нормальные результаты.
state.run(notebook)
old_results = state.results

print('До ошибки:', len(old_results))

# Имитируем неожиданную ошибку при сборе свойств.
def broken_collect_properties(record, notebook):
    raise RuntimeError('Тестовая ошибка')

search.collect_properties = broken_collect_properties

try:
    state.run(notebook)
except RuntimeError as error:
    print('Получена ошибка:', error)

print('После ошибки:', len(state.results))
print('Список сохранён:', state.results is old_results)
print('Описание ошибки:', state.last_error)

