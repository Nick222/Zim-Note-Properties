import unittest


class TestFindTagSpans(unittest.TestCase):

    def check(self, line, expected_tags):
        from note_properties.remove_tags import find_tag_spans

        expected = []
        for tag in expected_tags:
            start = line.index(tag)
            expected.append((start, start + len(tag), tag[1:]))

        self.assertEqual(find_tag_spans(line), expected)

    def test_plain_tags(self):
        self.check(
            'Текст @первый и @второй конец',
            ['@первый', '@второй'],
        )

    def test_repeated_tags(self):
        line = '@один и @один'
        first = line.index('@один')
        second = line.index('@один', first + 1)

        from note_properties.remove_tags import find_tag_spans

        self.assertEqual(
            find_tag_spans(line),
            [
                (first, first + len('@один'), 'один'),
                (second, second + len('@один'), 'один'),
            ],
        )

    def test_tag_after_whitespace(self):
        self.check(
            'Текст\n@новый\t@ещё',
            ['@новый', '@ещё'],
        )

    def test_tag_inside_formatting(self):
        self.check(
            '**@жирный** и //@курсив//',
            ['@жирный', '@курсив'],
        )

    def test_nested_formatting(self):
        self.check(
            '**текст //@внутренний// ещё текст**',
            ['@внутренний'],
        )

    def test_inline_code_is_ignored(self):
        self.check(
            "''@не_тег'' и @обычный",
            ['@обычный'],
        )

    def test_tag_must_start_after_whitespace(self):
        self.check(
            'email@example.com текст@не_тег и @тег',
            ['@тег'],
        )


class TestFindPageTagSpans(unittest.TestCase):

    def check(self, source, expected_tags):
        from note_properties.remove_tags import find_page_tag_spans

        expected = []
        for tag in expected_tags:
            start = source.index(tag)
            expected.append((start, start + len(tag), tag[1:]))

        self.assertEqual(
            find_page_tag_spans(source),
            expected,
        )

    def test_tags_in_blocks(self):
        source = """Обычный @первый

'''
@из_кода
'''

{{{unknown:
@из_объекта
}}}

===== Заголовок @второй =====

| Заголовок @не_тег |
| --- |
| @третий |

**@четвёртый**
"""

        self.check(
            source,
            ['@первый', '@второй', '@третий', '@четвёртый'],
        )

    def test_table_header_is_not_scanned(self):
        source = """| @не_тег |
| --- |
| @обычный |
"""

        self.check(source, ['@обычный'])

    def test_multiple_table_body_rows(self):
        source = """| Заголовок |
| --- |
| @первый |
| @второй |
| Текст @третий |
"""

        self.check(
            source,
            ['@первый', '@второй', '@третий'],
        )

class TestRemoveTagSpans(unittest.TestCase):

    def check(self, line, expected):
        from note_properties.remove_tags import remove_tag_spans

        spans = [
            (start, start + len(tag), tag[1:])
            for tag in self.tags
            for start in [line.index(tag)]
        ]

        self.assertEqual(
            remove_tag_spans(
                line,
                [(start, end) for start, end, name in spans],
            ),
            expected,
        )

    def test_tag_between_words(self):
        self.tags = ['@тег']
        self.check('Текст @тег конец', 'Текст конец')

    def test_tag_at_start(self):
        self.tags = ['@тег']
        self.check('@тег Текст', 'Текст')

    def test_tag_at_end(self):
        self.tags = ['@тег']
        self.check('Текст @тег', 'Текст')

    def test_only_tag(self):
        self.tags = ['@тег']
        self.check('@тег', None)

    def test_multiple_tags(self):
        self.tags = ['@один', '@два']
        self.check('Текст @один и @два конец', 'Текст и конец')

    def test_trailing_whitespace(self):
        self.tags = ['@тег']
        self.check('Текст @тег   ', 'Текст')

    def test_no_spans(self):
        from note_properties.remove_tags import remove_tag_spans

        self.assertEqual(
            remove_tag_spans('Обычный текст', []),
            'Обычный текст',
        )

class TestRemovePageTagSpans(unittest.TestCase):

    def check(self, source, tags, expected):
        from note_properties.remove_tags import (
            find_page_tag_spans,
            remove_page_tag_spans,
        )

        all_spans = find_page_tag_spans(source)

        spans = [
            (start, end)
            for start, end, name in all_spans
            if name in tags
        ]

        self.assertEqual(
            remove_page_tag_spans(source, spans),
            expected,
        )

    def test_remove_tag_from_middle(self):
        self.check(
            'Первый @тег второй\nОбычный текст\n',
            {'тег'},
            'Первый второй\nОбычный текст\n',
        )

    def test_remove_only_tag_line(self):
        self.check(
            'Начало\n@тег\nКонец\n',
            {'тег'},
            'Начало\nКонец\n',
        )

    def test_remove_multiple_tags(self):
        self.check(
            'Текст @один и @два конец\n',
            {'один', 'два'},
            'Текст и конец\n',
        )

    def test_keep_unselected_tag(self):
        self.check(
            'Текст @один и @два конец\n',
            {'один'},
            'Текст и @два конец\n',
        )

    def test_empty_spans(self):
        from note_properties.remove_tags import remove_page_tag_spans

        source = 'Первая строка\nВторая строка\n'

        self.assertEqual(
            remove_page_tag_spans(source, []),
            source,
        )

if __name__ == '__main__':
    unittest.main()
