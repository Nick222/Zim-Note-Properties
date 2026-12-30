import re

def find_link_sources(notebook, targets):
    """Находит заметки, ссылающиеся на выбранные страницы.

    Возвращает словарь:
    {
        'ПутьИсточника': {
            'record': Path,
            'targets': {'Цель1', 'Цель2'},
        },
    }
    """

    from zim.notebook.index import IndexNotFoundError
    from zim.notebook.index.links import LINK_DIR_BACKWARD

    sources = {}

    for target in targets:
        try:
            backlinks = notebook.links.list_links(
                target,
                LINK_DIR_BACKWARD,
            )
        except IndexNotFoundError:
            continue

        for link in backlinks:
            source_name = str(link.source)

            if source_name not in sources:
                sources[source_name] = {
                    'record': link.source,
                    'targets': set(),
                }

            sources[source_name]['targets'].add(
                str(target)
            )

    return sources

def remove_link_spans(line, spans):
    """Удаляет ссылки по диапазонам символов в одной строке.

    spans — последовательность пар (start, end).
    Возвращает None, если после удаления строка пуста.
    """

    spans = sorted(spans)

    previous_end = 0
    for start, end in spans:
        if not (0 <= start < end <= len(line)):
            raise ValueError('Некорректный диапазон ссылки')

        if start < previous_end:
            raise ValueError('Пересекающиеся диапазоны ссылок')

        previous_end = end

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

def find_link_spans(line):
    """Возвращает диапазоны wiki-ссылок, распознанных парсером Zim.

    Учитывает вложенное форматирование.
    Не заходит внутрь inline code.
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

    spans = []

    def scan(text, offset=0):
        position = 0

        while True:
            match = parser._re.search(text, position)
            if match is None:
                break

            index = int(match.lastgroup[4:])
            rule = parser.rules[index]

            if (
                rule.tag == 'link'
                and getattr(rule.process, '__name__', None) == 'parse_link'
            ):
                spans.append((
                    offset + match.start(),
                    offset + match.end(),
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

    return sorted(spans)

def find_page_link_spans(source):
    """Возвращает диапазоны wiki-ссылок в исходном тексте страницы.

    Исключает ссылки внутри verbatim-блоков и объектов Zim.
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
                (offset + line_offset + start,
                 offset + line_offset + end)
                for start, end in find_link_spans(line)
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

def get_plain_wiki_links(tree):
    """Возвращает обычные внутренние ссылки на страницы.

    Исключает:
    - ссылки с альтернативным отображаемым текстом;
    - ссылки на заголовки и якоря;
    - внешние ссылки, interwiki и ссылки на файлы.

    Каждое вхождение учитывается отдельно.
    """

    from zim.formats import link_type
    from zim.notebook.page import HRef

    links = []

    for link in tree.iter_elements('link'):
        href = link.attrib.get('href', '')

        text = ''.join(
            value
            for token_type, value in link.content
            if token_type == 'T'
        )

        if href != text:
            continue

        if link_type(href) != 'page':
            continue

        href_object = HRef.new_from_wiki_link(href)

        if href_object.anchor is not None:
            continue

        links.append({
            'href': href,
            'text': text,
        })

    return links

def remove_page_link_spans(source, spans):
    """Удаляет ссылки из исходного текста страницы.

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
                'Диапазон ссылки не соответствует строке'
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

        cleaned = remove_link_spans(line, line_spans)

        if cleaned is not None:
            result.append(cleaned + line_ending)

    return ''.join(result)

def find_broken_links(source, page, notebook, targets=None):
    """Находит ссылки на отсутствующие страницы текущего блокнота.

    Если targets задан, ищет только ссылки на указанные цели.

    Возвращает список словарей:
    - span — диапазон ссылки в исходном тексте;
    - target — полный путь отсутствующей целевой страницы.
    """

    from zim.formats import wiki
    from zim.notebook.page import HRef

    target_names = (
        {str(target) for target in targets}
        if targets is not None
        else None
    )

    broken_links = []

    for start, end in find_page_link_spans(source):
        markup = source[start:end]

        # Пропускаем неполные и вложенные конструкции.
        if (
            not markup.startswith('[[')
            or not markup.endswith(']]')
            or '[[' in markup[2:-2]
            or ']]' in markup[2:-2]
        ):
            continue

        try:
            tree = wiki.Parser().parse(markup)
            links = get_plain_wiki_links(tree)
        except Exception:
            continue

        # В одном диапазоне должна находиться ровно одна
        # обычная ссылка. Неоднозначные фрагменты пропускаем.
        if len(links) != 1:
            continue

        href = HRef.new_from_wiki_link(links[0]['href'])

        if href.anchor is not None:
            continue

        target = notebook.pages.resolve_link(page, href)
        target_name = str(target)

        if (
            target_names is not None
            and target_name not in target_names
        ):
            continue

        target_page = notebook.get_page(target)

        if not target_page.exists():
            broken_links.append({
                'span': (start, end),
                'target': target_name,
            })

    return broken_links

def find_broken_link_spans(source, page, notebook, targets=None):
    """Возвращает только диапазоны висячих ссылок."""

    return [
        item['span']
        for item in find_broken_links(
            source,
            page,
            notebook,
            targets=targets,
        )
    ]
