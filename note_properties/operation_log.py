"""Журнал массовых операций."""

import csv
import re
from datetime import datetime
from pathlib import Path


LOG_DIRECTORY = Path(__file__).parent / 'logs'

LOG_COLUMNS = (
    'Полный путь',
    'Результат',
)


class OperationLogger:
    """Создаёт и ведёт протокол массовой операции."""

    def __init__(
        self,
        notebook,
        operation_name,
        parameters,
        selected,
    ):
        self.notebook = notebook
        self.operation_name = operation_name
        self.parameters = dict(parameters)
        self.selected = list(selected)

        self.started_at = datetime.now().astimezone()
        self.finished_at = None
        self.file = None
        self.writer = None
        self.path = None
        self.track_removed_tags = (
            operation_name == 'Удалить теги'
        )
        self.removed_tag_counts = {}

    def _safe_filename(self, value):
        """Подготавливает часть имени файла."""

        value = str(value).strip()
        value = re.sub(r'[^\w.-]+', '_', value)
        return value.strip('._') or 'operation'

    def _create_file(self):
        """Создаёт новый файл, не перезаписывая существующий."""

        LOG_DIRECTORY.mkdir(parents=True, exist_ok=True)

        timestamp = self.started_at.strftime('%Y-%m-%d_%H-%M-%S')
        notebook_name = self._safe_filename(self.notebook.name)
        operation_name = self._safe_filename(self.operation_name)

        base_name = (
            f'{timestamp}_{notebook_name}_{operation_name}'
        )

        suffix = 0

        while True:
            extra = f'_{suffix}' if suffix else ''
            path = LOG_DIRECTORY / f'{base_name}{extra}.tsv'

            try:
                self.file = path.open(
                    'x',
                    encoding='utf-8',
                    newline='',
                )
            except FileExistsError:
                suffix += 1
                continue

            self.path = path
            break

        self.writer = csv.writer(
            self.file,
            delimiter='\t',
            lineterminator='\n',
            quoting=csv.QUOTE_MINIMAL,
        )

    def _write_header(self):
        """Записывает общую информацию и заголовки таблицы."""

        self.file.write('ЖУРНАЛ МАССОВОЙ ОПЕРАЦИИ\n')
        self.file.write(f'Операция: {self.operation_name}\n')
        self.file.write(f'Блокнот: {self.notebook.name}\n')
        self.file.write(
            'Начало: '
            f'{self.started_at.strftime("%d.%m.%Y %H:%M:%S")}\n'
        )
        self.file.write(
            f'Выбрано заметок: {len(self.selected)}\n'
        )

        if self.parameters:
            self.file.write('\nПАРАМЕТРЫ\n')

            for name, value in self.parameters.items():
                self.file.write(f'{name}: {value}\n')

        self.file.write('\n')
        self.writer.writerow(LOG_COLUMNS)
        self.file.flush()

    def get_path(self):
        """Возвращает путь к файлу журнала."""

        return self.path

    def _format_changes(self, changes):
        """Преобразует структурированные изменения в текст."""

        if not changes:
            return ''

        parts = []

        if 'added' in changes:
            tags = ', '.join(
                '@' + name for name in changes['added']
            )
            parts.append(f'Добавлены теги {tags}')

        if 'removed' in changes:
            tags = ', '.join(
                '@' + name for name in changes['removed']
            )
            parts.append(f'Удалены теги {tags}')

        if 'replaced' in changes:
            replacements = ', '.join(
                f'@{old} → @{new}'
                for old, new in changes['replaced']
            )
            parts.append(f'Заменены теги: {replacements}')

        return '; '.join(parts)

    def _format_outcome(self, result):
        """Формирует краткий итог для второго столбца журнала."""

        statuses = {
            'CHANGED': 'ОК',
            'UNCHANGED': 'УЖЕ',
            'EXCLUDED': 'ИСКЛЮЧЕНА ПОЛЬЗОВАТЕЛЕМ',
            'NOT_PROCESSED': 'НЕ ОБРАБОТАНА',
        }

        if result.status == 'CHANGED':
            outcome = 'ОК'

            if self.track_removed_tags:
                tags = result.changes.get('tags', {})

                if tags:
                    details = ', '.join(
                        f'@{tag} ({count})'
                        for tag, count in sorted(tags.items())
                    )
                    outcome += f' — Удалены: {details}'

            return outcome

        if result.status in statuses:
            return statuses[result.status]

        if result.status == 'SKIPPED':
            reason = result.reason or 'Причина не указана'
            return f'ПРОПУЩЕНА ({reason})'

        if result.status == 'ERROR':
            error = result.error_type or 'Ошибка'
            message = result.error_message or result.reason
            if message:
                error += f' ({message})'
            return error

        return str(result.status)

    def _write_result_row(self, result):
        """Записывает одну строку результата."""

        self.writer.writerow((
            str(result.record),
            self._format_outcome(result),
        ))
        self.file.flush()

    def write_result(self, result):
        """Записывает результат одной заметки."""

        if (
            self.track_removed_tags
            and result.status == 'CHANGED'
        ):
            tags = result.changes.get('tags', {})

            for tag, count in tags.items():
                self.removed_tag_counts[tag] = (
                    self.removed_tag_counts.get(tag, 0)
                    + count
                )

        self._write_result_row(result)

    def start(self, analyses, excluded):
        """Записывает предварительные результаты перед выполнением."""

        from .operations import (
            ANALYSIS_SKIPPED,
            ANALYSIS_ERROR,
        )

        self._create_file()
        self._write_header()

        excluded = set(excluded)

        for analysis in analyses:
            if analysis.record in excluded:
                result_status = 'EXCLUDED'
                reason = 'Исключена пользователем'
            elif analysis.status == ANALYSIS_SKIPPED:
                result_status = 'SKIPPED'
                reason = analysis.reason
            elif analysis.status == ANALYSIS_ERROR:
                result_status = 'ERROR'
                reason = analysis.reason
            else:
                continue

            result = type('LogResult', (), {
                'record': analysis.record,
                'status': result_status,
                'reason': reason,
                'changes': {},
                'error_type': analysis.error_type,
                'error_message': analysis.error_message,
            })()

            self._write_result_row(result)

        self.file.flush()

    def finish(self, summary, interrupted=False, fatal=False):
        """Записывает итоговую сводку и закрывает журнал."""

        self.finished_at = datetime.now().astimezone()

        duration = self.finished_at - self.started_at
        total_seconds = int(duration.total_seconds())
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)

        if fatal:
            state = 'АВАРИЙНО ЗАВЕРШЕНО'
        elif interrupted:
            state = 'ПРЕРВАНО'
        else:
            state = 'ЗАВЕРШЕНО'

        self.file.write('\nИТОГОВАЯ СВОДКА\n')
        self.file.write(
            'Окончание: '
            f'{self.finished_at.strftime("%d.%m.%Y %H:%M:%S")}\n'
        )
        self.file.write(
            f'Продолжительность: {hours:02}:{minutes:02}:{seconds:02}\n'
        )
        self.file.write(f'Состояние: {state}\n')
        self.file.write(f'Выбрано: {summary.selected}\n')
        self.file.write(f'Изменено: {summary.changed}\n')
        self.file.write(f'Без изменений: {summary.unchanged}\n')
        self.file.write(f'Пропущено: {summary.skipped}\n')
        self.file.write(f'Ошибок: {summary.errors}\n')
        self.file.write(f'Исключено пользователем: {summary.excluded}\n')
        self.file.write(f'Не обработано: {summary.not_processed}\n')

        if self.track_removed_tags:
            unique_tags = len(self.removed_tag_counts)
            total_occurrences = sum(
                self.removed_tag_counts.values()
            )

            self.file.write(
                f'Удалено уникальных тегов: {unique_tags}\n'
            )
            self.file.write(
                f'Удалено вхождений: {total_occurrences}\n'
            )
            self.file.write('\nУДАЛЁННЫЕ ТЕГИ\n')

            for tag, count in sorted(
                self.removed_tag_counts.items()
            ):
                self.file.write(f'@{tag}: {count}\n')

        self.file.flush()
        self.file.close()
        self.file = None
        self.writer = None
