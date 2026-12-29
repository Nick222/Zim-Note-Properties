import ctypes
import os
import struct
import locale
from datetime import datetime
from dataclasses import dataclass
from enum import Enum
from typing import Any
from zim.notebook.index.base import IndexNotFoundError


class PropertyState(Enum):
    VALUE = 'VALUE'
    ABSENT = 'ABSENT'
    NOT_APPLICABLE = 'N/A'
    ERROR = 'ERROR'


@dataclass(frozen=True)
class PropertyValue:
    state: PropertyState
    value: Any = None
    error: str | None = None
    intermediate: bool = False

    def __post_init__(self):
        if self.state == PropertyState.VALUE:
            if self.value is None:
                raise ValueError('VALUE requires a non-None value')
            if self.error is not None:
                raise ValueError('VALUE cannot contain an error')
        else:
            if self.value is not None:
                raise ValueError(
                    f'{self.state.value} cannot contain a value'
                )

        if self.state != PropertyState.ERROR and self.error is not None:
            raise ValueError('Only ERROR can contain an error description')

        if (
            self.intermediate
            and self.state != PropertyState.NOT_APPLICABLE
        ):
            raise ValueError(
                'Only NOT_APPLICABLE can be intermediate'
            )

    @classmethod
    def of(cls, value):
        return cls(PropertyState.VALUE, value=value)

    @classmethod
    def absent(cls):
        return cls(PropertyState.ABSENT)

    @classmethod
    def not_applicable(cls, intermediate=False):
        return cls(
            PropertyState.NOT_APPLICABLE,
            intermediate=intermediate,
        )

    @classmethod
    def failure(cls, message):
        return cls(PropertyState.ERROR, error=str(message))

    @property
    def has_value(self):
        return self.state == PropertyState.VALUE

    def __repr__(self):
        if self.state == PropertyState.VALUE:
            return f'PropertyValue(VALUE, {self.value!r})'
        if self.state == PropertyState.ERROR:
            return f'PropertyValue(ERROR, {self.error!r})'
        return f'PropertyValue({self.state.value})'

def parse_created_date(text):
    """Разбирает строку «Создано» в формате шаблона Zim."""

    text = text.strip()

    if not text.startswith('Создано'):
        return PropertyValue.absent()

    if not text.startswith('Создано '):
        return PropertyValue.failure('Неверное начало строки')

    date_text = text[len('Создано '):]

    try:
        value = datetime.strptime(date_text, '%A %d %B %Y')
    except ValueError as error:
        return PropertyValue.failure(error)

    # Проверяем точное соответствие системной локали.
    if value.strftime('%A %d %B %Y') != date_text:
        return PropertyValue.failure(
            'Дата не соответствует шаблону Zim'
        )

    # Даты без времени получают условное время 00:00:01.
    value = value.replace(
        hour=0,
        minute=0,
        second=1,
    ).astimezone()

    return PropertyValue.of(value)

def parse_internal_title(tree):
    """Извлекает внутренний заголовок заметки."""

    root = tree._etree.getroot()

    if len(root) == 0:
        return PropertyValue.absent()

    element = root[0]

    if element.tag != 'h':
        return PropertyValue.absent()

    try:
        level = int(element.attrib.get('level', 0))
    except (ValueError, TypeError):
        return PropertyValue.failure(
            'Некорректный уровень внутреннего заголовка'
        )

    if level != 1:
        return PropertyValue.absent()

    title = tree._elt_to_text(element).strip()

    if not title:
        return PropertyValue.failure('Пустой внутренний заголовок')

    return PropertyValue.of(title)

def parse_creation_date(tree):
    """Извлекает техническую дату Creation-Date."""

    date_text = tree.meta.get('Creation-Date')

    if not date_text:
        return PropertyValue.failure(
            'Отсутствует технический заголовок Creation-Date'
        )

    try:
        value = datetime.fromisoformat(date_text)

        # Приводим к локальному часовому поясу.
        # Если часовой пояс не указан, считаем время местным.
        value = value.astimezone()

    except (ValueError, TypeError) as error:
        return PropertyValue.failure(
            f'Некорректный Creation-Date: {error}'
        )

    return PropertyValue.of(value)


class PageKind(Enum):
    CONTENT = 'content'
    CONTAINER = 'container'
    PLACEHOLDER = 'placeholder'
    UNEXPECTED = 'unexpected'
    CALENDAR = 'calendar'


def is_calendar_page(record, notebook):
    """Проверяет, является ли страница календарной страницей Journal."""

    from zim.plugins import PluginManager

    try:
        journal = PluginManager.get('journal')

        if journal is None:
            return False

        settings = journal.notebook_properties(notebook)
        namespace = str(settings['namespace'])
        granularity = settings['granularity']

        namespace_parts = namespace.split(':')
        parts = record.parts

        if parts[:len(namespace_parts)] != namespace_parts:
            return False

        journal_parts = parts[len(namespace_parts):]

        expected_lengths = {
            'День': {1, 2, 3},
            'Неделя': {1, 2},
            'Месяц': {1, 2},
            'Год': {1},
        }

        if len(journal_parts) not in expected_lengths.get(
            granularity, set()
        ):
            return False

        value = parse_journal_date(
            record,
            namespace,
            granularity,
        )

        return (
            value.state == PropertyState.VALUE
            or value.intermediate
        )

    except Exception:
        return False


def classify_page(record, notebook):
    """Определяет тип страницы по записи индекса Zim."""

    if is_calendar_page(record, notebook):
        return PageKind.CALENDAR

    if not record.exists():
        return PageKind.PLACEHOLDER

    if record.hascontent:
        return PageKind.CONTENT

    if record.haschildren:
        return PageKind.CONTAINER

    return PageKind.UNEXPECTED

def collect_basic_properties(record, notebook):
    """Получает базовые свойства страницы из индекса Zim."""

    return {
        'name': PropertyValue.of(record.basename),
        'full_path': PropertyValue.of(str(record)),
        'location': PropertyValue.of(
            'КОРЕНЬ' if record.parent.isroot else str(record.parent)
        ),
        'notebook': PropertyValue.of(notebook.name),
    }

def collect_tags(record, notebook):
    """Получает теги страницы через штатный индекс Zim."""

    try:
        tags = [
            tag.name
            for tag in notebook.tags.list_tags(record)
        ]

    except IndexNotFoundError:
        return PropertyValue.failure(
            f'Страница отсутствует в индексе тегов: {record}'
        )

    return PropertyValue.of(tags)

def sort_by_path(record):
    """Ключ сортировки по полному пути."""

    return str(record).casefold()

def sort_by_name(record):
    """Ключ сортировки только по имени, затем по полному пути."""

    return (
        record.basename.casefold(),
        str(record).casefold(),
    )

def get_file_birthtime(path):
    """Получает физическое время создания файла через Linux statx."""

    try:
        libc = ctypes.CDLL(None, use_errno=True)
        statx = libc.statx

        statx.argtypes = [
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_void_p,
        ]
        statx.restype = ctypes.c_int

        buf = ctypes.create_string_buffer(256)

        result = statx(
            -100,                   # AT_FDCWD
            os.fsencode(path),
            0,
            0x0800,                 # STATX_BTIME
            buf,
        )

        if result != 0:
            error_number = ctypes.get_errno()
            return PropertyValue.failure(
                f'statx: {os.strerror(error_number)}'
            )

        mask = struct.unpack_from('@I', buf.raw, 0)[0]

        if not mask & 0x0800:
            return PropertyValue.not_applicable()

        sec, nsec = struct.unpack_from('@qI', buf.raw, 80)

        value = datetime.fromtimestamp(
            sec + nsec / 1_000_000_000
        ).astimezone()

        return PropertyValue.of(value)

    except Exception as error:
        return PropertyValue.failure(
            f'Ошибка получения btime: {error}'
        )


def collect_file_properties(
    record,
    notebook,
    requested=None,
):
    """Получает выбранные файловые свойства страницы."""

    all_names = ('size', 'mtime', 'ctime', 'btime')

    if requested is None:
        requested = set(all_names)
    else:
        requested = set(requested) & set(all_names)

    if not requested:
        return {}

    kind = classify_page(record, notebook)

    if (
        kind in (PageKind.CONTAINER, PageKind.PLACEHOLDER)
        or (kind == PageKind.CALENDAR and not record.hascontent)
    ):
        return {
            name: (
                PropertyValue.of(0)
                if name == 'size'
                else PropertyValue.not_applicable()
            )
            for name in requested
        }

    if kind == PageKind.UNEXPECTED:
        return {
            name: PropertyValue.failure(
                'Неожиданное состояние записи страницы в индексе'
            )
            for name in requested
        }

    try:
        file, folder = notebook.layout.map_page(record)
    except Exception as error:
        return {
            name: PropertyValue.failure(
                f'Ошибка получения файла страницы: {error}'
            )
            for name in requested
        }

    if not file.exists():
        return {
            name: PropertyValue.failure(
                'Файл страницы отсутствует на диске'
            )
            for name in requested
        }

    result = {}

    if 'size' in requested:
        try:
            result['size'] = PropertyValue.of(file.size())
        except Exception as error:
            result['size'] = PropertyValue.failure(error)

    for name in ('mtime', 'ctime'):
        if name not in requested:
            continue

        try:
            timestamp = getattr(file, name)()
            value = datetime.fromtimestamp(
                timestamp
            ).astimezone()
            result[name] = PropertyValue.of(value)
        except Exception as error:
            result[name] = PropertyValue.failure(error)

    if 'btime' in requested:
        result['btime'] = get_file_birthtime(file.path)

    return result


def parse_created_date_from_tree(tree):
    """Извлекает дату «Создано» непосредственно после заголовка."""

    root = tree._etree.getroot()

    if len(root) < 2:
        return PropertyValue.absent()

    title_element = root[0]

    if title_element.tag != 'h':
        return PropertyValue.absent()

    try:
        level = int(title_element.attrib.get('level', 0))
    except (ValueError, TypeError):
        return PropertyValue.failure(
            'Некорректный уровень внутреннего заголовка'
        )

    if level != 1:
        return PropertyValue.absent()

    next_element = root[1]

    if next_element.tag != 'p':
        return PropertyValue.absent()

    text = tree._elt_to_text(next_element)

    return parse_created_date(text)

def collect_properties(record, notebook):
    """Собирает все реализованные свойства страницы."""

    properties = collect_basic_properties(record, notebook)
    properties['tags'] = collect_tags(record, notebook)

    properties['journal_date'] = collect_journal_date(
        record,
        notebook,
    )

    properties.update(
        collect_file_properties(record, notebook)
    )

    kind = classify_page(record, notebook)
    properties['page_kind'] = PropertyValue.of(kind.name)

    content_property_names = (
        'internal_title',
        'created_date',
        'creation_date',
    )

    # У контейнеров и placeholders нет собственного содержимого.
    if (
        kind in (PageKind.CONTAINER, PageKind.PLACEHOLDER)
        or (kind == PageKind.CALENDAR and not record.hascontent)
    ):
        for name in content_property_names:
            properties[name] = PropertyValue.not_applicable()

        return properties

    if kind == PageKind.UNEXPECTED:
        for name in content_property_names:
            properties[name] = PropertyValue.failure(
                'Неожиданное состояние записи страницы в индексе'
            )

        return properties

    # Читаем именно сохранённый файл, не буфер открытой заметки.
    try:
        file, folder = notebook.layout.map_page(record)
        text = file.read()

        format = notebook.layout.get_format(file)
        tree = format.Parser().parse(
            text,
            file_input=True,
        )

    except Exception as error:
        for name in content_property_names:
            properties[name] = PropertyValue.failure(
                f'Ошибка чтения или разбора заметки: {error}'
            )

        return properties

    properties['internal_title'] = parse_internal_title(tree)
    properties['created_date'] = parse_created_date_from_tree(tree)
    properties['creation_date'] = parse_creation_date(tree)

    return properties


def collect_selected_properties(
    record,
    notebook,
    required_properties,
):
    """Получает только свойства, необходимые для проверки условий."""

    required = set(required_properties)
    properties = {}

    # Тип страницы определяется по записи индекса.
    if 'page_kind' in required:
        kind = classify_page(record, notebook)
        properties['page_kind'] = PropertyValue.of(kind.name)

    # Теги получаем только при необходимости.
    if 'tags' in required:
        properties['tags'] = collect_tags(record, notebook)

    # Базовые свойства берём из индекса Zim.
    basic_names = {
        'name',
        'full_path',
        'location',
        'notebook',
    }

    if required & basic_names:
        basic = collect_basic_properties(record, notebook)

        for name in required & basic_names:
            properties[name] = basic[name]

    # Дата журнала.
    if 'journal_date' in required:
        properties['journal_date'] = collect_journal_date(
            record,
            notebook,
        )

    # Файловые свойства.
    file_names = {
        'size',
        'mtime',
        'ctime',
        'btime',
    }

    requested_file_names = required & file_names

    if requested_file_names:
        properties.update(
            collect_file_properties(
                record,
                notebook,
                requested_file_names,
            )
        )

    # Свойства, для получения которых нужно читать файл заметки.
    content_names = {
        'internal_title',
        'created_date',
        'creation_date',
    }

    requested_content_names = required & content_names

    if requested_content_names:

        kind = classify_page(record, notebook)

        # У контейнеров и placeholders нет собственного содержимого.
        if (
            kind in (PageKind.CONTAINER, PageKind.PLACEHOLDER)
            or (kind == PageKind.CALENDAR and not record.hascontent)
        ):
            for name in requested_content_names:
                properties[name] = (
                    PropertyValue.not_applicable()
                )

        elif kind == PageKind.UNEXPECTED:
            for name in requested_content_names:
                properties[name] = PropertyValue.failure(
                    'Неожиданное состояние записи страницы в индексе'
                )

        else:
            # Читаем именно сохранённый файл, не буфер открытой заметки.
            try:
                file, folder = notebook.layout.map_page(record)
                text = file.read()

                format = notebook.layout.get_format(file)
                tree = format.Parser().parse(
                    text,
                    file_input=True,
                )

            except Exception as error:
                for name in requested_content_names:
                    properties[name] = PropertyValue.failure(
                        f'Ошибка чтения или разбора заметки: {error}'
                    )

            else:
                if 'internal_title' in requested_content_names:
                    properties['internal_title'] = (
                        parse_internal_title(tree)
                    )

                if 'created_date' in requested_content_names:
                    properties['created_date'] = (
                        parse_created_date_from_tree(tree)
                    )

                if 'creation_date' in requested_content_names:
                    properties['creation_date'] = (
                        parse_creation_date(tree)
                    )

    return properties


def parse_journal_date(record, namespace, granularity):
    """Извлекает календарную дату из пути страницы журнала."""

    import re
    from datetime import datetime
    from zim.datetimetz import dates_for_week, weekcalendar

    try:
        namespace = str(namespace)
        parts = record.parts
        namespace_parts = namespace.split(':')

        if parts[:len(namespace_parts)] != namespace_parts:
            return PropertyValue.not_applicable()

        journal_parts = parts[len(namespace_parts):]

        if not journal_parts:
            return PropertyValue.not_applicable()

        def parse_year(value):
            if not re.fullmatch(r'\d{4}', value):
                raise ValueError('Неверный формат года')
            year = int(value)
            datetime(year, 1, 1)
            return year

        def parse_month(value):
            if not re.fullmatch(r'\d{1,2}', value):
                raise ValueError('Неверный формат месяца')
            return int(value)

        def parse_day(value):
            if not re.fullmatch(r'\d{1,2}', value):
                raise ValueError('Неверный формат дня')
            return int(value)

        if granularity == 'День':

            if len(journal_parts) == 1:
                parse_year(journal_parts[0])
                return PropertyValue.not_applicable(intermediate=True)

            year = parse_year(journal_parts[0])

            if len(journal_parts) == 2:
                month = parse_month(journal_parts[1])
                datetime(year, month, 1)
                return PropertyValue.not_applicable(intermediate=True)

            month = parse_month(journal_parts[1])
            day = parse_day(journal_parts[2])
            value = datetime(year, month, day)

        elif granularity == 'Неделя':

            if len(journal_parts) == 1:
                parse_year(journal_parts[0])
                return PropertyValue.not_applicable(intermediate=True)

            year = parse_year(journal_parts[0])
            week_text = journal_parts[1]

            if not re.fullmatch(r'Week \d{2}', week_text):
                raise ValueError('Неверный формат номера недели')

            week = int(week_text[5:])
            start_date, end_date = dates_for_week(year, week)

            actual_year, actual_week, _ = weekcalendar(start_date)

            if (actual_year, actual_week) != (year, week):
                raise ValueError(
                    'Такой недели в указанном году не существует'
                )

            value = datetime.combine(
                start_date,
                datetime.min.time()
            )

        elif granularity == 'Месяц':

            if len(journal_parts) == 1:
                parse_year(journal_parts[0])
                return PropertyValue.not_applicable(intermediate=True)

            year = parse_year(journal_parts[0])
            month = parse_month(journal_parts[1])
            value = datetime(year, month, 1)

        elif granularity == 'Год':

            year = parse_year(journal_parts[0])
            value = datetime(year, 1, 1)

        else:
            return PropertyValue.failure(
                f'Неподдерживаемая гранулярность: {granularity}'
            )

        return PropertyValue.of(value.astimezone())

    except (ValueError, TypeError, IndexError) as error:
        return PropertyValue.failure(
            f'Некорректная дата в пути журнала: {error}'
        )

def collect_journal_date(record, notebook):
    """Получает дату страницы по настройкам Journal текущего блокнота."""

    from zim.plugins import PluginManager

    try:
        journal = PluginManager.get('journal')

        if journal is None:
            return PropertyValue.not_applicable()

        settings = journal.notebook_properties(notebook)

        namespace = settings['namespace']
        granularity = settings['granularity']

        return parse_journal_date(
            record,
            namespace,
            granularity,
        )

    except Exception as error:
        return PropertyValue.failure(
            f'Ошибка получения даты журнала: {error}'
        )
