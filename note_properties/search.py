"""Модель условий поиска по свойствам заметок."""

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any

from .properties import (
    PropertyState,
    PropertyValue,
    collect_properties,
    collect_selected_properties,
)

# ============================================================
# Справочник свойств
# ============================================================

PROPERTY_DEFINITIONS = {
    'name': {
        'label': 'Имя заметки',
        'type': 'text',
    },
    'notebook': {
        'label': 'Блокнот',
        'type': 'text',
    },
    'location': {
        'label': 'Расположение',
        'type': 'text',
    },
    'full_path': {
        'label': 'Полный путь',
        'type': 'text',
    },
    'internal_title': {
        'label': 'Внутренний заголовок',
        'type': 'text',
    },
    'created_date': {
        'label': 'Создано',
        'type': 'date',
    },
    'creation_date': {
        'label': 'Creation-Date',
        'type': 'date',
    },
    'btime': {
        'label': 'btime',
        'type': 'date',
    },
    'mtime': {
        'label': 'mtime',
        'type': 'date',
    },
    'ctime': {
        'label': 'ctime',
        'type': 'date',
    },
    'journal_date': {
        'label': 'Дата по журналу',
        'type': 'date',
    },
    'page_kind': {
        'label': 'Тип страницы',
        'type': 'text',
    },
    'size': {
        'label': 'Размер',
        'type': 'number',
    },
    'tags': {
        'label': 'Теги',
        'type': 'tags',
    },
}


# ============================================================
# Операторы
# ============================================================

OPERATORS = {
    # Текст
    'eq': 'равно',
    'ne': 'не равно',
    'contains': 'содержит',
    'not_contains': 'не содержит',
    'starts_with': 'начинается с',
    'ends_with': 'заканчивается на',

    # Даты
    'before': 'раньше',
    'after': 'позже',
    'between': 'между',
    'not_between': 'не между',

    # Числа
    'gt': 'больше',
    'lt': 'меньше',

    # Состояния
    'is_present': 'присутствует',
    'is_absent': 'отсутствует',
    'is_na': 'состояние равно N/A',
    'is_error': 'состояние равно Error',

    # Теги
    'contains_tag': 'содержит тег',
    'not_contains_tag': 'не содержит тег',
    'contains_any': 'содержит любой из тегов',
    'contains_all': 'содержит все теги',
    'has_no_tags': 'не имеет тегов',
    'has_tags': 'имеет хотя бы один тег',
}


TEXT_OPERATORS = (
    'eq',
    'ne',
    'contains',
    'not_contains',
    'starts_with',
    'ends_with',
)

DATE_OPERATORS = (
    'eq',
    'before',
    'after',
    'between',
    'not_between',
)

NUMBER_OPERATORS = (
    'eq',
    'ne',
    'gt',
    'lt',
    'between',
    'not_between',
)

STATE_OPERATORS = (
    'is_present',
    'is_absent',
    'is_na',
    'is_error',
)

TAG_OPERATORS = (
    'contains_tag',
    'not_contains_tag',
    'contains_any',
    'contains_all',
    'has_no_tags',
    'has_tags',
)

PROPERTY_OPERATORS = {
    'text': TEXT_OPERATORS,
    'date': DATE_OPERATORS,
    'number': NUMBER_OPERATORS,
}


def get_operators(property_key):
    """Возвращает допустимые операторы для свойства."""

    definition = PROPERTY_DEFINITIONS[property_key]

    if definition['type'] == 'tags':
        return TAG_OPERATORS

    if property_key == 'page_kind':
        return ('eq', 'ne') + STATE_OPERATORS

    return PROPERTY_OPERATORS[definition['type']] + STATE_OPERATORS


def properties_are_compatible(left_key, right_key):
    """Проверяет совместимость типов двух свойств."""

    left = PROPERTY_DEFINITIONS[left_key]
    right = PROPERTY_DEFINITIONS[right_key]

    return left['type'] == right['type']


# ============================================================
# Условие поиска
# ============================================================

@dataclass
class Condition:
    property_key: str
    operator: str
    value: Any = None
    right_property: str | None = None
    upper_value: Any = None
    relative_period: str | None = None
    tags: list[str] = field(default_factory=list)

# ============================================================
# Группа условий
# ============================================================

@dataclass
class ConditionGroup:
    """Группа условий с логикой AND / OR."""

    operator: str = 'AND'
    children: list = field(default_factory=list)

    def add(self, item):
        """Добавляет условие или вложенную группу."""

        if not isinstance(item, (Condition, ConditionGroup)):
            raise TypeError(
                'Группа может содержать только Condition '
                'или ConditionGroup'
            )

        self.children.append(item)

    def remove(self, item):
        """Удаляет условие или вложенную группу."""

        self.children.remove(item)


# ============================================================
# Проверка и вычисление условий
# ============================================================

def validate_condition(condition):
    """Проверяет корректность структуры условия."""

    if condition.property_key not in PROPERTY_DEFINITIONS:
        raise ValueError(
            f'Неизвестное свойство: {condition.property_key}'
        )

    # Относительный период не требует обычного значения.
    if condition.relative_period is not None:

        if PROPERTY_DEFINITIONS[
            condition.property_key
        ]['type'] != 'date':
            raise ValueError(
                'Относительный период допустим только для дат'
            )

        if condition.right_property is not None:
            raise ValueError(
                'Относительный период нельзя сравнивать '
                'с другим свойством'
            )

        if condition.value is not None or condition.upper_value is not None:
            raise ValueError(
                'Относительный период не должен иметь '
                'точных границ'
            )

        return

    if condition.operator not in get_operators(condition.property_key):
        raise ValueError(
            f'Недопустимый оператор: {condition.operator}'
        )

    operator = condition.operator

    # Проверка условий по тегам.
    if condition.property_key == 'tags':

        if (
            condition.value is not None
            or condition.right_property is not None
            or condition.upper_value is not None
            or condition.relative_period is not None
        ):
            raise ValueError(
                'Условие по тегам не должно использовать '
                'обычные значения или сравнение свойств'
            )

        if not isinstance(condition.tags, list):
            raise ValueError('Список тегов должен быть списком')

        if any(
            not isinstance(tag, str) or not tag
            for tag in condition.tags
        ):
            raise ValueError(
                'Названия тегов должны быть непустыми строками'
            )

        if len(condition.tags) != len(set(condition.tags)):
            raise ValueError('В списке есть повторяющиеся теги')

        if operator in ('contains_tag', 'not_contains_tag'):
            if len(condition.tags) != 1:
                raise ValueError(
                    'Для этого оператора нужно выбрать ровно один тег'
                )

        elif operator in ('contains_any', 'contains_all'):
            if not condition.tags:
                raise ValueError(
                    'Нужно выбрать хотя бы один тег'
                )

        return

    elif condition.tags:
        raise ValueError(
            'Список тегов допустим только для свойства «Теги»'
        )

    # Операторы проверки состояния не требуют значений.
    if operator in STATE_OPERATORS:
        if (
            condition.value is not None
            or condition.right_property is not None
            or condition.upper_value is not None
        ):
            raise ValueError(
                'Оператор состояния не должен иметь значений'
            )
        return

    # Для обычного сравнения нужна либо константа,
    # либо другое свойство.
    if condition.right_property is not None:
        if condition.value is not None:
            raise ValueError(
                'Нельзя одновременно задать значение '
                'и второе свойство'
            )

        if condition.right_property not in PROPERTY_DEFINITIONS:
            raise ValueError(
                f'Неизвестное второе свойство: '
                f'{condition.right_property}'
            )

        if not properties_are_compatible(
            condition.property_key,
            condition.right_property,
        ):
            raise ValueError('Несовместимые типы свойств')

    elif condition.value is None:
        raise ValueError('Не задано значение условия')

    if operator in ('between', 'not_between'):
        if condition.right_property is not None:
            raise ValueError(
                'Для диапазона нужны две заданные границы'
            )

        if condition.upper_value is None:
            raise ValueError('Не задана верхняя граница')

        if condition.value > condition.upper_value:
            raise ValueError(
                'Нижняя граница больше верхней'
            )

    elif condition.upper_value is not None:
        raise ValueError(
            'Вторая граница допустима только для диапазона'
        )

def calculate_relative_bounds(property_key, period, now):
    """Вычисляет границы относительного периода."""

    calendar_periods = {
        'today',
        'yesterday',
        'this_week',
        'last_week',
        'this_month',
        'last_month',
    }

    timestamp_periods = {
        'last_1_hour': timedelta(hours=1),
        'last_3_hours': timedelta(hours=3),
        'last_6_hours': timedelta(hours=6),
        'last_12_hours': timedelta(hours=12),
        'last_24_hours': timedelta(hours=24),
        'last_2_days': timedelta(days=2),
        'last_7_days': timedelta(days=7),
        'last_30_days': timedelta(days=30),
        'last_90_days': timedelta(days=90),
    }

    if property_key in ('created_date', 'journal_date'):

        today = now.date()
        start_of_today = datetime.combine(
            today,
            time.min,
            tzinfo=now.tzinfo,
        )

        if period == 'today':
            return start_of_today, now

        if period == 'yesterday':
            end = start_of_today
            start = end - timedelta(days=1)

            return start, end - timedelta(days=1)

        if period in ('this_week', 'last_week'):
            week_start = (
                start_of_today
                - timedelta(days=today.weekday())
            )

            if period == 'this_week':
                return week_start, now

            return (
                week_start - timedelta(days=7),
                week_start - timedelta(days=1),
            )

        if period in ('this_month', 'last_month'):
            month_start = start_of_today.replace(day=1)

            if period == 'this_month':
                return month_start, now

            previous_month_end = month_start
            previous_month_start = (
                (month_start - timedelta(days=1))
                .replace(day=1)
            )

            return (
                previous_month_start,
                previous_month_end - timedelta(days=1),
            )

        raise ValueError(
            f'Неизвестный календарный период: {period}'
        )

    if property_key in ('creation_date', 'mtime'):

        if period not in timestamp_periods:
            raise ValueError(
                f'Неизвестный временной период: {period}'
            )

        return now - timestamp_periods[period], now

    raise ValueError(
        f'Для свойства {property_key} относительные '
        f'периоды не поддерживаются'
    )

def evaluate_condition(
    condition,
    properties,
    relative_bounds=None,
    include_intermediate_pages=False,
):
    """Проверяет одно условие для набора свойств заметки."""

    validate_condition(condition)

    left = properties[condition.property_key]
    operator = condition.operator

    # Проверка специальных состояний.
    state_checks = {
        'is_present': PropertyState.VALUE,
        'is_absent': PropertyState.ABSENT,
        'is_na': PropertyState.NOT_APPLICABLE,
        'is_error': PropertyState.ERROR,
    }

    if operator in state_checks:

        if (
            condition.property_key == 'journal_date'
            and operator == 'is_na'
        ):
            if left.intermediate:
                return include_intermediate_pages

            return False

        return left.state == state_checks[operator]

    # Обычные операторы работают только со значениями VALUE.
    if left.state != PropertyState.VALUE:
        return False

    # Специальные операторы для тегов.
    if condition.property_key == 'tags':

        actual_tags = set(left.value)
        selected_tags = set(condition.tags)

        if operator == 'has_no_tags':
            return not actual_tags

        if operator == 'has_tags':
            return bool(actual_tags)

        if operator == 'contains_tag':
            return condition.tags[0] in actual_tags

        if operator == 'not_contains_tag':
            return condition.tags[0] not in actual_tags

        if operator == 'contains_any':
            return bool(actual_tags & selected_tags)

        if operator == 'contains_all':
            return selected_tags <= actual_tags

    # Относительный период проверяется как диапазон.
    if condition.relative_period is not None:

        bounds = (relative_bounds or {}).get(
            id(condition)
        )

        if bounds is None:
            raise ValueError(
                'Не вычислены границы относительного периода '
                f'для свойства {condition.property_key}'
            )

        lower, upper = bounds
        left_value = left.value

        if condition.property_key in (
            'created_date',
            'journal_date',
        ):
            left_value = left_value.date()
            lower = lower.date()
            upper = upper.date()

        return lower <= left_value <= upper

    # Получаем правую часть сравнения.
    if condition.right_property is not None:
        right = properties[condition.right_property]

        if right.state != PropertyState.VALUE:
            return False

        right_value = right.value
    else:
        right_value = condition.value

    left_value = left.value
    property_type = PROPERTY_DEFINITIONS[
        condition.property_key
    ]['type']

    # Для календарных дат сравниваем только день.
    date_only_properties = (
        'created_date',
        'journal_date',
    )

    if property_type == 'date':
        if operator in ('between', 'not_between'):
            lower = condition.value
            upper = condition.upper_value

        if condition.property_key in date_only_properties:
            left_value = left_value.date()
            right_value = right_value.date()

            if operator in ('between', 'not_between'):
                lower = lower.date()
                upper = upper.date()

    # Текстовые сравнения без учёта регистра.
    if property_type == 'text':
        left_value = left_value.casefold()
        right_value = right_value.casefold()

    if operator == 'eq':
        return left_value == right_value

    if operator == 'ne':
        return left_value != right_value

    if operator == 'contains':
        return right_value in left_value

    if operator == 'not_contains':
        return right_value not in left_value

    if operator == 'starts_with':
        return left_value.startswith(right_value)

    if operator == 'ends_with':
        return left_value.endswith(right_value)

    if operator == 'before':
        return left_value < right_value

    if operator == 'after':
        return left_value > right_value

    if operator == 'gt':
        return left_value > right_value

    if operator == 'lt':
        return left_value < right_value

    if operator == 'between':
        if property_type == 'date':
            return lower <= left_value <= upper

        return condition.value <= left_value <= condition.upper_value

    if operator == 'not_between':
        if property_type == 'date':
            return left_value < lower or left_value > upper

        return (
            left_value < condition.value
            or left_value > condition.upper_value
        )

    raise ValueError(f'Необработанный оператор: {operator}')


def evaluate_group(
    group,
    properties,
    relative_bounds=None,
    include_intermediate_pages=False,
):
    """Рекурсивно проверяет группу условий."""

    if group.operator not in ('AND', 'OR'):
        raise ValueError(
            f'Неизвестная логика группы: {group.operator}'
        )

    results = []

    for item in group.children:
        if isinstance(item, Condition):
            result = evaluate_condition(
                item,
                properties,
                relative_bounds,
                include_intermediate_pages,
            )

        elif isinstance(item, ConditionGroup):
            result = evaluate_group(
                item,
                properties,
                relative_bounds,
                include_intermediate_pages,
            )

        else:
            raise TypeError(
                f'Неизвестный элемент группы: {type(item)}'
            )

        results.append(result)

        # Короткое вычисление: дальше проверять не нужно.
        if group.operator == 'AND' and not result:
            return False

        if group.operator == 'OR' and result:
            return True

    if group.operator == 'AND':
        return True

    return False

# ============================================================
# Состояние поиска
# ============================================================

@dataclass
class SearchState:
    """Общее состояние редактора условий и окна результатов."""

    conditions: ConditionGroup = field(
        default_factory=ConditionGroup
    )

    results: list = field(default_factory=list)

    last_error: str | None = None
    include_intermediate_pages: bool = False

    def run(self, notebook):
        """
        Выполняет поиск по всем страницам блокнота.

        Результаты заменяются только после успешного
        завершения всего поиска.
        """

        new_results = []

        # Момент запуска поиска фиксируется один раз.
        now = datetime.now().astimezone()

        # Собираем свойства, необходимые для проверки условий.
        required_properties = set()

        def collect_required_properties(group):

            for item in group.children:

                if isinstance(item, Condition):

                    required_properties.add(
                        item.property_key
                    )

                    if item.right_property is not None:
                        required_properties.add(
                            item.right_property
                        )

                elif isinstance(item, ConditionGroup):
                    collect_required_properties(item)

        collect_required_properties(self.conditions)

        # Вычисляем границы всех относительных периодов.
        relative_bounds = {}

        def collect_bounds(group):

            for item in group.children:

                if isinstance(item, Condition):

                    if item.relative_period is not None:
                        relative_bounds[id(item)] = (
                            calculate_relative_bounds(
                                item.property_key,
                                item.relative_period,
                                now,
                            )
                        )

                elif isinstance(item, ConditionGroup):
                    collect_bounds(item)

        collect_bounds(self.conditions)

        try:
            for record in notebook.pages.walk():

                # Для проверки условий получаем только нужные свойства.
                properties = collect_selected_properties(
                    record,
                    notebook,
                    required_properties,
                )

                if evaluate_group(
                    self.conditions,
                    properties,
                    relative_bounds,
                    self.include_intermediate_pages,
                ):
                    # Полный набор нужен только для таблицы результатов.
                    full_properties = collect_properties(
                        record,
                        notebook,
                    )

                    new_results.append(
                        (record, full_properties)
                    )

        except Exception as error:
            page = getattr(
                record,
                'name',
                '<неизвестная страница>',
            )

            self.last_error = (
                f'Ошибка при обработке страницы '
                f'{page}: {error!r}'
            )

            raise RuntimeError(self.last_error) from error

        # Публикуем результаты только после успешного поиска.
        self.results = new_results
        self.last_error = None

        return self.results
