import locale
import unittest
from unittest.mock import patch

from zim.newfs import FilePath
from zim.notebook import Notebook, build_notebook

import note_properties.search as search


class TestSearchStateError(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        locale.setlocale(locale.LC_TIME, '')

    def test_previous_results_are_preserved_after_error(self):
        notebook, _ = build_notebook(
            FilePath('/home/nick/0 Дела')
        )

        try:
            state = search.SearchState()

            # Сначала получаем нормальные результаты.
            state.run(notebook)
            old_results = state.results

            self.assertIsNone(state.last_error)
            self.assertGreater(len(old_results), 0)

            # Имитируем неожиданную ошибку при сборе свойств.
            def broken_collect_properties(record, notebook):
                raise RuntimeError('Тестовая ошибка')

            with patch.object(
                search,
                'collect_properties',
                side_effect=broken_collect_properties,
            ):
                with self.assertRaises(RuntimeError) as context:
                    state.run(notebook)

            self.assertIn(
                'Ошибка при обработке страницы ',
                str(context.exception),
            )
            self.assertIn(
                'Тестовая ошибка',
                str(context.exception),
            )

            # Старые результаты должны сохраниться.
            self.assertIs(state.results, old_results)

            # Ошибка должна быть записана в состояние поиска.
            self.assertEqual(
                state.last_error,
                str(context.exception),
            )

        finally:
            notebook.index._db.close()
            cache = Notebook.new_from_dir.__func__.__globals__['_NOTEBOOK_CACHE']
            cache.pop(notebook.folder.uri, None)


if __name__ == '__main__':
    unittest.main()
