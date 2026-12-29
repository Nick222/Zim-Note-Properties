import locale
import unittest

from zim.newfs import FilePath
from zim.notebook import Notebook, build_notebook

from note_properties.search import (
    SearchState,
    Condition,
)


class TestSearchState(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        locale.setlocale(locale.LC_TIME, '')

    def test_search_all_pages_and_by_name(self):
        notebook, _ = build_notebook(
            FilePath('/home/nick/0 Дела')
        )

        try:
            state = SearchState()

            # Пустая группа AND должна находить все страницы.
            all_results = state.run(notebook)

            self.assertIsNone(state.last_error)
            self.assertEqual(
                len(all_results),
                sum(1 for _ in notebook.pages.walk()),
            )

            # Поиск по имени «вебинар».
            state.conditions.add(
                Condition(
                    property_key='name',
                    operator='contains',
                    value='вебинар',
                )
            )

            results = state.run(notebook)

            self.assertIsNone(state.last_error)
            self.assertEqual(len(results), 1)
            self.assertEqual(
                results[0][0].name,
                '0 Дела:2026:12:30:Вебинар',
            )

        finally:
            notebook.index._db.close()
            cache = Notebook.new_from_dir.__func__.__globals__['_NOTEBOOK_CACHE']
            cache.pop(notebook.folder.uri, None)


if __name__ == '__main__':
    unittest.main()
