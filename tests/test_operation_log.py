import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from note_properties.operation_log import OperationLogger
from note_properties.operations import (
    OperationResult,
    OperationSummary,
    RESULT_CHANGED,
    RESULT_NOT_PROCESSED,
    RESULT_UNCHANGED,
)


class TestRemoveTagsLogger(unittest.TestCase):

    def create_logger(self, temp_dir):
        logger = OperationLogger(
            notebook=SimpleNamespace(name='Тестовый блокнот'),
            operation_name='Удалить теги',
            parameters={},
            selected=['Заметка 1', 'Заметка 2', 'Заметка 3'],
        )

        patcher = patch(
            'note_properties.operation_log.LOG_DIRECTORY',
            Path(temp_dir),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        logger.start([], set())
        self.addCleanup(
            lambda: (
                logger.file.close()
                if logger.file is not None
                else None
            )
        )

        return logger

    def test_removed_tags_are_counted_across_pages(self):
        """Количество вхождений суммируется по всем заметкам."""

        with tempfile.TemporaryDirectory() as temp_dir:
            logger = self.create_logger(temp_dir)

            logger.write_result(OperationResult(
                record='Заметка 1',
                status=RESULT_CHANGED,
                changes={
                    'tags': {
                        'черновик': 3,
                        'старое': 1,
                    },
                },
            ))

            logger.write_result(OperationResult(
                record='Заметка 2',
                status=RESULT_CHANGED,
                changes={
                    'tags': {
                        'черновик': 1,
                        'временное': 2,
                    },
                },
            ))

            logger.write_result(OperationResult(
                record='Заметка 3',
                status=RESULT_UNCHANGED,
            ))

            self.assertEqual(
                logger.removed_tag_counts,
                {
                    'черновик': 4,
                    'старое': 1,
                    'временное': 2,
                },
            )

            summary = OperationSummary(
                selected=3,
                changed=2,
                unchanged=1,
            )

            logger.finish(summary)

            content = logger.path.read_text(encoding='utf-8')

            self.assertIn('Удалено уникальных тегов: 3', content)
            self.assertIn('Удалено вхождений: 7', content)
            self.assertIn('@черновик: 4', content)
            self.assertIn('@старое: 1', content)
            self.assertIn('@временное: 2', content)

    def test_not_processed_result_does_not_affect_tag_counts(self):
        """Необработанная заметка не увеличивает статистику."""

        with tempfile.TemporaryDirectory() as temp_dir:
            logger = self.create_logger(temp_dir)

            logger.write_result(OperationResult(
                record='Заметка 1',
                status=RESULT_CHANGED,
                changes={
                    'tags': {
                        'черновик': 2,
                    },
                },
            ))

            logger.write_result(OperationResult(
                record='Заметка 2',
                status=RESULT_NOT_PROCESSED,
            ))

            self.assertEqual(
                logger.removed_tag_counts,
                {'черновик': 2},
            )

    def test_other_operation_does_not_track_removed_tags(self):
        """Другие операции не получают статистику удаления тегов."""

        logger = OperationLogger(
            notebook=SimpleNamespace(name='Тестовый блокнот'),
            operation_name='Добавить теги',
            parameters={},
            selected=[],
        )

        self.assertFalse(logger.track_removed_tags)
        self.assertEqual(logger.removed_tag_counts, {})


if __name__ == '__main__':
    unittest.main()
