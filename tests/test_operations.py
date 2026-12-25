"""Проверка безопасного прерывания OperationRunner."""

import gi
gi.require_version('Gtk', '3.0')

from gi.repository import GLib

from note_properties.operations import (
    OperationContext,
    OperationRunner,
    OperationSummary,
    OperationResult,
    RESULT_CHANGED,
    RESULT_NOT_PROCESSED,
)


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


records = ['Заметка 1', 'Заметка 2', 'Заметка 3']
logger = FakeLogger()
loop = GLib.MainLoop()

context = OperationContext(
    notebook=None,
    records=records,
    operation=None,
    parameters={},
    summary=OperationSummary(selected=3),
    logger=logger,
)

runner = None


def on_progress(result, summary):
    print('Обработана:', result.record)

    # После первой заметки запрашиваем прерывание.
    if summary.changed == 1:
        runner.request_stop()


def on_finished(summary, interrupted):
    print('Операция завершена.')
    print('Прервана:', interrupted)
    loop.quit()


def on_fatal_error(error):
    print('АВАРИЙНАЯ ОШИБКА:', repr(error))
    loop.quit()


runner = TestRunner(
    context,
    on_progress=on_progress,
    on_finished=on_finished,
    on_fatal_error=on_fatal_error,
)

runner.start()
loop.run()

summary = context.summary

print()
print('Результаты журнала:')
for result in logger.results:
    print(result.record, result.status)

print()
print('Сводка:')
print('Выбрано:', summary.selected)
print('Изменено:', summary.changed)
print('Без изменений:', summary.unchanged)
print('Пропущено:', summary.skipped)
print('Ошибок:', summary.errors)
print('Исключено:', summary.excluded)
print('Не обработано:', summary.not_processed)

assert len(logger.results) == 3
assert logger.results[0].status == RESULT_CHANGED
assert logger.results[1].status == RESULT_NOT_PROCESSED
assert logger.results[2].status == RESULT_NOT_PROCESSED

assert summary.changed == 1
assert summary.not_processed == 2
assert summary.validate_balance(interrupted=True)

assert logger.finished is not None
assert logger.finished[1] is True

print()
print('ВСЕ ПРОВЕРКИ ПРЕРЫВАНИЯ ПРОЙДЕНЫ.')


# --------------------------------------------------
# Проверка аварийного отказа журнала.
# --------------------------------------------------

class BrokenLogger:
    def __init__(self):
        self.write_attempts = 0
        self.finish_called = False

    def write_result(self, result):
        self.write_attempts += 1
        raise OSError('Тестовый отказ записи журнала')

    def finish(self, summary, interrupted=False):
        self.finish_called = True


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

print()
print('Проверка аварийного отказа журнала:')
print('Попыток записи:', logger.write_attempts)
print('Изменено:', summary.changed)
print('Не обработано:', summary.not_processed)
print('Вызов аварийного callback:', len(fatal_errors))
print('Обычное завершение:', bool(finished_called))
print('Вызов logger.finish:', logger.finish_called)

assert logger.write_attempts == 1
assert summary.changed == 1
assert summary.not_processed == 2
assert len(fatal_errors) == 1
assert isinstance(fatal_errors[0], OSError)
assert not finished_called
assert not logger.finish_called
assert summary.validate_balance(interrupted=True)

print('ТЕСТ АВАРИЙНОГО ОТКАЗА ПРОЙДЕН.')


# --------------------------------------------------
# Проверка отказа logger.finish().
# --------------------------------------------------

class BrokenFinishLogger:
    def __init__(self):
        self.results = []
        self.finish_attempts = 0

    def write_result(self, result):
        self.results.append(result)

    def finish(self, summary, interrupted=False):
        self.finish_attempts += 1
        raise OSError('Тестовый отказ завершения журнала')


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

print()
print('Проверка отказа logger.finish():')
print('Записей результатов:', len(logger.results))
print('Попыток завершения журнала:', logger.finish_attempts)
print('Изменено:', summary.changed)
print('Не обработано:', summary.not_processed)
print('Вызов аварийного callback:', len(fatal_errors))
print('Обычное завершение:', bool(finished_called))

assert len(logger.results) == 1
assert summary.changed == 1
assert summary.not_processed == 0
assert logger.finish_attempts == 1
assert len(fatal_errors) == 1
assert isinstance(fatal_errors[0], OSError)
assert not finished_called
assert summary.validate_balance(interrupted=False)

print('ТЕСТ ОТКАЗА ЗАВЕРШЕНИЯ ЖУРНАЛА ПРОЙДЕН.')


# --------------------------------------------------
# Проверка отказа при создании файла журнала.
# --------------------------------------------------

import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from note_properties.operation_log import OperationLogger


with tempfile.TemporaryDirectory() as temp_dir:
    # Вместо каталога logs создаём обычный файл.
    # Создать каталог по этому пути невозможно.
    blocked_path = Path(temp_dir) / 'logs'
    blocked_path.write_text('Блокировка', encoding='utf-8')

    logger = OperationLogger(
        notebook=SimpleNamespace(name='Тестовый блокнот'),
        operation_name='add-tags',
        parameters={},
        selected=['Заметка 1'],
    )

    creation_error = None

    with patch('note_properties.operation_log.LOG_DIRECTORY', blocked_path):
        try:
            logger.start([], set())
        except OSError as error:
            creation_error = error

    print()
    print('Проверка отказа создания журнала:')
    print('Ошибка получена:', creation_error is not None)
    print('Тип ошибки:', type(creation_error).__name__ if creation_error else 'НЕТ')
    print('Файл журнала:', logger.file)
    print('Запись журнала:', logger.writer)
    print('Путь журнала:', logger.path)

    assert creation_error is not None
    assert logger.file is None
    assert logger.writer is None
    assert logger.path is None
    assert blocked_path.is_file()

print('ТЕСТ ОТКАЗА СОЗДАНИЯ ЖУРНАЛА ПРОЙДЕН.')
