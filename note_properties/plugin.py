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
    ConfirmationDialog,
    ProgressWindow,
)
from .add_tags import AddTagsOperation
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
            )

            self.results_window.set_transient_for(
                self.window
            )

        self.results_window.set_results(results)
        self.results_window.present()

    # def diagnose_journal(self):

        # lines = [
            # 'Диагностика плагина «Поиск по свойствам заметок»',
            # '',
        # ]

        # notebook = self.window.notebook

        # lines.append('Текущий блокнот:')
        # lines.append(str(notebook))
        # lines.append('')

        # journal = PluginManager.get('journal')

        # if journal is None:
            # lines.extend([
                # 'Journal:',
                # 'НЕ ЗАГРУЖЕН',
                # '',
                # 'Плагин не загружался автоматически.',
                # 'Для продолжения включи Journal в настройках Zim.',
            # ])
        # else:
            # lines.extend([
                # 'Journal:',
                # 'ЗАГРУЖЕН',
                # '',
            # ])

            # try:
                # settings = journal.notebook_properties(notebook)

                # namespace = settings['namespace']
                # granularity = settings['granularity']

                # lines.extend([
                    # 'Настройки текущего блокнота:',
                    # f'namespace = {namespace}',
                    # f'granularity = {granularity}',
                    # '',
                    # 'Получение настроек прошло успешно.',
                # ])

                # lines.extend([
                    # 'Проверка даты журнала:',
                    # '',
                # ])

                # test_paths = (
                    # '0 Дела',
                    # '0 Дела:2026:12:21',
                    # '0 Дела:2026:12:21:Проверка',
                # )

                # for name in test_paths:
                    # try:
                        # record = notebook.pages.lookup_by_pagename(
                            # Path(name)
                        # )
                        # result = collect_journal_date(record, notebook)

                        # lines.append(f'{name}:')

                        # if result.has_value:
                            # lines.append(
                                # f'  VALUE: {result.value}'
                            # )
                        # else:
                            # lines.append(
                                # f'  {result.state.value}: {result.error or ""}'
                            # )

                    # except Exception as error:
                        # lines.append(f'{name}: EXCEPTION: {error!r}')

                    # lines.append('')

            # except Exception as error:
                # lines.extend([
                    # 'ОШИБКА получения настроек Journal:',
                    # repr(error),
                # ])

        # dialog = Gtk.Dialog(
            # title='Диагностика свойств журнала',
            # transient_for=self.window,
            # flags=Gtk.DialogFlags.MODAL,
        # )

        # dialog.set_default_size(650, 500)

        # dialog.add_button('Закрыть', Gtk.ResponseType.CLOSE)

        # copy_button = dialog.add_button(
            # 'Копировать',
            # Gtk.ResponseType.APPLY,
        # )

        # textview = Gtk.TextView()
        # textview.set_editable(False)
        # textview.set_cursor_visible(True)
        # textview.set_wrap_mode(Gtk.WrapMode.NONE)
        # textview.set_monospace(True)

        # buffer = textview.get_buffer()
        # buffer.set_text('\n'.join(lines))

        # scrolled = Gtk.ScrolledWindow()
        # scrolled.set_policy(
            # Gtk.PolicyType.AUTOMATIC,
            # Gtk.PolicyType.AUTOMATIC,
        # )
        # scrolled.set_min_content_width(600)
        # scrolled.set_min_content_height(400)
        # scrolled.add(textview)

        # dialog.get_content_area().pack_start(
            # scrolled,
            # True,
            # True,
            # 6,
        # )

        # dialog.show_all()

        # while True:
            # response = dialog.run()

            # if response == Gtk.ResponseType.APPLY:
                # start, end = buffer.get_bounds()
                # text = buffer.get_text(start, end, True)

                # clipboard = Gtk.Clipboard.get(
                    # Gdk.SELECTION_CLIPBOARD
                # )
                # clipboard.set_text(text, -1)
                # clipboard.store()

            # else:
                # break

        # dialog.destroy()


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
