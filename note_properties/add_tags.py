"""Массовое добавление тегов в заметки Zim."""

import re
from .operations import (
    PageAnalysis,
    ANALYSIS_CHANGE,
    ANALYSIS_UNCHANGED,
    ANALYSIS_ERROR,
)
from zim.formats import HEADING, TAG

TAG_PATTERN = re.compile(r'@?(\w+)\Z', re.UNICODE)


class AddTagsOperation:

    def parse_input(self, text):
        """Разбирает и проверяет введённые теги.

        Возвращает:
            tags — уникальные имена тегов без @;
            errors — список некорректных токенов.
        """

        tokens = re.split(r'[\s]+', text.strip()) if text.strip() else []

        if not tokens:
            return [], ['Не указан ни один тег']

        tags = []
        errors = []
        seen = set()

        for token in tokens:
            if not TAG_PATTERN.fullmatch(token):
                errors.append(token)
                continue

            name = TAG_PATTERN.fullmatch(token).group(1)

            if name not in seen:
                seen.add(name)
                tags.append(name)

        return tags, errors

    def analyze_page(self, page, tree, parameters, record=None):
        """Анализирует заметку и определяет, какие теги нужно добавить."""

        requested_tags = parameters.get('tags', [])

        if not requested_tags:
            return PageAnalysis(
                record=record,
                status=ANALYSIS_ERROR,
                reason='Не указаны теги для добавления',
            )

        existing_tags = set(tree.iter_tag_names())

        tags_to_add = [
            tag for tag in requested_tags
            if tag not in existing_tags
        ]

        if not tags_to_add:
            return PageAnalysis(
                record=record,
                status=ANALYSIS_UNCHANGED,
                reason='Все указанные теги уже присутствуют',
            )

        return PageAnalysis(
            record=record,
            status=ANALYSIS_CHANGE,
            changes={'added': tags_to_add},
        )

    def prepare_page(self, page, tree, analysis):
        """Создаёт изменённую копию ParseTree, не сохраняя страницу."""

        new_tree = tree.copy()
        new_tree.meta.update(tree.meta)

        tags_to_add = analysis.changes.get('added', [])

        if not tags_to_add:
            return new_tree

        root = new_tree._etree.getroot()

        header_end = self._get_header_end(new_tree)
        tag_index = self._find_tag_paragraph(new_tree, header_end)

        if tag_index is not None:
            paragraph = root[tag_index]
            children = list(paragraph)

            for name in tags_to_add:
                if children:
                    children[-1].tail = ' '

                tag = paragraph.makeelement(TAG, {'name': name})
                tag.text = '@' + name
                tag.tail = '\n'
                paragraph.append(tag)
                children.append(tag)

            return new_tree

        paragraph = root.makeelement('p', {})

        for index, name in enumerate(tags_to_add):
            tag = paragraph.makeelement(TAG, {'name': name})
            tag.text = '@' + name
            tag.tail = '\n' if index == len(tags_to_add) - 1 else ' '
            paragraph.append(tag)

        root.insert(header_end + 1, paragraph)
        paragraph.tail = '\n'

        return new_tree

    def _get_header_end(self, tree):
        """Возвращает индекс последнего элемента заголовочной части."""

        root = tree._etree.getroot()
        children = list(root)

        if not children or children[0].tag != HEADING:
            return -1

        header_end = 0

        if len(children) < 2:
            return header_end

        next_element = children[1]

        if next_element.tag != 'p':
            return header_end

        # Следующий абзац может быть строкой «Создано ...».
        text = tree._elt_to_text(next_element).strip()

        if text.startswith('Создано'):
            return 1

        # Либо подзаголовком стенограммы — абзацем с <code>.
        if (
            len(next_element)
            and any(child.tag == 'code' for child in next_element)
        ):
            return 1

        return header_end

    def _find_tag_paragraph(self, tree, header_end):
        """Ищет отдельный абзац тегов сразу после заголовочной части."""

        root = tree._etree.getroot()
        next_index = header_end + 1

        if next_index >= len(root):
            return None

        element = root[next_index]

        if element.tag != 'p':
            return None

        children = list(element)

        if not children or not all(child.tag == 'tag' for child in children):
            return None

        return next_index
