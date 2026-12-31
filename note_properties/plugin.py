from gi.repository import Gtk, Gdk

from zim.actions import action

#from zim.plugins import PluginClass, PluginManager
#from zim.gui.mainwindow import MainWindowExtension
#from zim.notebook import Path

#from .properties import collect_journal_date

from zim.plugins import PluginClass
from zim.gui.mainwindow import MainWindowExtension

from .search import SearchState
from .gui import (
    SearchWindow,
    ResultsWindow,
    AddTagsDialog,
    PreviewWindow,
    BrokenLinksPreviewWindow,
    RemoveTagsPreviewWindow,
    ConfirmationDialog,
    BrokenLinksConfirmationDialog,
    RemoveTagsConfirmationDialog,
    ProgressWindow,
)
from .add_tags import AddTagsOperation
from .broken_links_operation import BrokenLinksOperation
from .remove_tags_operation import RemoveTagsOperation
from .broken_links import find_link_sources
from .operations import (
    PreviewContext,
    OperationContext,
    OperationSummary,
    OperationRunner,
    analyze_record,
    ANALYSIS_CHANGE,
    ANALYSIS_UNCHANGED,
    ANALYSIS_SKIPPED,
    ANALYSIS_ERROR,
)
from .operation_log import OperationLogger

class NotePropertiesPlugin(PluginClass):

    plugin_info = {
        'name': 'Поиск по свойствам заметок',
        'description': 'Поиск заметок по их свойствам.',
        'author': 'Nick',
    }

    plugin_preferences = ()


class NotePropertiesMainWindowExtension(MainWindowExtension):

    def __init__(self, plugin, window):

        super().__init__(plugin, window)

        self.search_state = SearchState()
        self.search_window = None
        self.results_window = None

    @action(
        'Поиск по свойствам заметок',
        menuhints='tools',
        tooltip='Открыть редактор условий поиска',
    )
    def open_search_window(self):

        if self.search_window is None:
            self.search_window = SearchWindow(
                self.window.notebook,
                self.uistate,
                self.search_state,
                self.on_find,
            )

            self.search_window.set_transient_for(self.window)

        self.search_window.present()

#    @action(
#        'Проверить свойства журнала',
#        menuhints='tools',
#        tooltip='Проверить загрузку Journal и настройки текущего блокнота',
#    )

    def on_find(self, button=None):

        try:
            results = self.search_state.run(
                self.window.notebook
            )

        except Exception as error:

            dialog = Gtk.MessageDialog(
                transient_for=self.window,
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text='Ошибка поиска',
            )

            dialog.format_secondary_text(str(error))
            dialog.run()
            dialog.destroy()

            return

        if self.results_window is None:

            self.results_window = ResultsWindow(
                self.window.notebook,
                self.uistate,
                self.search_state,
                self.window,
                self.on_add_tags,
                self.on_remove_broken_links,
                self.on_remove_tags,
            )

            self.results_window.set_transient_for(
                self.window
            )

        self.results_window.set_results(results)
        self.results_window.present()

    def on_add_tags(self, records):
        """Начинает операцию массового добавления тегов."""

        dialog = AddTagsDialog(
            self.results_window,
            len(records),
        )

        operation = AddTagsOperation()
        notebook = self.window.notebook

        while True:
            response = dialog.run()

            if response != Gtk.ResponseType.OK:
                break

            tags, errors = operation.parse_input(
                dialog.get_input_text()
            )

            if errors:
                message = Gtk.MessageDialog(
                    transient_for=dialog,
                    modal=True,
                    message_type=Gtk.MessageType.WARNING,
                    buttons=Gtk.ButtonsType.CLOSE,
                    text='Некорректный ввод тегов',
                )
                message.format_secondary_text(
                    'Проверьте элементы: ' + ', '.join(errors)
                )
                message.run()
                message.destroy()
                continue

            parameters = {'tags': tags}

            context = PreviewContext(
                notebook=notebook,
                records=records,
                parameters=parameters,
            )

            for record in records:
                analysis = analyze_record(
                    notebook,
                    operation,
                    parameters,
                    record,
                )
                context.analyses.append(analysis)

            preview = PreviewWindow(
                self.results_window,
                records,
                tags,
                context.analyses,
            )

            preview.populate()

            while True:
                preview_response = preview.run()

                if preview_response == Gtk.ResponseType.REJECT:
                    # Возврат к вводу тегов.
                    break

                if preview_response != Gtk.ResponseType.OK:
                    # Отмена операции.
                    break

                excluded = preview.get_excluded_records()
                excluded_paths = {
                    str(record) for record in excluded
                }

                # Сводка предварительного просмотра.
                preview_summary = OperationSummary(
                    selected=len(records),
                    excluded=len(excluded),
                )

                for record, analysis in zip(
                    records,
                    context.analyses,
                ):
                    if str(record) in excluded_paths:
                        continue

                    if analysis.status == ANALYSIS_CHANGE:
                        preview_summary.changed += 1

                    elif analysis.status == ANALYSIS_UNCHANGED:
                        preview_summary.unchanged += 1

                    elif analysis.status == ANALYSIS_SKIPPED:
                        preview_summary.skipped += 1

                    elif analysis.status == ANALYSIS_ERROR:
                        preview_summary.errors += 1

                    else:
                        preview_summary.errors += 1

                preview_summary.validate_balance()

                confirmation = ConfirmationDialog(
                    preview,
                    tags,
                    preview_summary,
                )

                confirmation_response = confirmation.run()
                confirmation.destroy()

                if confirmation_response == Gtk.ResponseType.REJECT:
                    # Возвращаемся к тому же preview.
                    continue

                if confirmation_response != Gtk.ResponseType.OK:
                    # Отмена операции.
                    break

                # К выполнению допускаются только CHANGE
                # и UNCHANGED. SKIPPED и ERROR уже учтены.
                processable_records = [
                    record
                    for record, analysis in zip(
                        records,
                        context.analyses,
                    )
                    if (
                        str(record) not in excluded_paths
                        and analysis.status in (
                            ANALYSIS_CHANGE,
                            ANALYSIS_UNCHANGED,
                        )
                    )
                ]

                execution_summary = OperationSummary(
                    selected=len(records),
                    skipped=preview_summary.skipped,
                    errors=preview_summary.errors,
                    excluded=len(excluded),
                )

                logger = OperationLogger(
                    notebook,
                    'Добавить теги',
                    {
                        'Теги': ', '.join(
                            '@' + tag for tag in tags
                        )
                    },
                    records,
                )

                execution_context = OperationContext(
                    notebook=notebook,
                    records=processable_records,
                    operation=operation,
                    parameters=parameters,
                    summary=execution_summary,
                    logger=logger,
                )

                # Создаём журнал и записываем результаты
                # предварительного анализа до начала обработки.
                try:
                    logger.start(
                        context.analyses,
                        excluded,
                    )

                except Exception as error:
                    # Если журнал успел открыться, закрываем его.
                    try:
                        if logger.file is not None:
                            logger.file.close()
                    except Exception:
                        pass

                    logger.file = None
                    logger.writer = None

                    message = Gtk.MessageDialog(
                        transient_for=preview,
                        modal=True,
                        message_type=Gtk.MessageType.ERROR,
                        buttons=Gtk.ButtonsType.CLOSE,
                        text='Не удалось создать журнал операции',
                    )
                    message.format_secondary_text(str(error))
                    message.run()
                    message.destroy()

                    # Остаёмся в preview.
                    continue

                progress = ProgressWindow(
                    self.results_window,
                    execution_summary,
                )

                runner = OperationRunner(
                    execution_context,
                    on_progress=progress.update_progress,
                    on_finished=progress.finish,
                    on_fatal_error=lambda error: self._on_operation_fatal(
                        progress,
                        logger,
                        execution_summary,
                        error,
                    ),
                )

                # Кнопка ProgressWindow сначала обновляет своё
                # состояние, затем передаёт запрос исполнителю.
                progress.stop_button.connect(
                    'clicked',
                    lambda button: (
                        runner.request_stop()
                        if not progress.finished
                        else None
                    ),
                )

                try:
                    runner.start()
                    progress.run()

                except Exception as error:
                    message = Gtk.MessageDialog(
                        transient_for=progress,
                        modal=True,
                        message_type=Gtk.MessageType.ERROR,
                        buttons=Gtk.ButtonsType.CLOSE,
                        text='Не удалось запустить операцию',
                    )
                    message.format_secondary_text(str(error))
                    message.run()
                    message.destroy()

                progress.destroy()

                # Операция завершена или прервана.
                break

            preview.destroy()

            if preview_response == Gtk.ResponseType.REJECT:
                # Повторный ввод тегов и новый анализ.
                continue

            break

        dialog.destroy()

    def _collect_remove_tags_index(
        self,
        records,
        notebook,
        operation,
    ):
        """Проверяет выбранные заметки и собирает индекс тегов."""

        parameters = {'selected': {}}
        tag_index = {}

        errors = []

        for record in records:
            analysis = analyze_record(
                notebook,
                operation,
                parameters,
                record,
            )

            if analysis.status in (
                ANALYSIS_SKIPPED,
                ANALYSIS_ERROR,
            ):
                reason = (
                    analysis.reason
                    or analysis.error_message
                    or 'Неизвестная ошибка'
                )
                errors.append(f'{record}: {reason}')
                continue

            try:
                page = notebook.get_page(record)
                tag_counts = operation.collect_tags(page)

            except Exception as error:
                errors.append(
                    f'{record}: {type(error).__name__}: {error}'
                )
                continue

            for tag, count in tag_counts.items():
                tag_index.setdefault(tag, {})[
                    str(record)
                ] = count

        if errors:
            message = Gtk.MessageDialog(
                transient_for=self.results_window,
                modal=True,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text='Не удалось проверить некоторые заметки',
            )
            message.format_secondary_text(
                'Операция отменена. Ошибки проверки:\n\n'
                + '\n'.join(errors)
            )
            message.run()
            message.destroy()
            return None

        return tag_index

    def on_remove_tags(self, records):
        """Начинает операцию удаления выбранных тегов."""

        notebook = self.window.notebook
        operation = RemoveTagsOperation(notebook)

        tag_index = self._collect_remove_tags_index(
            records,
            notebook,
            operation,
        )

        if tag_index is None:
            return

        if not tag_index:
            message = Gtk.MessageDialog(
                transient_for=self.results_window,
                modal=True,
                message_type=Gtk.MessageType.INFO,
                buttons=Gtk.ButtonsType.CLOSE,
                text='Теги не найдены',
            )
            message.format_secondary_text(
                'На выбранных заметках нет тегов, '
                'которые можно удалить.'
            )
            message.run()
            message.destroy()
            return

        preview = RemoveTagsPreviewWindow(
            self.results_window,
            records,
            tag_index,
            self.window,
        )

        while True:
            response = preview.run()

            if response != Gtk.ResponseType.OK:
                break

            selected = preview.get_selected_tags()

            operation_records = [
                record
                for record in records
                if str(record) in selected
                and selected[str(record)]
            ]

            parameters = {
                'selected': selected,
            }

            analyses = []

            for record in operation_records:
                analysis = analyze_record(
                    notebook,
                    operation,
                    parameters,
                    record,
                )
                analyses.append(analysis)

            errors = [
                analysis
                for analysis in analyses
                if analysis.status == ANALYSIS_ERROR
            ]

            if errors:
                details = '\n'.join(
                    f'{analysis.record}: '
                    f'{analysis.reason or analysis.error_message or "Неизвестная ошибка"}'
                    for analysis in errors
                )

                message = Gtk.MessageDialog(
                    transient_for=preview,
                    modal=True,
                    message_type=Gtk.MessageType.ERROR,
                    buttons=Gtk.ButtonsType.CLOSE,
                    text='Не удалось проверить некоторые заметки',
                )
                message.format_secondary_text(
                    'Операция отменена. Ошибки анализа:\n\n'
                    + details
                )
                message.run()
                message.destroy()
                continue

            preview_summary = OperationSummary(
                selected=len(operation_records),
            )

            tag_counts = {}
            has_repeated_occurrences = False

            for analysis in analyses:
                if analysis.status == ANALYSIS_CHANGE:
                    preview_summary.changed += 1

                    page_tags = analysis.changes.get(
                        'tags',
                        {},
                    )

                    for tag, count in page_tags.items():
                        tag_counts[tag] = (
                            tag_counts.get(tag, 0) + count
                        )

                        if count > 1:
                            has_repeated_occurrences = True

                elif analysis.status == ANALYSIS_UNCHANGED:
                    preview_summary.unchanged += 1

                elif analysis.status == ANALYSIS_SKIPPED:
                    preview_summary.skipped += 1

                else:
                    preview_summary.errors += 1

            preview_summary.validate_balance()

            occurrences_to_remove = sum(
                tag_counts.values()
            )

            confirmation = RemoveTagsConfirmationDialog(
                preview,
                preview_summary,
                len(tag_counts),
                occurrences_to_remove,
                tag_counts,
                has_repeated_occurrences,
            )

            confirmation_response = confirmation.run()
            confirmation.destroy()

            if confirmation_response == Gtk.ResponseType.REJECT:
                continue

            if confirmation_response != Gtk.ResponseType.OK:
                break

            # Передаём исполнителю заметки, которые можно обработать.
            processable_records = [
                record
                for record, analysis in zip(
                    operation_records,
                    analyses,
                )
                if analysis.status in (
                    ANALYSIS_CHANGE,
                    ANALYSIS_UNCHANGED,
                )
            ]

            execution_summary = OperationSummary(
                selected=len(operation_records),
                skipped=preview_summary.skipped,
                errors=preview_summary.errors,
            )

            logger = OperationLogger(
                notebook,
                'Удалить теги',
                parameters,
                operation_records,
            )

            # Записываем предварительные результаты в журнал.
            try:
                logger.start(
                    analyses,
                    set(),
                )

            except Exception as error:
                try:
                    if logger.file is not None:
                        logger.file.close()
                except Exception:
                    pass

                logger.file = None
                logger.writer = None

                message = Gtk.MessageDialog(
                    transient_for=preview,
                    modal=True,
                    message_type=Gtk.MessageType.ERROR,
                    buttons=Gtk.ButtonsType.CLOSE,
                    text='Не удалось создать журнал операции',
                )
                message.format_secondary_text(str(error))
                message.run()
                message.destroy()

                continue

            execution_context = OperationContext(
                notebook=notebook,
                records=processable_records,
                operation=operation,
                parameters=parameters,
                summary=execution_summary,
                logger=logger,
            )

            progress = ProgressWindow(
                self.results_window,
                execution_summary,
            )

            runner = OperationRunner(
                execution_context,
                on_progress=progress.update_progress,
                on_finished=progress.finish,
                on_fatal_error=lambda error: self._on_operation_fatal(
                    progress,
                    logger,
                    execution_summary,
                    error,
                ),
            )

            progress.stop_button.connect(
                'clicked',
                lambda button: (
                    runner.request_stop()
                    if not progress.finished
                    else None
                ),
            )

            try:
                runner.start()
                progress.run()

            except Exception as error:
                message = Gtk.MessageDialog(
                    transient_for=progress,
                    modal=True,
                    message_type=Gtk.MessageType.ERROR,
                    buttons=Gtk.ButtonsType.CLOSE,
                    text='Не удалось запустить операцию',
                )
                message.format_secondary_text(str(error))
                message.run()
                message.destroy()

            progress.destroy()
            break

        preview.destroy()

    def on_remove_broken_links(self, records):
        """Начинает операцию удаления висячих ссылок."""

        notebook = self.window.notebook
        operation = BrokenLinksOperation(notebook)

        # Выбранные пользователем квази-заметки — цели ссылок.
        targets = [
            record
            for record in records
            if not record.exists()
        ]

        if not targets:
            message = Gtk.MessageDialog(
                transient_for=self.results_window,
                modal=True,
                message_type=Gtk.MessageType.INFO,
                buttons=Gtk.ButtonsType.CLOSE,
                text='Не выбраны квази-заметки',
            )
            message.format_secondary_text(
                'Выбери в результатах поиска отсутствующие страницы, '
                'на которые ведут висячие ссылки.'
            )
            message.run()
            message.destroy()
            return

        target_names = {
            str(target)
            for target in targets
        }

        parameters = {
            'targets': target_names,
        }

        # Находим заметки-источники по обратным ссылкам.
        sources = find_link_sources(
            notebook,
            targets,
        )

        source_records = [
            item['record']
            for item in sources.values()
        ]

        if not source_records:
            message = Gtk.MessageDialog(
                transient_for=self.results_window,
                modal=True,
                message_type=Gtk.MessageType.INFO,
                buttons=Gtk.ButtonsType.CLOSE,
                text='Висячие ссылки не найдены',
            )
            message.format_secondary_text(
                'На выбранные квази-заметки нет ссылок из заметок блокнота.'
            )
            message.run()
            message.destroy()
            return

        context = PreviewContext(
            notebook=notebook,
            records=source_records,
            parameters=parameters,
        )

        # Предварительный анализ найденных заметок-источников.
        for record in source_records:
            analysis = analyze_record(
                notebook,
                operation,
                parameters,
                record,
            )
            context.analyses.append(analysis)

        # Ошибки анализа не позволяют безопасно продолжить операцию.
        errors = [
            analysis
            for analysis in context.analyses
            if analysis.status == ANALYSIS_ERROR
        ]

        if errors:
            details = '\n'.join(
                f'{analysis.record}: '
                f'{analysis.reason or analysis.error_message or "Неизвестная ошибка"}'
                for analysis in errors
            )

            message = Gtk.MessageDialog(
                transient_for=self.results_window,
                modal=True,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text='Не удалось проверить некоторые заметки',
            )
            message.format_secondary_text(
                'Операция отменена. Ошибки анализа:\n\n'
                + details
            )
            message.run()
            message.destroy()
            return

        # Оставляем только заметки с подходящими ссылками.
        filtered = [
            (record, analysis)
            for record, analysis in zip(
                source_records,
                context.analyses,
            )
            if analysis.status == ANALYSIS_CHANGE
        ]

        if not filtered:
            message = Gtk.MessageDialog(
                transient_for=self.results_window,
                modal=True,
                message_type=Gtk.MessageType.INFO,
                buttons=Gtk.ButtonsType.CLOSE,
                text='Подходящие висячие ссылки не найдены',
            )
            message.format_secondary_text(
                'На выбранные квази-заметки нет обычных ссылок, '
                'которые можно удалить.'
            )
            message.run()
            message.destroy()
            return

        source_records = [
            record
            for record, analysis in filtered
        ]
        context.records = source_records
        context.analyses = [
            analysis
            for record, analysis in filtered
        ]

        preview = BrokenLinksPreviewWindow(
            self.results_window,
            source_records,
            context.analyses,
            self.window,
        )

        while True:
            preview_response = preview.run()

            if preview_response != Gtk.ResponseType.OK:
                break

            excluded = preview.get_excluded_records()
            excluded_paths = {
                str(record) for record in excluded
            }

            # Сводка предварительного просмотра.
            preview_summary = OperationSummary(
                selected=len(source_records),
                excluded=len(excluded),
            )

            links_to_remove = 0

            for record, analysis in zip(
                source_records,
                context.analyses,
            ):
                if str(record) in excluded_paths:
                    continue

                if analysis.status == ANALYSIS_CHANGE:
                    preview_summary.changed += 1
                    links_to_remove += analysis.changes.get(
                        'removed',
                        0,
                    )

                elif analysis.status == ANALYSIS_UNCHANGED:
                    preview_summary.unchanged += 1

                elif analysis.status == ANALYSIS_SKIPPED:
                    preview_summary.skipped += 1

                elif analysis.status == ANALYSIS_ERROR:
                    preview_summary.errors += 1

                else:
                    preview_summary.errors += 1

            preview_summary.validate_balance()

            confirmation = BrokenLinksConfirmationDialog(
                preview,
                preview_summary,
                links_to_remove,
            )

            confirmation_response = confirmation.run()
            confirmation.destroy()

            if confirmation_response == Gtk.ResponseType.REJECT:
                # Возвращаемся к предварительному просмотру.
                continue

            if confirmation_response != Gtk.ResponseType.OK:
                # Отмена операции.
                break

            # Передаём исполнителю все не исключённые
            # заметки со статусами CHANGE и UNCHANGED.
            processable_records = [
                record
                for record, analysis in zip(
                    source_records,
                    context.analyses,
                )
                if (
                    str(record) not in excluded_paths
                    and analysis.status in (
                        ANALYSIS_CHANGE,
                        ANALYSIS_UNCHANGED,
                    )
                )
            ]

            execution_summary = OperationSummary(
                selected=len(source_records),
                skipped=preview_summary.skipped,
                errors=preview_summary.errors,
                excluded=len(excluded),
            )

            logger = OperationLogger(
                notebook,
                'Удалить висячие ссылки',
                parameters,
                source_records,
            )

            execution_context = OperationContext(
                notebook=notebook,
                records=processable_records,
                operation=operation,
                parameters=parameters,
                summary=execution_summary,
                logger=logger,
            )

            # Записываем предварительные результаты в журнал.
            try:
                logger.start(
                    context.analyses,
                    excluded,
                )

            except Exception as error:
                try:
                    if logger.file is not None:
                        logger.file.close()
                except Exception:
                    pass

                logger.file = None
                logger.writer = None

                message = Gtk.MessageDialog(
                    transient_for=preview,
                    modal=True,
                    message_type=Gtk.MessageType.ERROR,
                    buttons=Gtk.ButtonsType.CLOSE,
                    text='Не удалось создать журнал операции',
                )
                message.format_secondary_text(str(error))
                message.run()
                message.destroy()

                # Остаёмся в предварительном просмотре.
                continue

            progress = ProgressWindow(
                self.results_window,
                execution_summary,
            )

            runner = OperationRunner(
                execution_context,
                on_progress=progress.update_progress,
                on_finished=progress.finish,
                on_fatal_error=lambda error: self._on_operation_fatal(
                    progress,
                    logger,
                    execution_summary,
                    error,
                ),
            )

            progress.stop_button.connect(
                'clicked',
                lambda button: (
                    runner.request_stop()
                    if not progress.finished
                    else None
                ),
            )

            try:
                runner.start()
                progress.run()

            except Exception as error:
                message = Gtk.MessageDialog(
                    transient_for=progress,
                    modal=True,
                    message_type=Gtk.MessageType.ERROR,
                    buttons=Gtk.ButtonsType.CLOSE,
                    text='Не удалось запустить операцию',
                )
                message.format_secondary_text(str(error))
                message.run()
                message.destroy()

            progress.destroy()
            break

        preview.destroy()

    def _on_operation_fatal(
        self,
        progress,
        logger,
        summary,
        error,
    ):
        """Отображает аварийное завершение операции."""

        # Runner намеренно не закрывает журнал при аварии.
        # Пытаемся закрыть его, сохранив уже записанные строки.
        try:
            if logger.file is not None:
                logger.file.close()
        except Exception:
            pass

        logger.file = None
        logger.writer = None

        progress.finished = True
        progress.update_summary(summary)

        progress.status_label.set_text(
            'Аварийное завершение операции.'
        )

        progress.current_label.set_text(
            'Остальные заметки не обработаны.\n'
            + str(error)
        )

        progress.stop_button.set_label('Закрыть')
        progress.stop_button.set_sensitive(True)
