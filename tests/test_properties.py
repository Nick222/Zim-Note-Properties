
from properties import PropertyValue, PropertyState

tests = [
    PropertyValue.of('Мои размышления'),
    PropertyValue.absent(),
    PropertyValue.not_applicable(),
    PropertyValue.failure('Тестовая ошибка'),
]

for item in tests:
    print(item)
    print('Состояние:', item.state.value)
    print('Значение:', item.value)
    print('Ошибка:', item.error)
    print('Есть значение:', item.has_value)
    print('---')
