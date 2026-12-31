"""Поиск и удаление тегов в исходном тексте заметок."""

import re


def find_tag_spans(line):
    """Возвращает диапазоны тегов, распознанных парсером Zim.

    Учитывает вложенное форматирование.
    Не заходит внутрь inline code.

    Каждый элемент результата:
    (начало, конец, имя_тега).
    """

    from zim.formats import wiki

    parser = wiki.wikiparser.inline_parser

    # Инициализируем регулярное выражение штатного парсера.
    if parser._re is None:
        wiki.Parser().parse('Инициализация')

    group_numbers = []
    total = 0

    for rule in parser.rules:
        count = re.compile(
            rule.pattern, re.U | re.M | re.X
        ).groups

        group_numbers.append(
            total + 2 if rule.descent else None
        )
        total += count + 1

    tags = []

    def scan(text, offset=0):
        position = 0

        while True:
            match = parser._re.search(text, position)
            if match is None:
                break

            index = int(match.lastgroup[4:])
            rule = parser.rules[index]

            if (
                rule.tag == 'tag'
                and getattr(rule.process, '__name__', None)
                == 'parse_tag'
            ):
                start = offset + match.start()
                end = offset + match.end()

                tags.append((
                    start,
                    end,
                    text[match.start() + 1:match.end()],
                ))

            group_number = group_numbers[index]

            if group_number is not None:
                inner_start, inner_end = match.span(group_number)

                scan(
                    text[inner_start:inner_end],
                    offset + inner_start,
                )

            position = match.end()

    scan(line)

    return sorted(tags)

def find_page_tag_spans(source):
    """Возвращает диапазоны тегов в исходном тексте страницы.

    Исключает теги внутри verbatim-блоков и объектов Zim.
    В таблицах пропускает заголовок и строку-разделитель.
    """

    from zim.formats import wiki

    parser = wiki.Parser()
    parser.parse('Инициализация')

    block_parser = wiki.wikiparser.block_parser

    spans = []

    def scan_text(text, offset):
        for line_offset, line in _iter_lines_with_offsets(text):
            spans.extend(
                (
                    offset + line_offset + start,
                    offset + line_offset + end,
                    name,
                )
                for start, end, name in find_tag_spans(line)
            )

    position = 0

    for match in block_parser._re.finditer(source):
        index = int(match.lastgroup[4:])
        rule = block_parser.rules[index]
        start, end = match.span()

        if rule.tag not in ('pre', 'object', 'table'):
            continue

        scan_text(source[position:start], position)

        if rule.tag == 'table':
            lines = match.group().splitlines(True)
            offset = start

            for line_number, line in enumerate(lines):
                if line_number >= 2:
                    scan_text(line, offset)

                offset += len(line)

        position = end

    scan_text(source[position:], position)

    return sorted(spans)


def _iter_lines_with_offsets(text):
    """Возвращает строки текста вместе с их начальными позициями."""

    offset = 0

    for line in text.splitlines(True):
        yield offset, line.rstrip('\n')
        offset += len(line)

def remove_tag_spans(line, spans):
    """Удаляет теги по диапазонам символов в одной строке.

    spans — последовательность пар (start, end).
    Возвращает None, если после удаления строка пуста.
    """

    spans = sorted(spans)

    previous_end = 0

    for start, end in spans:
        if not (0 <= start < end <= len(line)):
            raise ValueError('Некорректный диапазон тега')

        if start < previous_end:
            raise ValueError('Пересекающиеся диапазоны тегов')

        previous_end = end

    if not spans:
        return line

    marker = '\x00'

    if marker in line:
        raise ValueError('Недопустимый символ в исходной строке')

    parts = []
    position = 0

    for start, end in spans:
        parts.append(line[position:start])
        parts.append(marker)
        position = end

    parts.append(line[position:])
    result = ''.join(parts)

    def replace_removed(match):
        before = match.start() > 0
        after = match.end() < len(result)

        has_whitespace = any(
            char.isspace() for char in match.group()
        )

        if before and after and has_whitespace:
            return ' '

        return ''

    result = re.sub(
        r'(?:\s*\x00+\s*)+',
        replace_removed,
        result,
    )

    result = result.rstrip()

    return result if result.strip() else None

def remove_page_tag_spans(source, spans):
    """Удаляет выбранные теги из исходного текста страницы.

    Сохраняет переводы строк и остальные части исходника.
    Пустые после удаления строки исключаются.
    """

    spans_by_line = {}
    lines = list(_iter_lines_with_offsets(source))

    for start, end in spans:
        line_index = None

        for index, (offset, line) in enumerate(lines):
            if offset <= start and end <= offset + len(line):
                line_index = index
                break

        if line_index is None:
            raise ValueError(
                'Диапазон тега не соответствует строке'
            )

        offset, line = lines[line_index]

        spans_by_line.setdefault(line_index, []).append((
            start - offset,
            end - offset,
        ))

    result = []

    for index, (offset, line) in enumerate(lines):
        if index + 1 < len(lines):
            next_offset = lines[index + 1][0]
        else:
            next_offset = len(source)

        line_ending = source[offset + len(line):next_offset]

        line_spans = spans_by_line.get(index, [])

        if not line_spans:
            result.append(line + line_ending)
            continue

        cleaned = remove_tag_spans(line, line_spans)

        if cleaned is not None:
            result.append(cleaned + line_ending)

    return ''.join(result)
