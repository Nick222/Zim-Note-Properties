"""Удаление ссылок на отсутствующие страницы."""

from zim.formats import wiki

from .operations import (
    PageAnalysis,
    ANALYSIS_CHANGE,
    ANALYSIS_UNCHANGED,
    ANALYSIS_ERROR,
)

from .broken_links import (
    find_broken_links,
    remove_page_link_spans,
)


class BrokenLinksOperation:

    def __init__(self, notebook):
        self.notebook = notebook

    def analyze_page(self, page, tree, parameters, record=None):
        """Находит ссылки на отсутствующие страницы."""

        source = page.peek_get_source()

        if source is None:
            return PageAnalysis(
                record=record,
                status=ANALYSIS_ERROR,
                reason='Не удалось прочитать исходный текст заметки',
            )

        try:
            broken_links = find_broken_links(
                source,
                page,
                self.notebook,
                targets=parameters.get('targets'),
            )

            if not broken_links:
                return PageAnalysis(
                    record=record,
                    status=ANALYSIS_UNCHANGED,
                    reason='Висячие ссылки не найдены',
                )

            spans = [
                item['span']
                for item in broken_links
            ]

            targets = {}

            for item in broken_links:
                target = item['target']
                targets[target] = targets.get(target, 0) + 1

            modified_source = remove_page_link_spans(
                source,
                spans,
            )

            return PageAnalysis(
                record=record,
                status=ANALYSIS_CHANGE,
                changes={
                    'source': modified_source,
                    'removed': len(spans),
                    'targets': targets,
                },
            )

        except Exception as exc:
            return PageAnalysis(
                record=record,
                status=ANALYSIS_ERROR,
                reason='Ошибка при поиске висячих ссылок',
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
