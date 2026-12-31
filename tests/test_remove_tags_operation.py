import unittest
import tempfile

from zim.newfs import LocalFolder
from zim.notebook import Notebook
from zim.notebook.page import Path

from note_properties.remove_tags_operation import (
    RemoveTagsOperation,
)


class TestRemoveTagsOperation(unittest.TestCase):

    def create_notebook(self, tmp):
        folder = LocalFolder(tmp)
        folder.file('notebook.zim').write('')

        header = (
            'Content-Type: text/x-zim-wiki\n'
            'Creation-Date: 2026-12-30\n'
            '\n'
        )

        source = (
            'Первая строка @один\n'
            'Вторая строка: @один @два\n'
        )

        folder.file('Источник.txt').write(header + source)

        notebook = Notebook.new_from_dir(folder)
        notebook.index.update()

        return folder, notebook, source

    def close_notebook(self, folder, notebook):
        notebook.index._db.close()

        cache = (
            Notebook.new_from_dir
            .__func__.__globals__['_NOTEBOOK_CACHE']
        )
        cache.pop(folder.uri, None)

    def test_remove_only_selected_tag_and_all_occurrences(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, notebook, source = self.create_notebook(tmp)

            try:
                page_path = Path('Источник')
                page = notebook.get_page(page_path)
                tree = page.get_parsetree()

                operation = RemoveTagsOperation(notebook)

                analysis = operation.analyze_page(
                    page,
                    tree,
                    {
                        'selected': {
                            str(page_path): {'один'},
                        },
                    },
                    record=page_path,
                )

                self.assertEqual(analysis.status, 'CHANGE')
                self.assertEqual(analysis.changes['removed'], 2)
                self.assertEqual(
                    analysis.changes['tags'],
                    {'один': 2},
                )

                self.assertEqual(
                    analysis.changes['source'],
                    (
                        'Content-Type: text/x-zim-wiki\n'
                        'Creation-Date: 2026-12-30\n'
                        '\n'
                        'Первая строка\n'
                        'Вторая строка: @два\n'
                    ),
                )

                new_tree = operation.prepare_page(
                    page,
                    tree,
                    analysis,
                )

                self.assertEqual(new_tree.meta, tree.meta)

                remaining_tags = [
                    tag.attrib.get('name')
                    for tag in new_tree.iter_elements('tag')
                ]

                self.assertEqual(remaining_tags, ['два'])

            finally:
                self.close_notebook(folder, notebook)

    def test_collect_tags_counts_all_occurrences(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, notebook, source = self.create_notebook(tmp)

            try:
                page = notebook.get_page(Path('Источник'))
                operation = RemoveTagsOperation(notebook)

                self.assertEqual(
                    operation.collect_tags(page),
                    {
                        'один': 2,
                        'два': 1,
                    },
                )

            finally:
                self.close_notebook(folder, notebook)

    def test_collect_tags_without_tags(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = LocalFolder(tmp)
            folder.file('notebook.zim').write('')

            header = (
                'Content-Type: text/x-zim-wiki\n'
                'Creation-Date: 2026-12-30\n'
                '\n'
            )
            folder.file('Источник.txt').write(
                header + 'Обычный текст без тегов\n'
            )

            notebook = Notebook.new_from_dir(folder)
            notebook.index.update()

            try:
                page = notebook.get_page(Path('Источник'))
                operation = RemoveTagsOperation(notebook)

                self.assertEqual(
                    operation.collect_tags(page),
                    {},
                )

            finally:
                self.close_notebook(folder, notebook)

    def test_no_selected_tags(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, notebook, source = self.create_notebook(tmp)

            try:
                page_path = Path('Источник')
                page = notebook.get_page(page_path)
                tree = page.get_parsetree()

                operation = RemoveTagsOperation(notebook)

                analysis = operation.analyze_page(
                    page,
                    tree,
                    {
                        'selected': {
                            str(page_path): {'несуществующий'},
                        },
                    },
                    record=page_path,
                )

                self.assertEqual(analysis.status, 'UNCHANGED')

            finally:
                self.close_notebook(folder, notebook)


if __name__ == '__main__':
    unittest.main()
