import unittest

from note_properties.broken_links import (
    remove_link_spans,
    remove_page_link_spans,
    find_link_spans,
    get_plain_wiki_links,
    find_broken_link_spans,
)
from note_properties.broken_links_operation import (
    BrokenLinksOperation,
)

class TestFindLinkSpans(unittest.TestCase):

    def check(self, line, expected_links):
        expected = [
            (line.index(link), line.index(link) + len(link))
            for link in expected_links
        ]

        self.assertEqual(find_link_spans(line), expected)

    def test_plain_links(self):
        self.check(
            'Текст [[Первая]] и [[Вторая]] конец',
            ['[[Первая]]', '[[Вторая]]'],
        )

    def test_repeated_links(self):
        line = '[[Одна]] и [[Одна]]'

        first = line.index('[[Одна]]')
        second = line.index('[[Одна]]', first + 1)

        self.assertEqual(
            find_link_spans(line),
            [
                (first, first + len('[[Одна]]')),
                (second, second + len('[[Одна]]')),
            ],
        )

    def test_formatted_links(self):
        self.check(
            '**[[Жирная]]** и //[[Курсивная]]//',
            ['[[Жирная]]', '[[Курсивная]]'],
        )

    def test_nested_formatting(self):
        self.check(
            '**текст //[[Внутренняя]]// ещё текст**',
            ['[[Внутренняя]]'],
        )

    def test_inline_code_is_ignored(self):
        self.check(
            "''[[НеСсылка]]'' и [[Обычная]]",
            ['[[Обычная]]'],
        )

    def test_alias(self):
        self.check(
            '[[Страница|Другой текст]]',
            ['[[Страница|Другой текст]]'],
        )

    def test_nested_link_is_one_span(self):
        self.check(
            '[[Вложенная [[Внутренняя]] ссылка]]',
            ['[[Вложенная [[Внутренняя]]'],
        )

    def test_auto_url_is_ignored(self):
        line = 'Сайт https://example.com и [[Страница]]'

        link = '[[Страница]]'
        start = line.index(link)

        self.assertEqual(
            find_link_spans(line),
            [(start, start + len(link))],
        )

    def test_links_in_blocks_except_pre_and_object(self):
        source = """Обычная [[Первая]]

'''
[[Из кода]]
'''

{{{unknown:
[[Из объекта]]
}}}

===== Заголовок [[Вторая]] =====

| Заголовок |
| --- |
| [[Третья]] |

**[[Четвёртая]]**
"""

        from note_properties.broken_links import find_page_link_spans

        expected_links = [
            '[[Первая]]',
            '[[Вторая]]',
            '[[Третья]]',
            '[[Четвёртая]]',
        ]

        expected = []
        for link in expected_links:
            start = source.index(link)
            expected.append((start, start + len(link)))

        self.assertEqual(
            find_page_link_spans(source),
            expected,
        )

    def test_table_header_is_not_scanned_for_links(self):
        from note_properties.broken_links import find_page_link_spans
        source = """| [[НеСсылка]] |
| --- |
| [[ОбычнаяСсылка]] |
"""

        link = '[[ОбычнаяСсылка]]'
        start = source.index(link)

        self.assertEqual(
            find_page_link_spans(source),
            [(start, start + len(link))],
        )

    def test_links_in_multiple_table_body_rows(self):
        from note_properties.broken_links import find_page_link_spans

        source = """| Заголовок |
| --- |
| [[Первая]] |
| [[Вторая]] |
| Текст [[Третья]] |
"""

        expected = []
        for link in ('[[Первая]]', '[[Вторая]]', '[[Третья]]'):
            start = source.index(link)
            expected.append((start, start + len(link)))

        self.assertEqual(
            find_page_link_spans(source),
            expected,
        )

class TestRemoveLinkSpans(unittest.TestCase):

    def check(self, line, links, expected):
        spans = [
            (line.index(link), line.index(link) + len(link))
            for link in links
        ]

        self.assertEqual(
            remove_link_spans(line, spans),
            expected,
        )

    def test_single_link(self):
        cases = [
            ('Текст [[Ссылка]] продолжение',
             ['[[Ссылка]]'], 'Текст продолжение'),

            ('Текст  [[Ссылка]]  продолжение',
             ['[[Ссылка]]'], 'Текст продолжение'),

            ('[[Ссылка]] текст',
             ['[[Ссылка]]'], 'текст'),

            ('текст [[Ссылка]]',
             ['[[Ссылка]]'], 'текст'),

            ('[[Ссылка]]',
             ['[[Ссылка]]'], None),
        ]

        for line, links, expected in cases:
            with self.subTest(line=line):
                self.check(line, links, expected)

    def test_adjacent_links(self):
        self.check(
            'Текст [[Ссылка]][[ДругаяСсылка]] продолжение',
            ['[[Ссылка]]', '[[ДругаяСсылка]]'],
            'Текст продолжение',
        )

    def test_multiple_links_with_spaces(self):
        self.check(
            'Текст   [[Ссылка]]   [[Другая]]   конец',
            ['[[Ссылка]]', '[[Другая]]'],
            'Текст конец',
        )

    def test_internal_spaces_are_preserved(self):
        self.check(
            'Первый   текст [[Ссылка]] второй   текст',
            ['[[Ссылка]]'],
            'Первый   текст второй   текст',
        )

    def test_trailing_spaces_are_removed(self):
        self.assertEqual(
            remove_link_spans('Текст [[Ссылка]]   ', [
                (6, 16),
            ]),
            'Текст',
        )

    def test_invalid_overlapping_spans(self):
        with self.assertRaises(ValueError):
            remove_link_spans('abcdefgh', [(1, 5), (3, 7)])

    def test_invalid_span(self):
        with self.assertRaises(ValueError):
            remove_link_spans('abc', [(1, 5)])

class TestGetPlainWikiLinks(unittest.TestCase):

    def test_only_plain_internal_page_links(self):
        source = """[[Страница]]
[[+Подстраница]]
[[:Корневая]]
[[Страница#Заголовок]]
[[#Заголовок]]
[[https://example.com]]
[[mailto:test@example.com]]
[[wp?Wikipedia]]
[[./файл.pdf]]
[[Страница|Другой текст]]
"""

        from zim.formats import wiki

        tree = wiki.Parser().parse(source)

        self.assertEqual(
            get_plain_wiki_links(tree),
            [
                {'href': 'Страница', 'text': 'Страница'},
                {'href': '+Подстраница', 'text': '+Подстраница'},
                {'href': ':Корневая', 'text': ':Корневая'},
            ],
        )

    def test_repeated_links_are_kept(self):
        from zim.formats import wiki

        tree = wiki.Parser().parse(
            '[[Одна]] и [[Одна]]'
        )

        self.assertEqual(
            get_plain_wiki_links(tree),
            [
                {'href': 'Одна', 'text': 'Одна'},
                {'href': 'Одна', 'text': 'Одна'},
            ],
        )

class TestResolveBrokenLinks(unittest.TestCase):

    def test_page_existence(self):
        import tempfile

        from zim.newfs import LocalFolder
        from zim.notebook import Notebook
        from zim.notebook.page import HRef, Path

        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = 'Content-Type: text/x-zim-wiki\n\n'

            folder.file('Существующая.txt').write(
                header + 'Содержимое'
            )

            folder.folder('Родитель').file('Дочерняя.txt').write(
                header + 'Содержимое'
            )

            folder.file('Источник.txt').write(
                header +
                '[[Существующая]]\n'
                '[[Отсутствующая]]\n'
                '[[Родитель]]\n'
            )

            notebook = Notebook.new_from_dir(folder)

            try:
                notebook.index.update()

                source = Path('Источник')

                cases = [
                    ('Существующая', True),
                    ('Отсутствующая', False),
                    ('Родитель', True),
                ]

                for href_text, expected_exists in cases:
                    with self.subTest(href=href_text):
                        href = HRef.new_from_wiki_link(href_text)
                        target = notebook.pages.resolve_link(
                            source, href
                        )
                        page = notebook.get_page(target)

                        self.assertEqual(
                            page.exists(),
                            expected_exists,
                        )

            finally:
                notebook.index._db.close()

                cache = (
                    Notebook.new_from_dir
                    .__func__.__globals__['_NOTEBOOK_CACHE']
                )
                cache.pop(folder.uri, None)

    def test_find_broken_link_spans(self):
        import tempfile

        from zim.newfs import LocalFolder
        from zim.notebook import Notebook
        from zim.notebook.page import Path

        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = 'Content-Type: text/x-zim-wiki\n\n'

            folder.file('Существующая.txt').write(
                header + 'Содержимое'
            )

            folder.folder('Родитель').file('Дочерняя.txt').write(
                header + 'Содержимое'
            )

            source = (
                '[[Существующая]]\n'
                '[[Родитель]]\n'
                '[[Отсутствующая]]\n'
                '[[Отсутствующая|Другой текст]]\n'
                '[[Существующая#Заголовок]]\n'
                '[[https://example.com]]\n'
                '[[Вложенная [[Внутренняя]] ссылка]]\n'
            )

            folder.file('Источник.txt').write(header + source)

            notebook = Notebook.new_from_dir(folder)

            try:
                notebook.index.update()

                page = notebook.get_page(Path('Источник'))

                spans = find_broken_link_spans(
                    source,
                    page,
                    notebook,
                )

                link = '[[Отсутствующая]]'
                start = source.index(link)

                self.assertEqual(
                    spans,
                    [(start, start + len(link))],
                )

            finally:
                notebook.index._db.close()

                cache = (
                    Notebook.new_from_dir
                    .__func__.__globals__['_NOTEBOOK_CACHE']
                )
                cache.pop(folder.uri, None)

    def test_find_absolute_broken_link_spans(self):
        import tempfile

        from zim.newfs import LocalFolder
        from zim.notebook import Notebook
        from zim.notebook.page import Path

        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = 'Content-Type: text/x-zim-wiki\n\n'

            folder.folder('Ветка').file('Подстраница.txt').write(
                header + 'Содержимое'
            )

            source = (
                '[[:Ветка:Подстраница]]\n'
                '[[:Ветка:Отсутствующая]]\n'
            )

            folder.file('Источник.txt').write(header + source)

            notebook = Notebook.new_from_dir(folder)

            try:
                notebook.index.update()

                page = notebook.get_page(Path('Источник'))

                spans = find_broken_link_spans(
                    source,
                    page,
                    notebook,
                )

                link = '[[:Ветка:Отсутствующая]]'
                start = source.index(link)

                self.assertEqual(
                    spans,
                    [(start, start + len(link))],
                )

            finally:
                notebook.index._db.close()

                cache = (
                    Notebook.new_from_dir
                    .__func__.__globals__['_NOTEBOOK_CACHE']
                )
                cache.pop(folder.uri, None)

    def test_find_repeated_broken_links(self):
        import tempfile

        from zim.newfs import LocalFolder
        from zim.notebook import Notebook
        from zim.notebook.page import Path

        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = 'Content-Type: text/x-zim-wiki\n\n'

            source = (
                'Текст [[Отсутствующая]] '
                'и снова [[Отсутствующая]] конец\n'
            )

            folder.file('Источник.txt').write(header + source)

            notebook = Notebook.new_from_dir(folder)

            try:
                notebook.index.update()

                page = notebook.get_page(Path('Источник'))

                spans = find_broken_link_spans(
                    source,
                    page,
                    notebook,
                )

                link = '[[Отсутствующая]]'
                first = source.index(link)
                second = source.index(link, first + len(link))

                self.assertEqual(
                    spans,
                    [
                        (first, first + len(link)),
                        (second, second + len(link)),
                    ],
                )

            finally:
                notebook.index._db.close()

                cache = (
                    Notebook.new_from_dir
                    .__func__.__globals__['_NOTEBOOK_CACHE']
                )
                cache.pop(folder.uri, None)

    def test_find_and_remove_broken_links(self):
        import tempfile

        from zim.newfs import LocalFolder
        from zim.notebook import Notebook
        from zim.notebook.page import Path

        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = (
                'Content-Type: text/x-zim-wiki\n'
                'Creation-Date: 2026-12-30\n'
                '\n'
            )

            folder.file('Существующая.txt').write(
                header + 'Содержимое'
            )

            source = (
                'Первая [[Существующая]] строка\n'
                'Вторая [[Отсутствующая]] строка\n'
                '[[ЕщёОднаОтсутствующая]]\n'
                'Последняя строка\n'
            )

            folder.file('Источник.txt').write(header + source)

            notebook = Notebook.new_from_dir(folder)

            try:
                notebook.index.update()

                page = notebook.get_page(Path('Источник'))

                spans = find_broken_link_spans(
                    source,
                    page,
                    notebook,
                )

                result = remove_page_link_spans(source, spans)

                self.assertEqual(
                    result,
                    (
                        'Первая [[Существующая]] строка\n'
                        'Вторая строка\n'
                        'Последняя строка\n'
                    ),
                )

            finally:
                notebook.index._db.close()

                cache = (
                    Notebook.new_from_dir
                    .__func__.__globals__['_NOTEBOOK_CACHE']
                )
                cache.pop(folder.uri, None)

    def test_find_relative_broken_link_spans(self):
        import tempfile

        from zim.newfs import LocalFolder
        from zim.notebook import Notebook
        from zim.notebook.page import Path

        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = 'Content-Type: text/x-zim-wiki\n\n'

            folder.folder('Ветка').file('Источник.txt').write(
                header +
                '[[+Подстраница]]\n'
                '[[+Отсутствующая]]\n'
            )

            folder.folder('Ветка').folder('Источник').file(
                'Подстраница.txt'
            ).write(header + 'Содержимое')

            notebook = Notebook.new_from_dir(folder)

            try:
                notebook.index.update()

                page = notebook.get_page(
                    Path('Ветка:Источник')
                )

                source = (
                    '[[+Подстраница]]\n'
                    '[[+Отсутствующая]]\n'
                )

                spans = find_broken_link_spans(
                    source,
                    page,
                    notebook,
                )

                link = '[[+Отсутствующая]]'
                start = source.index(link)

                self.assertEqual(
                    spans,
                    [(start, start + len(link))],
                )

            finally:
                notebook.index._db.close()

                cache = (
                    Notebook.new_from_dir
                    .__func__.__globals__['_NOTEBOOK_CACHE']
                )
                cache.pop(folder.uri, None)

    def test_resolve_link_in_correct_namespace(self):
        import tempfile

        from zim.newfs import LocalFolder
        from zim.notebook import Notebook
        from zim.notebook.page import HRef, Path

        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = 'Content-Type: text/x-zim-wiki\n\n'

            folder.file('Источник.txt').write(
                header + '[[ОбщееИмя]]'
            )
            folder.folder('ДругаяВетка').file('ОбщееИмя.txt').write(
                header + 'Настоящая страница'
            )

            folder.folder('Ветка').file('Источник.txt').write(
                header + '[[ОбщееИмя]]\n[[:Ветка:ОбщееИмя]]'
            )
            folder.folder('Ветка').file('ОбщееИмя.txt').write(
                header + 'Настоящая страница'
            )

            notebook = Notebook.new_from_dir(folder)

            try:
                notebook.index.update()

                cases = [
                    ('Источник', 'ОбщееИмя', False),
                    ('Ветка:Источник', 'ОбщееИмя', True),
                    ('Ветка:Источник', ':Ветка:ОбщееИмя', True),
                ]

                for source_name, href_text, expected_exists in cases:
                    with self.subTest(
                        source=source_name,
                        href=href_text,
                    ):
                        source = Path(source_name)
                        href = HRef.new_from_wiki_link(href_text)
                        target = notebook.pages.resolve_link(
                            source, href
                        )
                        page = notebook.get_page(target)

                        self.assertEqual(
                            page.exists(),
                            expected_exists,
                        )

            finally:
                notebook.index._db.close()

                cache = (
                    Notebook.new_from_dir
                    .__func__.__globals__['_NOTEBOOK_CACHE']
                )
                cache.pop(folder.uri, None)

if __name__ == '__main__':
    unittest.main()

class TestRemovePageLinkSpans(unittest.TestCase):

    def check(self, source, links, expected):
        spans = [
            (source.index(link), source.index(link) + len(link))
            for link in links
        ]

        self.assertEqual(
            remove_page_link_spans(source, spans),
            expected,
        )

    def test_remove_link_between_text(self):
        self.check(
            'Первый [[Ссылка]] второй\n',
            ['[[Ссылка]]'],
            'Первый второй\n',
        )

    def test_remove_entire_link_line(self):
        self.check(
            'Первая строка\n[[Ссылка]]\nПоследняя строка\n',
            ['[[Ссылка]]'],
            'Первая строка\nПоследняя строка\n',
        )

    def test_preserve_unmodified_lines(self):
        self.check(
            'Первая строка\nТекст [[Ссылка]] конец\nПоследняя строка\n',
            ['[[Ссылка]]'],
            'Первая строка\nТекст конец\nПоследняя строка\n',
        )

    def test_remove_multiple_links_on_one_line(self):
        self.check(
            'Начало [[Первая]] середина [[Вторая]] конец\n',
            ['[[Первая]]', '[[Вторая]]'],
            'Начало середина конец\n',
        )

    def test_preserve_file_header(self):
        source = (
            'Content-Type: text/x-zim-wiki\n'
            'Creation-Date: 2026-12-30\n'
            '\n'
            'Текст [[Ссылка]]\n'
        )

        self.check(
            source,
            ['[[Ссылка]]'],
            (
                'Content-Type: text/x-zim-wiki\n'
                'Creation-Date: 2026-12-30\n'
                '\n'
                'Текст\n'
            ),
        )

    def test_remove_empty_line_without_final_newline(self):
        self.check(
            'Текст\n[[Ссылка]]',
            ['[[Ссылка]]'],
            'Текст\n',
        )

    def test_no_spans(self):
        source = 'Первая строка\nВторая строка\n'

        self.assertEqual(
            remove_page_link_spans(source, []),
            source,
        )

class TestBrokenLinksOperation(unittest.TestCase):

    def test_analyze_and_prepare_page(self):
        import tempfile

        from zim.newfs import LocalFolder
        from zim.notebook import Notebook
        from zim.notebook.page import Path

        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = (
                'Content-Type: text/x-zim-wiki\n'
                'Creation-Date: 2026-12-30\n'
                '\n'
            )

            folder.file('Существующая.txt').write(
                header + 'Содержимое'
            )

            source = (
                'Первая [[Существующая]] строка\n'
                'Вторая [[Отсутствующая]] строка\n'
                'И снова [[Отсутствующая]]\n'
                '[[ЕщёОднаОтсутствующая]]\n'
            )

            folder.file('Источник.txt').write(header + source)

            notebook = Notebook.new_from_dir(folder)

            try:
                notebook.index.update()

                page = notebook.get_page(Path('Источник'))
                tree = page.get_parsetree()

                operation = BrokenLinksOperation(notebook)

                analysis = operation.analyze_page(
                    page,
                    tree,
                    {},
                    record=Path('Источник'),
                )

                self.assertEqual(
                    analysis.status,
                    'CHANGE',
                )

                self.assertEqual(
                    analysis.changes['removed'],
                    3,
                )

                self.assertEqual(
                    analysis.changes['targets'],
                    {
                        'Отсутствующая': 2,
                        'ЕщёОднаОтсутствующая': 1,
                    },
                )

                new_tree = operation.prepare_page(
                    page,
                    tree,
                    analysis,
                )

                self.assertEqual(
                    new_tree.meta,
                    tree.meta,
                )

                self.assertEqual(
                    list(new_tree.iter_elements('link')),
                    [
                        link
                        for link in tree.iter_elements('link')
                        if link.attrib.get('href') == 'Существующая'
                    ],
                )

            finally:
                notebook.index._db.close()

                cache = (
                    Notebook.new_from_dir
                    .__func__.__globals__['_NOTEBOOK_CACHE']
                )
                cache.pop(folder.uri, None)

    def test_analyze_only_selected_targets(self):
        import tempfile

        from zim.newfs import LocalFolder
        from zim.notebook import Notebook
        from zim.notebook.page import Path

        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = (
                'Content-Type: text/x-zim-wiki\n'
                'Creation-Date: 2026-12-30\n'
                '\n'
            )

            source = (
                'Ссылка на [[ЦельА]]\n'
                'Ссылка на [[ЦельБ]]\n'
            )

            folder.file('Источник.txt').write(header + source)

            notebook = Notebook.new_from_dir(folder)

            try:
                notebook.index.update()

                page = notebook.get_page(Path('Источник'))
                tree = page.get_parsetree()

                operation = BrokenLinksOperation(notebook)

                analysis = operation.analyze_page(
                    page,
                    tree,
                    {
                        'targets': {'ЦельА'},
                    },
                    record=Path('Источник'),
                )

                self.assertEqual(
                    analysis.status,
                    'CHANGE',
                )

                self.assertEqual(
                    analysis.changes['removed'],
                    1,
                )

                self.assertEqual(
                    analysis.changes['targets'],
                    {'ЦельА': 1},
                )

                new_tree = operation.prepare_page(
                    page,
                    tree,
                    analysis,
                )

                remaining_links = [
                    link.attrib.get('href')
                    for link in new_tree.iter_elements('link')
                ]

                self.assertEqual(
                    remaining_links,
                    ['ЦельБ'],
                )

            finally:
                notebook.index._db.close()

                cache = (
                    Notebook.new_from_dir
                    .__func__.__globals__['_NOTEBOOK_CACHE']
                )
                cache.pop(folder.uri, None)

class TestFindLinkSources(unittest.TestCase):

    def test_find_sources_for_multiple_targets(self):
        import tempfile

        from zim.newfs import LocalFolder
        from zim.notebook import Notebook
        from zim.notebook.page import Path

        from note_properties.broken_links import find_link_sources

        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = (
                'Content-Type: text/x-zim-wiki\n'
                'Creation-Date: 2026-12-30\n'
                '\n'
            )

            folder.file('Источник1.txt').write(
                header
                + 'Ссылка на [[ЦельА]] и [[ЦельБ]]'
            )

            folder.file('Источник2.txt').write(
                header
                + 'Ссылка на [[ЦельБ]]'
            )

            notebook = Notebook.new_from_dir(folder)

            try:
                notebook.index.update()

                sources = find_link_sources(
                    notebook,
                    [
                        Path('ЦельА'),
                        Path('ЦельБ'),
                    ],
                )

                self.assertEqual(
                    set(sources),
                    {
                        'Источник1',
                        'Источник2',
                    },
                )

                self.assertEqual(
                    sources['Источник1']['targets'],
                    {
                        'ЦельА',
                        'ЦельБ',
                    },
                )

                self.assertEqual(
                    sources['Источник2']['targets'],
                    {
                        'ЦельБ',
                    },
                )

            finally:
                notebook.index._db.close()

                cache = (
                    Notebook.new_from_dir
                    .__func__.__globals__['_NOTEBOOK_CACHE']
                )
                cache.pop(folder.uri, None)
