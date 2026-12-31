"""Удаление выбранных тегов из заметок."""

from zim.formats import wiki

from .operations import (
    PageAnalysis,
    ANALYSIS_CHANGE,
    ANALYSIS_UNCHANGED,
    ANALYSIS_ERROR,
)

from .remove_tags import (
    find_page_tag_spans,
    remove_page_tag_spans,
)


class RemoveTagsOperation:

    def __init__(self, notebook):
        self.notebook = notebook

    def collect_tags(self, page):
        """Собирает имена тегов и количество их вхождений."""

        source = page.peek_get_source()

        if source is None:
            raise ValueError(
                'Не удалось прочитать исходный текст заметки'
            )

        counts = {}

        for start, end, name in find_page_tag_spans(source):
            counts[name] = counts.get(name, 0) + 1

        return counts

    def analyze_page(self, page, tree, parameters, record=None):
        """Находит и удаляет выбранные вхождения тегов."""

        source = page.peek_get_source()

        if source is None:
            return PageAnalysis(
                record=record,
                status=ANALYSIS_ERROR,
                reason='Не удалось прочитать исходный текст заметки',
            )

        try:
            selected = parameters.get('selected', {})
            selected_tags = selected.get(str(record), set())

            if not selected_tags:
                return PageAnalysis(
                    record=record,
                    status=ANALYSIS_UNCHANGED,
                    reason='Не выбраны теги для удаления',
                )

            tag_spans = find_page_tag_spans(source)

            selected_spans = [
                (start, end)
                for start, end, name in tag_spans
                if name in selected_tags
            ]

            if not selected_spans:
                return PageAnalysis(
                    record=record,
                    status=ANALYSIS_UNCHANGED,
                    reason='Выбранные теги не найдены',
                )

            removed_tags = {}

            for start, end, name in tag_spans:
                if name in selected_tags:
                    removed_tags[name] = (
                        removed_tags.get(name, 0) + 1
                    )

            modified_source = remove_page_tag_spans(
                source,
                selected_spans,
            )

            return PageAnalysis(
                record=record,
                status=ANALYSIS_CHANGE,
                changes={
                    'source': modified_source,
                    'removed': len(selected_spans),
                    'tags': removed_tags,
                },
            )

        except Exception as exc:
            return PageAnalysis(
                record=record,
                status=ANALYSIS_ERROR,
                reason='Ошибка при удалении тегов',
                error_type=type(exc).__name__,
                error_message=str(exc),
            )

    def prepare_page(self, page, tree, analysis):
        """Создаёт новое дерево из изменённого исходного текста."""

        source = analysis.changes.get('source')

        if source is None:
            raise ValueError(
                'Не найден изменённый исходный текст'
            )

        new_tree = wiki.Parser().parse(
            source,
            file_input=True,
        )

        new_tree.meta.update(tree.meta)

        return new_tree
