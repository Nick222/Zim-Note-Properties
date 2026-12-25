"""Тесты безопасного выполнения OperationRunner и журнала операций."""

import gi
gi.require_version('Gtk', '3.0')

from gi.repository import GLib

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from note_properties.operations import (
    OperationContext,
    OperationRunner,
    OperationSummary,
    OperationResult,
    RESULT_CHANGED,
    RESULT_NOT_PROCESSED,
)
from note_properties.operation_log import OperationLogger


class FakeLogger:
    def __init__(self):
        self.results = []
        self.finished = None

    def write_result(self, result):
        self.results.append(result)

    def finish(self, summary, interrupted=False):
        self.finished = (summary, interrupted)


class TestRunner(OperationRunner):
    """Подменяет обработку страниц, сохраняя настоящий механизм runner."""

    def _process_record(self, record):
        return OperationResult(
            record=record,
            status=RESULT_CHANGED,
            changes={'added': ['проект']},
        )


class BrokenLogger:
    def __init__(self):
        self.write_attempts = 0
        self.finish_called = False

    def write_result(self, result):
        self.write_attempts += 1
        raise OSError('Тестовый отказ записи журнала')

    def finish(self, summary, interrupted=False):
        self.finish_called = True


class BrokenFinishLogger:
    def __init__(self):
        self.results = []
        self.finish_attempts = 0

    def write_result(self, result):
        self.results.append(result)

    def finish(self, summary, interrupted=False):
        self.finish_attempts += 1
        raise OSError('Тестовый отказ завершения журнала')


class TestOperationRunner(unittest.TestCase):

    def test_safe_interruption(self):
        """После запроса остановки следующие страницы не обрабатываются."""

        records = ['Заметка 1', 'Заметка 2', 'Заметка 3']
        logger = FakeLogger()
        loop = GLib.MainLoop()
        runner_ref = {}

        context = OperationContext(
            notebook=None,
            records=records,
            operation=None,
            parameters={},
            summary=OperationSummary(selected=3),
            logger=logger,
        )

        def on_progress(result, summary):
            if summary.changed == 1:
                runner_ref['runner'].request_stop()

        def on_finished(summary, interrupted):
            loop.quit()

        def on_fatal_error(error):
            loop.quit()

        runner = TestRunner(
            context,
            on_progress=on_progress,
            on_finished=on_finished,
            on_fatal_error=on_fatal_error,
        )
        runner_ref['runner'] = runner

        runner.start()
        loop.run()

        summary = context.summary

        self.assertEqual(len(logger.results), 3)
        self.assertEqual(logger.results[0].status, RESULT_CHANGED)
        self.assertEqual(logger.results[1].status, RESULT_NOT_PROCESSED)
        self.assertEqual(logger.results[2].status, RESULT_NOT_PROCESSED)

        self.assertEqual(summary.changed, 1)
        self.assertEqual(summary.not_processed, 2)
        self.assertTrue(summary.validate_balance(interrupted=True))

        self.assertIsNotNone(logger.finished)
        self.assertTrue(logger.finished[1])

    def test_broken_logger_write(self):
        """Ошибка записи результата аварийно останавливает операцию."""

        records = ['Заметка 1', 'Заметка 2', 'Заметка 3']
        logger = BrokenLogger()
        loop = GLib.MainLoop()
        fatal_errors = []
        finished_called = []

        context = OperationContext(
            notebook=None,
            records=records,
            operation=None,
            parameters={},
            summary=OperationSummary(selected=3),
            logger=logger,
        )

        def on_fatal(error):
            fatal_errors.append(error)
            loop.quit()

        def on_normal_finish(summary, interrupted):
            finished_called.append(True)
            loop.quit()

        runner = TestRunner(
            context,
            on_finished=on_normal_finish,
            on_fatal_error=on_fatal,
        )

        runner.start()
        loop.run()

        summary = context.summary

        self.assertEqual(logger.write_attempts, 1)
        self.assertEqual(summary.changed, 1)
        self.assertEqual(summary.not_processed, 2)
        self.assertEqual(len(fatal_errors), 1)
        self.assertIsInstance(fatal_errors[0], OSError)
        self.assertFalse(finished_called)
        self.assertFalse(logger.finish_called)
        self.assertTrue(summary.validate_balance(interrupted=True))

    def test_broken_logger_finish(self):
        """Ошибка завершения журнала вызывает аварийный callback."""

        records = ['Заметка 1']
        logger = BrokenFinishLogger()
        loop = GLib.MainLoop()
        fatal_errors = []
        finished_called = []

        context = OperationContext(
            notebook=None,
            records=records,
            operation=None,
            parameters={},
            summary=OperationSummary(selected=1),
            logger=logger,
        )

        def on_fatal_finish(error):
            fatal_errors.append(error)
            loop.quit()

        def on_normal_finish(summary, interrupted):
            finished_called.append(True)
            loop.quit()

        runner = TestRunner(
            context,
            on_finished=on_normal_finish,
            on_fatal_error=on_fatal_finish,
        )

        runner.start()
        loop.run()

        summary = context.summary

        self.assertEqual(len(logger.results), 1)
        self.assertEqual(summary.changed, 1)
        self.assertEqual(summary.not_processed, 0)
        self.assertEqual(logger.finish_attempts, 1)
        self.assertEqual(len(fatal_errors), 1)
        self.assertIsInstance(fatal_errors[0], OSError)
        self.assertFalse(finished_called)
        self.assertTrue(summary.validate_balance(interrupted=False))

    def test_logger_creation_failure(self):
        """Ошибка создания каталога журнала не оставляет открытых файлов."""

        with tempfile.TemporaryDirectory() as temp_dir:
            blocked_path = Path(temp_dir) / 'logs'
            blocked_path.write_text('Блокировка', encoding='utf-8')

            logger = OperationLogger(
                notebook=SimpleNamespace(name='Тестовый блокнот'),
                operation_name='add-tags',
                parameters={},
                selected=['Заметка 1'],
            )

            with patch(
                'note_properties.operation_log.LOG_DIRECTORY',
                blocked_path,
            ):
                with self.assertRaises(OSError):
                    logger.start([], set())

            self.assertIsNone(logger.file)
            self.assertIsNone(logger.writer)
            self.assertIsNone(logger.path)
            self.assertTrue(blocked_path.is_file())


if __name__ == '__main__':
    unittest.main()
