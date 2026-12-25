"""Общие структуры данных для массовых операций."""

from dataclasses import dataclass, field
from datetime import datetime

from gi.repository import GLib

from zim.newfs.base import FileChangedError


# Результаты предварительного анализа.
ANALYSIS_CHANGE = 'CHANGE'
ANALYSIS_UNCHANGED = 'UNCHANGED'
ANALYSIS_SKIPPED = 'SKIPPED'
ANALYSIS_ERROR = 'ERROR'


# Фактические результаты обработки.
RESULT_CHANGED = 'CHANGED'
RESULT_UNCHANGED = 'UNCHANGED'
RESULT_SKIPPED = 'SKIPPED'
RESULT_ERROR = 'ERROR'
RESULT_EXCLUDED = 'EXCLUDED'
RESULT_NOT_PROCESSED = 'NOT_PROCESSED'


@dataclass(frozen=True)
class PageAnalysis:
    """Результат предварительного анализа одной заметки."""

    record: object
    status: str
    reason_code: str | None = None
    reason: str | None = None
    changes: dict = field(default_factory=dict)
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class OperationResult:
    """Фактический результат обработки одной заметки."""

    record: object
    status: str
    reason_code: str | None = None
    reason: str | None = None
    changes: dict = field(default_factory=dict)
    error_type: str | None = None
    error_message: str | None = None


@dataclass
class OperationSummary:
    """Сводные счётчики массовой операции."""

    selected: int = 0
    changed: int = 0
    unchanged: int = 0
    skipped: int = 0
    errors: int = 0
    excluded: int = 0
    not_processed: int = 0

    def validate_balance(self, interrupted=False):
        """Проверяет, учтены ли все первоначально выбранные заметки."""

        accounted = (
            self.changed
            + self.unchanged
            + self.skipped
            + self.errors
            + self.excluded
        )

        if interrupted:
            accounted += self.not_processed

        if accounted != self.selected:
            raise ValueError(
                'Нарушен баланс результатов: '
                f'выбрано {self.selected}, учтено {accounted}'
            )

        return True


@dataclass
class PreviewContext:
    """Состояние предварительного просмотра операции."""

    notebook: object
    records: list
    parameters: dict
    analyses: list = field(default_factory=list)
    excluded: set = field(default_factory=set)
    summary: OperationSummary = field(
        default_factory=OperationSummary
    )


@dataclass
class OperationContext:
    """Состояние фактического выполнения операции."""

    notebook: object
    records: list
    operation: object
    parameters: dict
    current_index: int = 0
    stop_requested: bool = False
    summary: OperationSummary = field(
        default_factory=OperationSummary
    )
    logger: object = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


def analyze_record(notebook, operation, parameters, record):
    """Безопасно анализирует одну заметку для предварительного просмотра."""

    def skipped(reason_code, reason):
        return PageAnalysis(
            record=record,
            status=ANALYSIS_SKIPPED,
            reason_code=reason_code,
            reason=reason,
        )

    def error(reason_code, reason, error_type=None, error_message=None):
        return PageAnalysis(
            record=record,
            status=ANALYSIS_ERROR,
            reason_code=reason_code,
            reason=reason,
            error_type=error_type,
            error_message=error_message,
        )

    try:
        page = notebook.get_page(record)

        # Фиктивные страницы не имеют собственного файла.
        if getattr(record, 'is_link_placeholder', False):
            return skipped(
                'PLACEHOLDER',
                'Фиктивная страница — нет собственного файла',
            )

        source_file = page.source_file

        file_exists = (
            source_file is not None
            and source_file.exists()
        )

        # Контейнер без собственного содержимого.
        if (
            getattr(record, 'haschildren', False)
            and not getattr(record, 'hascontent', False)
            and not file_exists
        ):
            return skipped(
                'CONTAINER',
                'Контейнер без собственного содержимого',
            )

        if page.modified:
            return skipped(
                'PAGE_MODIFIED',
                'Есть несохранённые изменения страницы',
            )

        buffer = page.get_textbuffer()

        if buffer is not None and buffer.get_modified():
            return skipped(
                'BUFFER_MODIFIED',
                'Текстовый буфер содержит несохранённые изменения',
            )

        if page.readonly:
            return skipped(
                'READ_ONLY',
                'Заметка доступна только для чтения',
            )

        if not file_exists:
            return skipped(
                'FILE_MISSING',
                'Файл заметки отсутствует',
            )

        tree = page.get_parsetree()

        if tree is None:
            return error(
                'INVALID_TREE',
                'Не удалось получить дерево заметки',
            )

        analysis = operation.analyze_page(
            page,
            tree,
            parameters,
            record=record,
        )

        if analysis.status not in (
            ANALYSIS_CHANGE,
            ANALYSIS_UNCHANGED,
            ANALYSIS_SKIPPED,
            ANALYSIS_ERROR,
        ):
            return error(
                'INVALID_ANALYSIS_STATUS',
                f'Неизвестный статус анализа: {analysis.status}',
            )

        return analysis

    except Exception as exc:
        return error(
            'PREVIEW_ERROR',
            'Ошибка предварительного анализа',
            type(exc).__name__,
            str(exc),
        )


class OperationRunner:
    """Универсальный исполнитель массовых операций."""

    def __init__(
        self,
        context,
        on_progress=None,
        on_finished=None,
        on_fatal_error=None,
    ):
        self.context = context

        self.on_progress = on_progress
        self.on_finished = on_finished
        self.on_fatal_error = on_fatal_error

        self._source_id = None
        self._running = False
        self._finished = False
        self._fatal = False

    def start(self):
        """Проверяет исходные счётчики и запускает выполнение."""

        if self._running or self._finished:
            raise RuntimeError(
                'Исполнитель уже запущен или завершён'
            )

        summary = self.context.summary

        accounted = (
            summary.changed
            + summary.unchanged
            + summary.skipped
            + summary.errors
            + summary.excluded
            + summary.not_processed
        )

        expected = accounted + len(self.context.records)

        if expected != summary.selected:
            raise ValueError(
                'Нарушен начальный баланс: '
                f'выбрано {summary.selected}, '
                f'учтено {accounted}, '
                f'допущено к обработке {len(self.context.records)}'
            )

        if summary.not_processed:
            raise ValueError(
                'При запуске not_processed должен быть равен нулю'
            )

        self._running = True
        self.context.started_at = datetime.now().astimezone()

        self._schedule_next()

    def _schedule_next(self):
        """Планирует следующий шаг через GTK main loop."""

        self._source_id = GLib.idle_add(self.process_next)

    def request_stop(self):
        """Запрашивает безопасное прерывание."""

        if self._running and not self._finished:
            self.context.stop_requested = True

    def process_next(self):
        """Обрабатывает одну заметку за один вызов main loop."""

        self._source_id = None

        if self._finished:
            return GLib.SOURCE_REMOVE

        if self.context.stop_requested:
            self._mark_remaining()
            if not self._finished:
                self.finish(interrupted=True)
            return GLib.SOURCE_REMOVE

        if self.context.current_index >= len(self.context.records):
            self.finish()
            return GLib.SOURCE_REMOVE

        record = self.context.records[
            self.context.current_index
        ]

        # Обработка одной страницы.
        result = self._process_record(record)

        # Результат уже известен: учитываем его до журналирования.
        try:
            self._update_summary(result)
        except Exception as error:
            self._fatal_error(error)
            return GLib.SOURCE_REMOVE

        self.context.current_index += 1

        # Если журнал не работает, не пытаемся писать в него снова.
        try:
            self.context.logger.write_result(result)
        except Exception as error:
            self._fatal_error(error)
            return GLib.SOURCE_REMOVE

        if self.on_progress:
            try:
                self.on_progress(
                    result,
                    self.context.summary,
                )
            except Exception as error:
                self._fatal_error(error)
                return GLib.SOURCE_REMOVE

        # Следующий шаг будет отдельным вызовом main loop.
        self._schedule_next()

        return GLib.SOURCE_REMOVE

    def _process_record(self, record):
        """Обрабатывает одну страницу, преобразуя её ошибки в ERROR."""

        try:
            return self._process_record_impl(record)

        except Exception as error:
            return OperationResult(
                record=record,
                status=RESULT_ERROR,
                reason_code='PAGE_PROCESSING_ERROR',
                reason='Ошибка при обработке заметки',
                error_type=type(error).__name__,
                error_message=str(error),
            )

    def _process_record_impl(self, record):
        """Проверяет, анализирует и обрабатывает одну заметку."""

        page = self.context.notebook.get_page(record)

        # Фиктивные страницы не имеют собственного файла.
        if getattr(record, 'is_link_placeholder', False):
            return self._skipped(
                record,
                'PLACEHOLDER',
                'Фиктивная страница — нет собственного файла',
            )

        source_file = page.source_file

        file_exists = (
            source_file is not None
            and source_file.exists()
        )

        # Контейнер без собственного содержимого.
        if (
            getattr(record, 'haschildren', False)
            and not getattr(record, 'hascontent', False)
            and not file_exists
        ):
            return self._skipped(
                record,
                'CONTAINER',
                'Контейнер без собственного содержимого',
            )

        if page.modified:
            return self._skipped(
                record,
                'PAGE_MODIFIED',
                'Есть несохранённые изменения страницы',
            )

        buffer = page.get_textbuffer()

        if buffer is not None and buffer.get_modified():
            return self._skipped(
                record,
                'BUFFER_MODIFIED',
                'Текстовый буфер содержит несохранённые изменения',
            )

        if page.readonly:
            return self._skipped(
                record,
                'READ_ONLY',
                'Заметка доступна только для чтения',
            )

        if not file_exists:
            return self._skipped(
                record,
                'FILE_MISSING',
                'Файл заметки отсутствует',
            )

        tree = page.get_parsetree()

        if tree is None:
            return self._error(
                record,
                'INVALID_TREE',
                'Не удалось получить дерево заметки',
            )

        # Повторный анализ актуального состояния заметки.
        analysis = self.context.operation.analyze_page(
            page,
            tree,
            self.context.parameters,
            record=record,
        )

        if analysis.status == ANALYSIS_UNCHANGED:
            return OperationResult(
                record=record,
                status=RESULT_UNCHANGED,
                reason_code=analysis.reason_code,
                reason=analysis.reason,
                changes=analysis.changes,
            )

        if analysis.status == ANALYSIS_SKIPPED:
            return self._skipped(
                record,
                analysis.reason_code,
                analysis.reason,
            )

        if analysis.status == ANALYSIS_ERROR:
            return self._error(
                record,
                analysis.reason_code,
                analysis.reason,
                analysis.error_type,
                analysis.error_message,
            )

        if analysis.status != ANALYSIS_CHANGE:
            raise ValueError(
                f'Неизвестный статус анализа: {analysis.status}'
            )

        # Сохраняем независимую копию исходного дерева
        # для восстановления при неудачной записи.
        original_tree = tree.copy()
        original_tree.meta.update(tree.meta)

        # Подготовка изменённого дерева.
        new_tree = self.context.operation.prepare_page(
            page,
            tree,
            analysis,
        )

        if new_tree is None:
            raise ValueError(
                'Операция вернула пустое дерево заметки'
            )

        # Проверяем файл ещё раз непосредственно перед сохранением.
        if not source_file.exists():
            return self._skipped(
                record,
                'FILE_MISSING',
                'Файл заметки исчез перед сохранением',
            )

        # Устанавливаем новое дерево и сохраняем страницу.
        try:
            page.set_parsetree(new_tree)
            self.context.notebook.store_page(page)

        except FileChangedError:
            # Восстанавливаем исходное состояние страницы.
            page.set_parsetree(original_tree)

            if buffer is not None:
                buffer.set_modified(False)

            page.set_modified(False)

            return self._skipped(
                record,
                'FILE_CHANGED',
                'Файл изменён извне',
            )

        except Exception:
            # При любой другой ошибке записи также
            # восстанавливаем исходное состояние.
            page.set_parsetree(original_tree)

            if buffer is not None:
                buffer.set_modified(False)

            page.set_modified(False)

            raise

        return OperationResult(
            record=record,
            status=RESULT_CHANGED,
            changes=analysis.changes,
        )

    def _skipped(self, record, reason_code, reason):
        return OperationResult(
            record=record,
            status=RESULT_SKIPPED,
            reason_code=reason_code,
            reason=reason,
        )

    def _error(
        self,
        record,
        reason_code,
        reason,
        error_type=None,
        error_message=None,
    ):
        return OperationResult(
            record=record,
            status=RESULT_ERROR,
            reason_code=reason_code,
            reason=reason,
            error_type=error_type,
            error_message=error_message,
        )

    def _update_summary(self, result):
        summary = self.context.summary

        if result.status == RESULT_CHANGED:
            summary.changed += 1

        elif result.status == RESULT_UNCHANGED:
            summary.unchanged += 1

        elif result.status == RESULT_SKIPPED:
            summary.skipped += 1

        elif result.status == RESULT_ERROR:
            summary.errors += 1

        else:
            raise ValueError(
                f'Неожиданный результат: {result.status}'
            )

    def _mark_remaining(self):
        """Учитывает все оставшиеся заметки при прерывании."""

        records = self.context.records[
            self.context.current_index:
        ]

        # Сначала учитываем все заметки.
        # Если журнал откажет, счётчики останутся достоверными.
        self.context.summary.not_processed += len(records)

        self.context.current_index = len(
            self.context.records
        )

        # Затем записываем результаты в журнал.
        for record in records:
            result = OperationResult(
                record=record,
                status=RESULT_NOT_PROCESSED,
                reason_code='INTERRUPTED',
                reason='Не обработана из-за прерывания',
            )

            try:
                self.context.logger.write_result(result)
            except Exception as error:
                self._fatal_error(error)
                return

    def finish(self, interrupted=False):
        """Завершает операцию и закрывает журнал."""

        if self._finished:
            return

        self.context.finished_at = datetime.now().astimezone()

        try:
            self.context.summary.validate_balance(
                interrupted=interrupted
            )

            self.context.logger.finish(
                self.context.summary,
                interrupted=interrupted,
            )

        except Exception as error:
            self._fatal_error(error)
            return

        self._finished = True
        self._running = False

        if self.on_finished:
            self.on_finished(
                self.context.summary,
                interrupted,
            )

    def _fatal_error(self, error):
        """Аварийно останавливает исполнение."""

        if self._finished:
            return

        self._fatal = True

        # Текущий индекс уже указывает на первую
        # страницу, результат которой ещё неизвестен.
        remaining = self.context.records[
            self.context.current_index:
        ]

        self.context.summary.not_processed += len(remaining)

        self.context.current_index = len(
            self.context.records
        )

        self.context.finished_at = datetime.now().astimezone()

        self._finished = True
        self._running = False

        # Журнал здесь намеренно не вызывается:
        # причиной аварии могла быть его неисправность.
        if self.on_fatal_error:
            self.on_fatal_error(error)
