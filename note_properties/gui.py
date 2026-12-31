from gi.repository import Gtk, Gdk, GObject

from datetime import datetime

from .properties import PropertyState

from .search import (
    Condition,
    ConditionGroup,
    PROPERTY_DEFINITIONS,
    get_operators,
    OPERATORS,
    properties_are_compatible,
)

from .operations import (
    ANALYSIS_CHANGE,
    ANALYSIS_UNCHANGED,
    ANALYSIS_SKIPPED,
    ANALYSIS_ERROR,
)

from zim.plugins import PluginManager
from zim.notebook.index import IndexNotFoundError

def parse_date_input(text):
    """Преобразует ДД.ММ.ГГГГ в локальный timezone-aware datetime."""
    try:
        value = datetime.strptime(text, '%d.%m.%Y')
        return value.astimezone().replace(microsecond=0)
    except ValueError:
        return None

def parse_datetime_input(date_text, time_text):
    """Преобразует дату и время в локальный timezone-aware datetime."""
    try:
        value = datetime.strptime(
            f'{date_text} {time_text}',
            '%d.%m.%Y %H:%M:%S',
        )
        return value.astimezone().replace(microsecond=0)
    except ValueError:
        return None

# Свойства, доступные в редакторе условий.
EDITABLE_PROPERTIES = {
    key: definition
    for key, definition in PROPERTY_DEFINITIONS.items()
    if key not in ('btime', 'ctime')
}

def is_journal_date_available(notebook):
    """Проверяет доступность свойства даты по Журналу."""

    journal = PluginManager.get('journal')

    if journal is None:
        return False

    try:
        settings = journal.notebook_properties(notebook)
        namespace = settings['namespace']

        if not namespace:
            return False

        notebook.pages.lookup_by_pagename(namespace)

    except (KeyError, IndexNotFoundError):
        return False

    return True

# Относительные периоды для календарных дат.
CALENDAR_RELATIVE_PERIODS = (
    ('today', 'Сегодня'),
    ('yesterday', 'Вчера'),
    ('this_week', 'На этой неделе'),
    ('last_week', 'На прошлой неделе'),
    ('this_month', 'В этом месяце'),
    ('last_month', 'В прошлом месяце'),
)

# Относительные периоды для дат и времени.
TIMESTAMP_RELATIVE_PERIODS = (
    ('last_1_hour', 'Последний час'),
    ('last_3_hours', 'Последние 3 часа'),
    ('last_6_hours', 'Последние 6 часов'),
    ('last_12_hours', 'Последние 12 часов'),
    ('last_24_hours', 'Последние 24 часа'),
    ('last_2_days', 'Последние 2 дня'),
    ('last_7_days', 'Последние 7 дней'),
    ('last_30_days', 'Последние 30 дней'),
    ('last_90_days', 'Последние 90 дней'),
)

class TagSelectionDialog(Gtk.Dialog):
    """Диалог выбора одного или нескольких тегов."""

    def __init__(self, parent, notebook, selected_tags):

        Gtk.Dialog.__init__(
            self,
            title='Выбор тегов',
            transient_for=parent,
            modal=True,
        )

        self.add_button(
            'Отмена',
            Gtk.ResponseType.CANCEL,
        )

        self.add_button(
            'ОК',
            Gtk.ResponseType.OK,
        )

        self.set_default_size(350, 450)

        selected = set(selected_tags)

        self.checkbuttons = {}

        content = self.get_content_area()

        search_entry = Gtk.Entry()
        search_entry.set_placeholder_text('Поиск тегов…')

        content.pack_start(
            search_entry,
            False,
            False,
            6,
        )

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC,
            Gtk.PolicyType.AUTOMATIC,
        )

        content.pack_start(
            scrolled,
            True,
            True,
            6,
        )

        listbox = Gtk.ListBox()
        listbox.set_selection_mode(
            Gtk.SelectionMode.NONE
        )

        scrolled.add(listbox)

        tags = sorted(
            tag.name
            for tag in notebook.tags.list_all_tags()
        )

        for tag_name in tags:

            checkbox = Gtk.CheckButton(
                label='@' + tag_name
            )

            checkbox.set_active(
                tag_name in selected
            )

            self.checkbuttons[tag_name] = checkbox

            listbox.add(checkbox)

        def filter_tags(entry):

            query = entry.get_text().casefold()

            for tag_name, checkbox in self.checkbuttons.items():

                checkbox.set_visible(
                    query in tag_name.casefold()
                )

        search_entry.connect(
            'changed',
            filter_tags,
        )

        self.show_all()

    def get_selected_tags(self):

        return [
            tag_name
            for tag_name, checkbox in self.checkbuttons.items()
            if checkbox.get_active()
        ]

class ConditionRow(Gtk.Box):
    """Одна строка редактора условий."""

    def __init__(self, group, on_remove, on_changed, notebook):

        Gtk.Box.__init__(
            self,
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=6,
        )

        self.group = group
        self.notebook = notebook
        self.on_remove_callback = on_remove
        self.on_changed_callback = on_changed
        self._updating_date_mode = False
        self.selected_tags = []

        first_key = next(iter(EDITABLE_PROPERTIES))

        self.condition = Condition(
            property_key=first_key,
            operator=None,
        )

        # Свойство
        self.journal_date_available = is_journal_date_available(
            notebook,
        )

        model = Gtk.ListStore(str, str, bool)

        for key, definition in EDITABLE_PROPERTIES.items():

            available = (
                key != 'journal_date'
                or self.journal_date_available
            )

            model.append((
                key,
                definition['label'],
                available,
            ))

        self.property_combo = Gtk.ComboBox.new_with_model(model)
        self.property_combo.set_id_column(0)

        renderer = Gtk.CellRendererText()

        self.property_combo.pack_start(
            renderer,
            True,
        )

        self.property_combo.add_attribute(
            renderer,
            'text',
            1,
        )

        self.property_combo.add_attribute(
            renderer,
            'sensitive',
            2,
        )

        self.property_combo.set_active_id(first_key)

        self.pack_start(
            self.property_combo,
            False,
            False,
            0,
        )

        # Оператор
        self.operator_combo = Gtk.ComboBoxText()

        self.pack_start(
            self.operator_combo,
            False,
            False,
            0,
        )

        # Поля значений
        self.value_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=4,
        )

        self.pack_start(
            self.value_box,
            True,
            True,
            0,
        )

        # Удаление
        remove_button = Gtk.Button(label='×')
        remove_button.set_tooltip_text('Удалить условие')
        remove_button.connect(
            'clicked',
            self.on_remove,
        )

        self.pack_start(
            remove_button,
            False,
            False,
            0,
        )

        self.property_combo.connect(
            'changed',
            self.on_property_changed,
        )

        self.operator_combo.connect(
            'changed',
            self.on_operator_changed,
        )

        self.update_operators()
        self.update_value_fields()

    def on_property_changed(self, combo):

        key = combo.get_active_id()

        if key is None:
            return

        if key != 'tags':
            self.condition.tags = []
            self.selected_tags = []

        self.condition.property_key = key

        self.condition.right_property = None

        self.update_operators()

        self.condition.operator = None
        self.operator_combo.set_active(-1)

        self.condition.value = None
        self.condition.upper_value = None

        self.condition.relative_period = None

        self.update_value_fields()
        self.notify_changed()

    def update_operators(self):

        key = self.property_combo.get_active_id()

        self.operator_combo.remove_all()

        for operator in get_operators(key):
            self.operator_combo.append(
                operator,
                OPERATORS[operator],
            )

    def on_operator_changed(self, combo):

        if self._updating_date_mode:
            return

        operator = combo.get_active_id()

        if operator is None:
            return

        self.condition.operator = operator
        self.condition.right_property = None
        self.condition.value = None
        self.condition.upper_value = None
        self.condition.relative_period = None

        if self.condition.property_key == 'tags':

            if operator in ('contains_tag', 'not_contains_tag'):
                self.condition.tags = self.selected_tags[:1]

            elif operator in ('has_no_tags', 'has_tags'):
                self.condition.tags = []

            else:
                self.condition.tags = list(self.selected_tags)

        self.update_value_fields()
        self.notify_changed()

    def on_choose_date(self, button, entry):

        dialog = Gtk.Dialog(
            title='Выбор даты',
            transient_for=self.get_toplevel(),
            modal=True,
        )

        dialog.add_button(
            'Отмена',
            Gtk.ResponseType.CANCEL,
        )

        dialog.add_button(
            'Выбрать',
            Gtk.ResponseType.OK,
        )

        calendar = Gtk.Calendar()

        current_date = parse_date_input(entry.get_text())

        if current_date is None:
            current_date = datetime.now().date()

        calendar.select_month(
            current_date.month - 1,
            current_date.year,
        )

        calendar.select_day(current_date.day)

        dialog.get_content_area().add(calendar)
        dialog.show_all()

        response = dialog.run()

        if response == Gtk.ResponseType.OK:
            year, month, day = calendar.get_date()

            entry.set_text(
                f'{day:02d}.{month + 1:02d}.{year:04d}'
            )

        dialog.destroy()

    def create_date_entry(self, placeholder, boundary):

        box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=3,
        )

        entry = Gtk.Entry()
        entry.set_placeholder_text(placeholder)
        entry.set_width_chars(10)

        entry.connect(
            'changed',
            self.on_date_changed,
            boundary,
        )

        button = Gtk.Button.new_from_icon_name(
            'x-office-calendar',
            Gtk.IconSize.BUTTON,
        )
        button.set_tooltip_text('Выбрать дату')

        button.connect(
            'clicked',
            self.on_choose_date,
            entry,
        )

        box.pack_start(entry, True, True, 0)
        box.pack_start(button, False, False, 0)

        return box, entry

    def create_datetime_entry(self, placeholder, boundary):

        box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=3,
        )

        date_entry = Gtk.Entry()
        date_entry.set_placeholder_text(placeholder)
        date_entry.set_width_chars(10)

        time_entry = Gtk.Entry()
        time_entry.set_placeholder_text('ЧЧ:ММ:СС')
        time_entry.set_width_chars(8)

        date_entry.connect(
            'changed',
            self.on_datetime_changed,
            time_entry,
            boundary,
            True,
        )

        time_entry.connect(
            'changed',
            self.on_datetime_changed,
            date_entry,
            boundary,
            False,
        )

        button = Gtk.Button.new_from_icon_name(
            'x-office-calendar',
            Gtk.IconSize.BUTTON,
        )
        button.set_tooltip_text('Выбрать дату')

        button.connect(
            'clicked',
            self.on_choose_date,
            date_entry,
        )

        box.pack_start(date_entry, True, True, 0)
        box.pack_start(button, False, False, 0)
        box.pack_start(time_entry, False, False, 0)

        return box, date_entry, time_entry

    def create_relative_period_fields(self, property_key):

        periods = (
            CALENDAR_RELATIVE_PERIODS
            if property_key in ('created_date', 'journal_date')
            else TIMESTAMP_RELATIVE_PERIODS
        )

        self.date_mode_combo = Gtk.ComboBoxText()
        self.date_mode_combo.append('exact', 'Точная дата')
        self.date_mode_combo.append(
            'relative',
            'Относительный период',
        )

        mode = (
            'relative'
            if self.condition.relative_period is not None
            else 'exact'
        )

        self.date_mode_combo.set_active_id(mode)

        self.date_mode_combo.connect(
            'changed',
            self.on_date_mode_changed,
        )

        self.relative_period_combo = Gtk.ComboBoxText()

        for key, label in periods:
            self.relative_period_combo.append(key, label)

        if self.condition.relative_period is not None:
            self.relative_period_combo.set_active_id(
                self.condition.relative_period
            )
        else:
            self.relative_period_combo.set_active(0)

        self.relative_period_combo.connect(
            'changed',
            self.on_relative_period_changed,
        )

        self.value_box.pack_start(
            self.date_mode_combo,
            False,
            False,
            0,
        )

        self.value_box.pack_start(
            self.relative_period_combo,
            False,
            False,
            0,
        )

        self.update_date_mode_visibility()

    def update_date_mode_visibility(self):

        relative = (
            self.date_mode_combo.get_active_id() == 'relative'
        )

        comparing = self.compare_check.get_active()

        self.operator_combo.set_visible(not relative)
        self.date_mode_combo.set_visible(not comparing)
        self.relative_period_combo.set_visible(
            relative and not comparing
        )

        if relative:
            self.condition.right_property = None
            self.compare_check.set_active(False)
            self.compare_check.set_sensitive(False)
            self.compare_check.hide()
            self.compare_combo.hide()

        else:
            self.compare_check.set_sensitive(
                self.compare_combo.get_model() is not None
                and self.compare_combo.get_model().iter_n_children(
                    None
                ) > 0
            )
            self.compare_check.show()

        for child in self.value_box.get_children():
            if child in (
                self.date_mode_combo,
                self.relative_period_combo,
            ):
                continue

            if child in (
                self.compare_check,
                self.compare_combo,
            ):
                continue

            child.set_visible(not relative)

        if not relative and self.compare_check.get_active():
            self.compare_combo.show()

    def on_date_mode_changed(self, combo):

        mode = combo.get_active_id()

        if mode == 'relative':
            self.condition.right_property = None
            self.condition.value = None
            self.condition.upper_value = None

            self.condition.relative_period = (
                self.relative_period_combo.get_active_id()
            )

            self.compare_check.set_active(False)

        else:
            self.condition.relative_period = None
            self.condition.value = None
            self.condition.upper_value = None

        self.update_date_mode_visibility()
        self.notify_changed()

    def on_relative_period_changed(self, combo):

        self.condition.relative_period = combo.get_active_id()
        self.notify_changed()

    def update_value_fields(self):

        for child in self.value_box.get_children():
            self.value_box.remove(child)

        operator = self.condition.operator
        property_key = self.condition.property_key

        property_type = EDITABLE_PROPERTIES[
            property_key
        ]['type']

        state_operators = (
            'is_present',
            'is_absent',
            'is_na',
            'is_error',
        )

        if operator in state_operators:

            self.condition.value = None
            self.condition.upper_value = None
            self.condition.right_property = None

        elif operator in ('between', 'not_between'):

            self.condition.right_property = None

            if property_type == 'date':

                if property_key in ('created_date', 'journal_date'):
                    first_box, first_entry = self.create_date_entry(
                        'От',
                        'lower',
                    )
                    second_box, second_entry = self.create_date_entry(
                        'До',
                        'upper',
                    )
                else:
                    first_box, first_entry, first_time = (
                        self.create_datetime_entry('От', 'lower')
                    )
                    second_box, second_entry, second_time = (
                        self.create_datetime_entry('До', 'upper')
                    )

                self.value_box.pack_start(
                    first_box, False, False, 0
                )
                self.value_box.pack_start(
                    second_box, False, False, 0
                )

            else:

                first_entry = Gtk.Entry()
                first_entry.set_placeholder_text('От')
                first_entry.set_width_chars(10)
                first_entry.connect(
                    'changed',
                    self.on_number_changed,
                    'lower',
                )

                second_entry = Gtk.Entry()
                second_entry.set_placeholder_text('До')
                second_entry.set_width_chars(10)
                second_entry.connect(
                    'changed',
                    self.on_number_changed,
                    'upper',
                )

                self.value_box.pack_start(
                    first_entry, False, False, 0
                )
                self.value_box.pack_start(
                    second_entry, False, False, 0
                )

            self.condition.value = None
            self.condition.upper_value = None

            self.value_box.show_all()

        elif property_type == 'tags':

            self.update_tag_fields()

            self.value_box.show_all()

        elif property_key == 'page_kind':

            self.page_kind_combo = Gtk.ComboBoxText()

            for key, label in PAGE_KIND_LABELS.items():
                self.page_kind_combo.append(key, label)

            if self.condition.value not in PAGE_KIND_LABELS:
                self.condition.value = 'CONTENT'

            self.page_kind_combo.set_active_id(
                self.condition.value
            )

            self.page_kind_combo.connect(
                'changed',
                self.on_page_kind_changed,
            )

            self.value_box.pack_start(
                self.page_kind_combo,
                False,
                False,
                0,
            )

            self.value_box.show_all()

        else:

            compatible = [
                key
                for key, definition in EDITABLE_PROPERTIES.items()
                if (
                    key != property_key
                    and properties_are_compatible(
                        property_key,
                        key,
                    )
                )
            ]

            if property_type == 'text':

                self.literal_entry = Gtk.Entry()
                self.literal_entry.set_placeholder_text('Значение')

                self.literal_entry.connect(
                    'changed',
                    self.on_text_changed,
                )

                self.condition.value = (
                    '' if self.condition.right_property is None
                    else None
                )

            elif property_type == 'number':

                self.literal_entry = Gtk.Entry()
                self.literal_entry.set_placeholder_text('Значение')
                self.literal_entry.set_width_chars(10)

                self.literal_entry.connect(
                    'changed',
                    self.on_number_changed,
                    'lower',
                )

                self.condition.value = None

            else:

                if property_key in ('created_date', 'journal_date'):

                    date_box, self.date_entry = (
                        self.create_date_entry(
                            'ДД.ММ.ГГГГ',
                            'lower',
                        )
                    )

                    self.value_box.pack_start(
                        date_box, False, False, 0
                    )

                else:

                    datetime_box, self.date_entry, self.time_entry = (
                        self.create_datetime_entry(
                            'ДД.ММ.ГГГГ',
                            'lower',
                        )
                    )

                    self.value_box.pack_start(
                        datetime_box, False, False, 0
                    )

                self.condition.value = None

            self.compare_combo = Gtk.ComboBoxText()

            for key in compatible:
                self.compare_combo.append(
                    key,
                    PROPERTY_DEFINITIONS[key]['label'],
                )

            self.compare_check = Gtk.CheckButton(
                label='Сравнить с другим свойством'
            )

            self.compare_check.set_sensitive(bool(compatible))

            self.compare_check.connect(
                'toggled',
                self.on_compare_toggled,
            )

            self.compare_combo.connect(
                'changed',
                self.on_right_property_changed,
            )

            if self.condition.right_property in compatible:
                self.compare_check.set_active(True)
                self.compare_combo.set_active_id(
                    self.condition.right_property
                )
            else:
                self.condition.right_property = None

            if self.condition.right_property is None:

                if property_type != 'date':
                    self.value_box.pack_start(
                        self.literal_entry,
                        True,
                        True,
                        0,
                    )

                self.value_box.pack_start(
                    self.compare_check,
                    False,
                    False,
                    0,
                )

            else:

                self.value_box.pack_start(
                    self.compare_check,
                    False,
                    False,
                    0,
                )

                self.value_box.pack_start(
                    self.compare_combo,
                    False,
                    False,
                    0,
                )

            if property_type == 'date':
                self.create_relative_period_fields(
                    property_key
                )

            self.value_box.show_all()

            if property_type == 'date':
                self.update_date_mode_visibility()

            if self.compare_check.get_active():

                if property_type != 'date':
                    self.literal_entry.hide()

                self.compare_combo.show()

            else:

                self.compare_combo.hide()

                if property_type != 'date':
                    self.literal_entry.show()

    def on_choose_tags(self, button):

        dialog = TagSelectionDialog(
            self.get_toplevel(),
            self.notebook,
            self.selected_tags,
        )

        response = dialog.run()

        if response == Gtk.ResponseType.OK:

            self.selected_tags = dialog.get_selected_tags()

            operator = self.condition.operator

            if operator in ('contains_tag', 'not_contains_tag'):
                self.condition.tags = self.selected_tags[:1]

            elif operator in ('has_no_tags', 'has_tags'):
                self.condition.tags = []

            else:
                self.condition.tags = list(self.selected_tags)

            self.update_value_fields()
            self.notify_changed()

        dialog.destroy()

    def update_tag_fields(self):

        operator = self.condition.operator

        if operator in ('has_no_tags', 'has_tags'):
            return

        self.tag_button = Gtk.Button(
            label='Выбрать теги…'
        )

        self.tag_button.connect(
            'clicked',
            self.on_choose_tags,
        )

        self.value_box.pack_start(
            self.tag_button,
            False,
            False,
            0,
        )

        if self.condition.tags:

            selected_text = ', '.join(
                '@' + tag
                for tag in self.condition.tags
            )

        else:
            selected_text = 'Теги не выбраны'

        self.tag_label = Gtk.Label(
            label=selected_text
        )

        self.tag_label.set_xalign(0)

        self.value_box.pack_start(
            self.tag_label,
            True,
            True,
            0,
        )

    def on_compare_toggled(self, checkbox):

        if (
            hasattr(self, 'date_mode_combo')
            and self.date_mode_combo.get_active_id() == 'relative'
        ):
            checkbox.set_active(False)
            return

        property_key = self.condition.property_key
        property_type = EDITABLE_PROPERTIES[
            property_key
        ]['type']

        if checkbox.get_active():

            compatible = [
                key
                for key in EDITABLE_PROPERTIES
                if (
                    key != property_key
                    and properties_are_compatible(
                        property_key,
                        key,
                    )
                )
            ]

            if not compatible:
                checkbox.set_active(False)
                return

            self.condition.value = None
            self.condition.upper_value = None

            if self.condition.right_property not in compatible:
                self.compare_combo.set_active_id(
                    compatible[0]
                )

            if self.compare_combo.get_parent() is None:
                self.value_box.pack_start(
                    self.compare_combo,
                    False,
                    False,
                    0,
                )

            if property_type == 'date':
                for child in self.value_box.get_children():
                    if child not in (
                        self.compare_check,
                        self.compare_combo,
                    ):
                        child.hide()
            else:
                self.literal_entry.hide()

            self.compare_combo.show()

            self.value_box.reorder_child(
                self.compare_combo,
                1,
            )

        else:

            self.condition.right_property = None
            self.condition.value = (
                '' if property_type == 'text'
                else None
            )

            self.compare_combo.hide()

            if property_type == 'date':
                self.update_date_mode_visibility()
            else:
                self.literal_entry.show()

        self.notify_changed()

    def on_right_property_changed(self, combo):

        key = combo.get_active_id()

        if key is not None:
            self.condition.right_property = key
            self.condition.value = None
            self.condition.upper_value = None

        self.notify_changed()

    def on_page_kind_changed(self, combo):

        value = combo.get_active_id()

        if value is not None:
            self.condition.value = value
            self.notify_changed()

    def on_text_changed(self, entry):

        self.condition.value = entry.get_text()
        self.notify_changed()

    def on_number_changed(self, entry, boundary):

        text = entry.get_text().strip()

        try:
            value = int(text) if text else None
        except ValueError:
            value = None

        if boundary == 'lower':
            self.condition.value = value
        else:
            self.condition.upper_value = value

        self.notify_changed()

    def on_date_changed(self, entry, boundary):

        value = parse_date_input(entry.get_text())

        if boundary == 'lower':
            self.condition.value = value
        else:
            self.condition.upper_value = value

        self.notify_changed()

    def on_datetime_changed(
        self,
        entry,
        other_entry,
        boundary,
        is_date,
    ):

        if is_date:
            date_text = entry.get_text()
            time_text = other_entry.get_text()
        else:
            date_text = other_entry.get_text()
            time_text = entry.get_text()

        value = parse_datetime_input(date_text, time_text)

        if boundary == 'lower':
            self.condition.value = value
        else:
            self.condition.upper_value = value

        self.notify_changed()

    def is_valid(self):

        operator = self.condition.operator
        property_key = self.condition.property_key

        # Относительный период не требует точной даты.
        if self.condition.relative_period is not None:
            return self.condition.right_property is None

        if operator is None:
            return False

        state_operators = (
            'is_present',
            'is_absent',
            'is_na',
            'is_error',
        )

        if operator in state_operators:
            return True

        if self.condition.right_property is not None:
            return (
                self.condition.right_property in EDITABLE_PROPERTIES
                and properties_are_compatible(
                    property_key,
                    self.condition.right_property,
                )
            )

        property_type = EDITABLE_PROPERTIES[
            property_key
        ]['type']

        if property_type == 'tags':
            if operator in ('has_no_tags', 'has_tags'):
                return True

            if operator in ('contains_tag', 'not_contains_tag'):
                return len(self.condition.tags) == 1

            if operator in ('contains_any', 'contains_all'):
                return len(self.condition.tags) >= 1

            return False

        if operator in ('between', 'not_between'):

            lower = self.condition.value
            upper = self.condition.upper_value

            if property_type == 'date':
                return (
                    isinstance(lower, datetime)
                    and isinstance(upper, datetime)
                    and lower <= upper
                )

            return (
                isinstance(lower, int)
                and isinstance(upper, int)
                and lower <= upper
            )

        if property_type == 'text':
            return (
                isinstance(self.condition.value, str)
                and len(self.condition.value) > 0
            )

        if property_type == 'number':
            return isinstance(self.condition.value, int)

        return isinstance(self.condition.value, datetime)

    def notify_changed(self):
        self.on_changed_callback()

    def on_remove(self, button):

        self.group.remove(self.condition)
        self.on_remove_callback(self)

PAGE_KIND_LABELS = {
    'CONTENT': 'Содержит реальную заметку',
    'CALENDAR': 'Календарная страница журнала',
    'CONTAINER': 'Контейнер без своего файла (содержит подстраницы)',
    'PLACEHOLDER': 'Заглушка для ссылки (несуществующая страница)',
    'UNEXPECTED': 'Неопределённый тип',
}

RESULT_COLUMNS = (
    ('name', 'Имя заметки'),
    ('page_kind', 'Тип страницы'),
    ('tags', 'Теги'),
    ('notebook', 'Блокнот'),
    ('location', 'Расположение'),
    ('full_path', 'Полный путь'),
    ('internal_title', 'Внутренний заголовок'),
    ('created_date', 'Создано'),
    ('creation_date', 'Creation-Date'),
    ('btime', 'btime'),
    ('mtime', 'mtime'),
    ('ctime', 'ctime'),
    ('journal_date', 'Дата по журналу'),
    ('size', 'Размер'),
)

def format_result_value(property_value, property_key):
    """Преобразует значение свойства в строку для таблицы."""

    if property_value.state == PropertyState.ABSENT:
        return 'ABSENT'

    if property_value.state == PropertyState.NOT_APPLICABLE:
        return 'N/A'

    if property_value.state == PropertyState.ERROR:
        return 'ERROR'

    value = property_value.value

    if property_key == 'tags':
        return ', '.join('@' + tag for tag in value) if value else 'НЕТ'

    if property_key == 'page_kind':
        return PAGE_KIND_LABELS.get(str(value), str(value))

    if isinstance(value, datetime):
        value = value.astimezone()

        if property_key in ('created_date', 'journal_date'):
            return value.strftime('%d.%m.%Y')

        return value.strftime('%d.%m.%Y %H:%M:%S')

    return str(value)

class AddTagsDialog(Gtk.Dialog):
    """Диалог ввода тегов для массового добавления."""

    def __init__(self, parent, selected_count):

        Gtk.Dialog.__init__(
            self,
            title='Добавить теги',
            transient_for=parent,
            modal=True,
        )

        self.add_button(
            'Отмена',
            Gtk.ResponseType.CANCEL,
        )

        self.add_button(
            'Продолжить',
            Gtk.ResponseType.OK,
        )

        self.set_default_response(Gtk.ResponseType.OK)
        self.set_default_size(450, 300)

        content = self.get_content_area()
        content.set_spacing(8)
        content.set_border_width(10)

        label = Gtk.Label(
            label='Введите названия тегов через пробел или с новой строки:'
        )
        label.set_xalign(0)

        content.pack_start(
            label,
            False,
            False,
            0,
        )

        self.textview = Gtk.TextView()
        self.textview.set_wrap_mode(Gtk.WrapMode.WORD)
        self.textview.set_accepts_tab(True)

        self.textbuffer = self.textview.get_buffer()

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC,
            Gtk.PolicyType.AUTOMATIC,
        )
        scrolled.set_min_content_height(150)
        scrolled.add(self.textview)

        content.pack_start(
            scrolled,
            True,
            True,
            0,
        )

        hint = Gtk.Label(
            label='Например: важное проект чтение'
        )
        hint.set_xalign(0)
        hint.set_opacity(0.65)

        content.pack_start(
            hint,
            False,
            False,
            0,
        )

        count_label = Gtk.Label(
            label=f'Выбрано заметок: {selected_count}'
        )
        count_label.set_xalign(0)

        content.pack_start(
            count_label,
            False,
            False,
            0,
        )

        self.show_all()

    def get_input_text(self):
        start, end = self.textbuffer.get_bounds()

        return self.textbuffer.get_text(
            start,
            end,
            True,
        )


class PreviewWindow(Gtk.Dialog):
    """Предварительный просмотр массового добавления тегов."""

    COL_RECORD = 0
    COL_NAME = 1
    COL_PATH = 2
    COL_TAGS = 3
    COL_RESULT = 4
    COL_EXCLUDED = 5

    def __init__(self, parent, records, tags, analyses):

        Gtk.Dialog.__init__(
            self,
            title='Предварительный просмотр — Добавить теги',
            transient_for=parent,
            modal=True,
        )

        self.add_button('Отмена', Gtk.ResponseType.CANCEL)
        self.add_button('Назад', Gtk.ResponseType.REJECT)
        self.add_button('Продолжить', Gtk.ResponseType.OK)

        self.set_default_size(850, 500)
        self.set_default_response(Gtk.ResponseType.OK)

        self.records = records
        self.tags = tags
        self.analyses = analyses

        content = self.get_content_area()
        content.set_spacing(8)
        content.set_border_width(10)

        tags_label = Gtk.Label(
            label='Теги для добавления: ' + ' '.join(tags)
        )
        tags_label.set_xalign(0)
        content.pack_start(tags_label, False, False, 0)

        self.count_label = Gtk.Label(
            label=f'Выбрано заметок: {len(records)}'
        )
        self.count_label.set_xalign(0)
        content.pack_start(self.count_label, False, False, 0)

        self.store = Gtk.ListStore(
            object,
            str,
            str,
            str,
            str,
            bool,
            str,
        )

        self.treeview = Gtk.TreeView(model=self.store)
        self.treeview.set_headers_visible(True)

        columns = (
            ('Заметка', self.COL_NAME),
            ('Полный путь', self.COL_PATH),
            ('Будут добавлены', self.COL_TAGS),
            ('Результат', self.COL_RESULT),
        )

        for title, column_id in columns:
            renderer = Gtk.CellRendererText()
            column = Gtk.TreeViewColumn(
                title,
                renderer,
                text=column_id,
            )
            column.set_cell_data_func(
                renderer,
                self.set_row_style,
            )
            column.set_resizable(True)
            column.set_sort_column_id(column_id)
            self.treeview.append_column(column)

        self.treeview.get_selection().set_mode(
            Gtk.SelectionMode.MULTIPLE
        )

        self.treeview.connect(
            'key-press-event',
            self.on_key_press,
        )

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC,
            Gtk.PolicyType.AUTOMATIC,
        )
        scrolled.add(self.treeview)

        content.pack_start(scrolled, True, True, 0)

        self.show_all()


    def populate(self):
        """Заполняет таблицу результатами анализа."""

        self.store.clear()

        for record, analysis in zip(self.records, self.analyses):

            name = record.name
            path = str(record)

            if analysis.status == ANALYSIS_CHANGE:
                added_tags = analysis.changes.get('added', [])
                tags_text = ' '.join(added_tags)
                result = 'Будут добавлены'

            elif analysis.status == ANALYSIS_UNCHANGED:
                tags_text = '—'
                result = 'Уже имеются'

            elif analysis.status == ANALYSIS_SKIPPED:
                tags_text = '—'
                result = 'Пропущена: ' + (analysis.reason or '')

            elif analysis.status == ANALYSIS_ERROR:
                tags_text = '—'
                result = 'Ошибка: ' + (analysis.error_message or '')

            else:
                tags_text = '—'
                result = 'Неизвестный результат анализа'

            self.store.append((
                record,
                name,
                path,
                tags_text,
                result,
                False,
                result,
            ))

    def get_excluded_records(self):
        """Возвращает записи, исключённые пользователем."""

        excluded = []

        for row in self.store:
            if row[self.COL_EXCLUDED]:
                excluded.append(row[self.COL_RECORD])

        return excluded

    def set_row_style(self, column, renderer, model, tree_iter, user_data=None):
        """Отображает исключённые заметки серым цветом."""
        excluded = model.get_value(tree_iter, self.COL_EXCLUDED)

        if excluded:
            renderer.set_property('foreground', '#888888')
            renderer.set_property('foreground-set', True)
        else:
            renderer.set_property('foreground-set', False)

    def on_key_press(self, treeview, event):
        """Исключает или возвращает выделенные заметки."""

        if event.keyval == Gdk.KEY_Delete:
            excluded = True
        elif event.keyval == Gdk.KEY_Insert:
            excluded = False
        else:
            return False

        selection = treeview.get_selection()
        model, paths = selection.get_selected_rows()

        for path in paths:
            tree_iter = model.get_iter(path)

            model.set_value(
                tree_iter,
                self.COL_EXCLUDED,
                excluded,
            )

            result = (
                'Исключена пользователем'
                if excluded
                else model.get_value(tree_iter, 6)
            )

            model.set_value(
                tree_iter,
                self.COL_RESULT,
                result,
            )

        return True


class BrokenLinksPreviewWindow(Gtk.Dialog):
    """Предварительный просмотр удаления висячих ссылок."""

    COL_RECORD = 0
    COL_NAME = 1
    COL_TARGET = 2
    COL_COUNT = 3
    COL_INCLUDED = 4
    COL_IS_PARENT = 5

    def __init__(
        self,
        parent,
        records,
        analyses,
        opener,
    ):
        Gtk.Dialog.__init__(
            self,
            title='Предварительный просмотр — Удалить висячие ссылки',
            transient_for=parent,
            modal=True,
        )

        self.add_button('Отмена', Gtk.ResponseType.CANCEL)
        self.add_button('Назад', Gtk.ResponseType.REJECT)
        self.continue_button = self.add_button(
            'Продолжить',
            Gtk.ResponseType.OK,
        )

        self.set_default_size(850, 500)
        self.set_default_response(Gtk.ResponseType.OK)

        self.records = records
        self.analyses = analyses
        self.opener = opener

        content = self.get_content_area()
        content.set_spacing(8)
        content.set_border_width(10)

        self.count_label = Gtk.Label()
        self.count_label.set_xalign(0)
        content.pack_start(
            self.count_label,
            False,
            False,
            0,
        )

        selection_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=6,
        )

        select_all_button = Gtk.Button(
            label='Выбрать все',
        )
        select_all_button.connect(
            'clicked',
            self.on_select_all,
        )
        selection_box.pack_start(
            select_all_button,
            False,
            False,
            0,
        )

        deselect_all_button = Gtk.Button(
            label='Снять все',
        )
        deselect_all_button.connect(
            'clicked',
            self.on_deselect_all,
        )
        selection_box.pack_start(
            deselect_all_button,
            False,
            False,
            0,
        )

        invert_button = Gtk.Button(
            label='Инвертировать',
        )
        invert_button.connect(
            'clicked',
            self.on_invert_selection,
        )
        selection_box.pack_start(
            invert_button,
            False,
            False,
            0,
        )

        content.pack_start(
            selection_box,
            False,
            False,
            0,
        )

        self.store = Gtk.TreeStore(
            object,
            str,
            str,
            int,
            bool,
            bool,
        )

        self.treeview = Gtk.TreeView(
            model=self.store,
        )
        self.treeview.set_headers_visible(True)

        toggle_renderer = Gtk.CellRendererToggle()
        toggle_renderer.connect(
            'toggled',
            self.on_toggle,
        )

        toggle_column = Gtk.TreeViewColumn(
            'Обрабатывать',
            toggle_renderer,
        )
        toggle_column.set_cell_data_func(
            toggle_renderer,
            self.set_toggle_cell,
        )
        self.treeview.append_column(toggle_column)

        columns = (
            ('Заметка', self.COL_NAME),
            ('Цель', self.COL_TARGET),
            ('Ссылок', self.COL_COUNT),
        )

        for title, column_id in columns:
            renderer = Gtk.CellRendererText()

            column = Gtk.TreeViewColumn(
                title,
                renderer,
                text=column_id,
            )
            column.set_resizable(True)

            if column_id == self.COL_COUNT:
                column.set_alignment(1.0)

            self.treeview.append_column(column)

        self.treeview.connect(
            'row-activated',
            self.on_row_activated,
        )

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC,
            Gtk.PolicyType.AUTOMATIC,
        )
        scrolled.add(self.treeview)

        content.pack_start(
            scrolled,
            True,
            True,
            0,
        )

        self.populate()
        self.update_count()

        self.show_all()

    def populate(self):
        """Создаёт родительские строки заметок и дочерние строки целей."""

        self.store.clear()

        for record, analysis in zip(
            self.records,
            self.analyses,
        ):
            if analysis.status != ANALYSIS_CHANGE:
                continue

            targets = analysis.changes.get('targets', {})
            total = sum(targets.values())

            parent_iter = self.store.append(
                None,
                (
                    record,
                    record.name,
                    '',
                    total,
                    True,
                    True,
                ),
            )

            for target, count in sorted(targets.items()):
                self.store.append(
                    parent_iter,
                    (
                        None,
                        '',
                        target,
                        count,
                        False,
                        False,
                    ),
                )

    def set_toggle_cell(
        self,
        column,
        renderer,
        model,
        tree_iter,
        user_data=None,
    ):
        """Показывает флажок только у заметок."""

        is_parent = model.get_value(
            tree_iter,
            self.COL_IS_PARENT,
        )

        renderer.set_property('visible', is_parent)

        if is_parent:
            renderer.set_property(
                'active',
                model.get_value(
                    tree_iter,
                    self.COL_INCLUDED,
                ),
            )

    def on_toggle(self, renderer, path):
        tree_iter = self.store.get_iter(path)

        if not self.store.get_value(
            tree_iter,
            self.COL_IS_PARENT,
        ):
            return

        included = not self.store.get_value(
            tree_iter,
            self.COL_INCLUDED,
        )

        self.store.set_value(
            tree_iter,
            self.COL_INCLUDED,
            included,
        )

        self.update_count()

    def on_select_all(self, button):
        """Отмечает все заметки."""

        self._set_all_included(True)

    def on_deselect_all(self, button):
        """Снимает отметки со всех заметок."""

        self._set_all_included(False)

    def on_invert_selection(self, button):
        """Инвертирует отметки всех заметок."""

        for row in self.store:
            included = not row[self.COL_INCLUDED]
            row[self.COL_INCLUDED] = included

        self.update_count()

    def _set_all_included(self, included):
        """Устанавливает одинаковое состояние всем заметкам."""

        for row in self.store:
            row[self.COL_INCLUDED] = included

        self.update_count()

    def update_count(self):
        """Обновляет число отмеченных заметок и ссылок."""

        selected = 0
        total_links = 0

        for row in self.store:
            if row[self.COL_INCLUDED]:
                selected += 1
                total_links += row[self.COL_COUNT]

        self.count_label.set_text(
            f'Выбрано заметок: {selected}; '
            f'будет удалено ссылок: {total_links}'
        )

        self.continue_button.set_sensitive(
            selected > 0
        )

    def get_excluded_records(self):
        """Возвращает заметки, исключённые пользователем."""

        excluded = []

        for row in self.store:
            if not row[self.COL_INCLUDED]:
                excluded.append(row[self.COL_RECORD])

        return excluded

    def on_row_activated(self, treeview, path, column):
        """Открывает заметку по двойному щелчку."""

        tree_iter = self.store.get_iter(path)

        if not self.store.get_value(
            tree_iter,
            self.COL_IS_PARENT,
        ):
            return

        record = self.store.get_value(
            tree_iter,
            self.COL_RECORD,
        )

        self.opener.open_page(record)


class RemoveTagsPreviewWindow(Gtk.Dialog):
    """Предварительный просмотр удаления тегов."""

    COL_TAG = 0
    COL_RECORD = 1
    COL_COUNT = 2
    COL_INCLUDED = 3
    COL_IS_TAG = 4
    COL_INCONSISTENT = 5

    def __init__(
        self,
        parent,
        records,
        tag_index,
        opener,
    ):
        Gtk.Dialog.__init__(
            self,
            title='Предварительный просмотр — Удалить теги',
            transient_for=parent,
            modal=True,
        )

        self.add_button('Отмена', Gtk.ResponseType.CANCEL)
        self.add_button('Назад', Gtk.ResponseType.REJECT)
        self.continue_button = self.add_button(
            'Продолжить',
            Gtk.ResponseType.OK,
        )

        self.set_default_size(850, 550)
        self.set_default_response(Gtk.ResponseType.OK)

        self.records = records
        self.tag_index = tag_index
        self.opener = opener

        self.record_map = {
            str(record): record
            for record in records
        }

        content = self.get_content_area()
        content.set_spacing(8)
        content.set_border_width(10)

        self.count_label = Gtk.Label()
        self.count_label.set_xalign(0)
        content.pack_start(
            self.count_label,
            False,
            False,
            0,
        )

        selection_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
        )

        tag_buttons = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=6,
        )

        tag_label = Gtk.Label(label='Теги:')
        tag_label.set_xalign(0)
        tag_buttons.pack_start(tag_label, False, False, 0)

        select_tags_button = Gtk.Button(
            label='Выбрать все теги',
        )
        select_tags_button.connect(
            'clicked',
            self.on_select_all_tags,
        )
        tag_buttons.pack_start(
            select_tags_button,
            False,
            False,
            0,
        )

        deselect_tags_button = Gtk.Button(
            label='Снять все теги',
        )
        deselect_tags_button.connect(
            'clicked',
            self.on_deselect_all_tags,
        )
        tag_buttons.pack_start(
            deselect_tags_button,
            False,
            False,
            0,
        )

        selection_box.pack_start(
            tag_buttons,
            False,
            False,
            0,
        )

        page_buttons = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=6,
        )

        page_label = Gtk.Label(label='Страницы:')
        page_label.set_xalign(0)
        page_buttons.pack_start(page_label, False, False, 0)

        select_pages_button = Gtk.Button(
            label='Выбрать все страницы',
        )
        select_pages_button.connect(
            'clicked',
            self.on_select_all_pages,
        )
        page_buttons.pack_start(
            select_pages_button,
            False,
            False,
            0,
        )

        deselect_pages_button = Gtk.Button(
            label='Снять все страницы',
        )
        deselect_pages_button.connect(
            'clicked',
            self.on_deselect_all_pages,
        )
        page_buttons.pack_start(
            deselect_pages_button,
            False,
            False,
            0,
        )

        selection_box.pack_start(
            page_buttons,
            False,
            False,
            0,
        )

        content.pack_start(
            selection_box,
            False,
            False,
            0,
        )

        self.store = Gtk.TreeStore(
            str,
            object,
            int,
            bool,
            bool,
            bool,
        )

        self.treeview = Gtk.TreeView(
            model=self.store,
        )
        self.treeview.set_headers_visible(True)

        toggle_renderer = Gtk.CellRendererToggle()
        toggle_renderer.connect(
            'toggled',
            self.on_toggle,
        )

        toggle_column = Gtk.TreeViewColumn(
            'Удалять',
            toggle_renderer,
        )
        toggle_column.set_cell_data_func(
            toggle_renderer,
            self.set_toggle_cell,
        )
        self.treeview.append_column(toggle_column)

        tag_renderer = Gtk.CellRendererText()
        tag_column = Gtk.TreeViewColumn(
            'Тег / страница',
            tag_renderer,
            text=self.COL_TAG,
        )
        tag_column.set_resizable(True)
        self.treeview.append_column(tag_column)

        count_renderer = Gtk.CellRendererText()
        count_column = Gtk.TreeViewColumn(
            'Вхождений',
            count_renderer,
            text=self.COL_COUNT,
        )
        count_column.set_resizable(True)
        count_column.set_alignment(1.0)
        self.treeview.append_column(count_column)

        self.treeview.connect(
            'row-activated',
            self.on_row_activated,
        )

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC,
            Gtk.PolicyType.AUTOMATIC,
        )
        scrolled.add(self.treeview)

        content.pack_start(
            scrolled,
            True,
            True,
            0,
        )

        self.populate()
        self.update_count()

        self.show_all()

    def populate(self):
        """Создаёт строки тегов и содержащих их страниц."""

        self.store.clear()

        for tag, pages in sorted(self.tag_index.items()):
            total = sum(pages.values())

            parent_iter = self.store.append(
                None,
                (
                    '@' + tag,
                    None,
                    total,
                    False,
                    True,
                    False,
                ),
            )

            for record_path, count in sorted(pages.items()):
                record = self.record_map.get(record_path)

                if record is None:
                    continue

                self.store.append(
                    parent_iter,
                    (
                        record.name,
                        record,
                        count,
                        False,
                        False,
                        False,
                    ),
                )

    def set_toggle_cell(
        self,
        column,
        renderer,
        model,
        tree_iter,
        user_data=None,
    ):
        """Настраивает флажки для тегов и страниц."""

        renderer.set_property('visible', True)
        renderer.set_property(
            'active',
            model.get_value(
                tree_iter,
                self.COL_INCLUDED,
            ),
        )
        renderer.set_property(
            'inconsistent',
            model.get_value(
                tree_iter,
                self.COL_INCONSISTENT,
            ),
        )

    def on_toggle(self, renderer, path):
        """Переключает тег или отдельную страницу."""

        tree_iter = self.store.get_iter(path)

        is_tag = self.store.get_value(
            tree_iter,
            self.COL_IS_TAG,
        )

        included = not self.store.get_value(
            tree_iter,
            self.COL_INCLUDED,
        )

        if is_tag:
            parent_path = self.store.get_path(tree_iter)
            parent_row = self.store[parent_path]

            for child_row in parent_row.iterchildren():
                child_row[self.COL_INCLUDED] = included

            self.update_parent_state(tree_iter)

        else:
            self.store.set_value(
                tree_iter,
                self.COL_INCLUDED,
                included,
            )

            parent = self.store.iter_parent(tree_iter)

            if parent is not None:
                self.update_parent_state(parent)

        self.update_count()

    def update_parent_state(self, parent_iter):
        """Пересчитывает состояние родительского тега."""

        parent_path = self.store.get_path(parent_iter)
        parent_row = self.store[parent_path]

        total = 0
        selected = 0

        for child_row in parent_row.iterchildren():
            total += 1

            if child_row[self.COL_INCLUDED]:
                selected += 1

        active = total > 0 and selected == total
        inconsistent = 0 < selected < total

        parent_row[self.COL_INCLUDED] = active
        parent_row[self.COL_INCONSISTENT] = inconsistent

    def _set_all_pages(self, included):
        """Устанавливает состояние всех дочерних строк."""

        for parent_row in self.store:
            for child_row in parent_row.iterchildren():
                child_row[self.COL_INCLUDED] = included

            parent_iter = self.store.get_iter(
                parent_row.path,
            )
            self.update_parent_state(parent_iter)

        self.update_count()

    def on_select_all_tags(self, button):
        self._set_all_pages(True)

    def on_deselect_all_tags(self, button):
        self._set_all_pages(False)

    def on_select_all_pages(self, button):
        self._set_all_pages(True)

    def on_deselect_all_pages(self, button):
        self._set_all_pages(False)

    def update_count(self):
        """Обновляет число выбранных сочетаний и вхождений."""

        selected = 0
        total_occurrences = 0

        for parent_row in self.store:
            for child_row in parent_row.iterchildren():
                if child_row[self.COL_INCLUDED]:
                    selected += 1
                    total_occurrences += child_row[self.COL_COUNT]

        self.count_label.set_text(
            f'Выбрано сочетаний «тег — страница»: {selected}; '
            f'будет удалено вхождений: {total_occurrences}'
        )

        self.continue_button.set_sensitive(
            selected > 0
        )

    def get_selected_tags(self):
        """Возвращает выбранные сочетания «тег — страница»."""

        selected = {}

        for parent_row in self.store:
            tag = parent_row[self.COL_TAG].removeprefix('@')

            for child_row in parent_row.iterchildren():
                if child_row[self.COL_INCLUDED]:
                    record = child_row[self.COL_RECORD]

                    selected.setdefault(
                        str(record),
                        set(),
                    ).add(tag)

        return selected

    def on_row_activated(self, treeview, path, column):
        """Открывает заметку по двойному щелчку."""

        tree_iter = self.store.get_iter(path)

        if self.store.get_value(
            tree_iter,
            self.COL_IS_TAG,
        ):
            return

        record = self.store.get_value(
            tree_iter,
            self.COL_RECORD,
        )

        if record is not None:
            self.opener.open_page(record)


class ConfirmationDialog(Gtk.Dialog):
    """Подтверждение массовой операции."""

    def __init__(
        self,
        parent,
        tags,
        summary,
    ):
        Gtk.Dialog.__init__(
            self,
            title='Подтверждение — Добавить теги',
            transient_for=parent,
            modal=True,
        )

        self.add_button('Отмена', Gtk.ResponseType.CANCEL)
        self.add_button('Назад', Gtk.ResponseType.REJECT)
        self.add_button('Выполнить', Gtk.ResponseType.OK)

        self.set_default_size(450, 350)
        self.set_default_response(Gtk.ResponseType.OK)

        content = self.get_content_area()
        content.set_spacing(10)
        content.set_border_width(12)

        operation_label = Gtk.Label(
            label='Операция: Добавить теги'
        )
        operation_label.set_xalign(0)
        content.pack_start(operation_label, False, False, 0)

        tags_label = Gtk.Label(
            label='Теги: ' + ' '.join(tags)
        )
        tags_label.set_xalign(0)
        content.pack_start(tags_label, False, False, 0)

        separator = Gtk.Separator(
            orientation=Gtk.Orientation.HORIZONTAL
        )
        content.pack_start(separator, False, False, 4)

        labels = (
            ('Выбрано заметок', summary.selected),
            ('Будут изменены', summary.changed),
            ('Уже имеются', summary.unchanged),
            ('Будут пропущены', summary.skipped),
            ('Ошибки', summary.errors),
            ('Исключены пользователем', summary.excluded),
        )

        for title, count in labels:
            label = Gtk.Label(
                label=f'{title}: {count}'
            )
            label.set_xalign(0)
            content.pack_start(label, False, False, 0)

        self.show_all()

class BrokenLinksConfirmationDialog(Gtk.Dialog):
    """Подтверждение удаления висячих ссылок."""

    def __init__(
        self,
        parent,
        summary,
        links_to_remove,
    ):
        Gtk.Dialog.__init__(
            self,
            title='Подтверждение — Удалить висячие ссылки',
            transient_for=parent,
            modal=True,
        )

        self.add_button('Отмена', Gtk.ResponseType.CANCEL)
        self.add_button('Назад', Gtk.ResponseType.REJECT)
        self.add_button('Выполнить', Gtk.ResponseType.OK)

        self.set_default_size(450, 350)
        self.set_default_response(Gtk.ResponseType.OK)

        content = self.get_content_area()
        content.set_spacing(10)
        content.set_border_width(12)

        operation_label = Gtk.Label(
            label='Операция: Удалить висячие ссылки'
        )
        operation_label.set_xalign(0)
        content.pack_start(operation_label, False, False, 0)

        separator = Gtk.Separator(
            orientation=Gtk.Orientation.HORIZONTAL
        )
        content.pack_start(separator, False, False, 4)

        labels = (
            ('Выбрано заметок', summary.selected),
            ('Будут изменены', summary.changed),
            ('Без изменений', summary.unchanged),
            ('Будут пропущены', summary.skipped),
            ('Ошибки', summary.errors),
            ('Исключены пользователем', summary.excluded),
            ('Будет удалено ссылок', links_to_remove),
        )

        for title, count in labels:
            label = Gtk.Label(
                label=f'{title}: {count}'
            )
            label.set_xalign(0)
            content.pack_start(label, False, False, 0)

        self.show_all()


class RemoveTagsConfirmationDialog(Gtk.Dialog):
    """Подтверждение удаления тегов."""

    def __init__(
        self,
        parent,
        summary,
        tags_to_remove,
        occurrences_to_remove,
        tag_counts,
        has_repeated_occurrences,
    ):
        Gtk.Dialog.__init__(
            self,
            title='Подтверждение — Удалить теги',
            transient_for=parent,
            modal=True,
        )

        self.add_button('Отмена', Gtk.ResponseType.CANCEL)
        self.add_button('Назад', Gtk.ResponseType.REJECT)
        self.add_button('Выполнить', Gtk.ResponseType.OK)

        self.set_default_size(500, 450)
        self.set_default_response(Gtk.ResponseType.OK)

        content = self.get_content_area()
        content.set_spacing(10)
        content.set_border_width(12)

        operation_label = Gtk.Label(
            label='Операция: Удалить теги'
        )
        operation_label.set_xalign(0)
        content.pack_start(
            operation_label,
            False,
            False,
            0,
        )

        separator = Gtk.Separator(
            orientation=Gtk.Orientation.HORIZONTAL
        )
        content.pack_start(
            separator,
            False,
            False,
            4,
        )

        labels = (
            ('Выбрано заметок', summary.selected),
            ('Будут изменены', summary.changed),
            ('Без изменений', summary.unchanged),
            ('Будут пропущены', summary.skipped),
            ('Ошибки', summary.errors),
            ('Исключены пользователем', summary.excluded),
            ('Будет удалено тегов', tags_to_remove),
            ('Будет удалено вхождений', occurrences_to_remove),
        )

        for title, count in labels:
            label = Gtk.Label(
                label=f'{title}: {count}'
            )
            label.set_xalign(0)
            content.pack_start(
                label,
                False,
                False,
                0,
            )

        if has_repeated_occurrences:
            warning = Gtk.Label(
                label=(
                    'Внимание: некоторые выбранные теги встречаются '
                    'на страницах несколько раз. При удалении будут '
                    'удалены все их вхождения.'
                )
            )
            warning.set_xalign(0)
            warning.set_line_wrap(True)
            warning.set_line_wrap_mode(2)
            content.pack_start(
                warning,
                False,
                False,
                4,
            )

        separator = Gtk.Separator(
            orientation=Gtk.Orientation.HORIZONTAL
        )
        content.pack_start(
            separator,
            False,
            False,
            4,
        )

        tags_label = Gtk.Label(
            label='Удаляемые теги и число вхождений:'
        )
        tags_label.set_xalign(0)
        content.pack_start(
            tags_label,
            False,
            False,
            0,
        )

        tags_text = '\n'.join(
            f'@{tag}: {count}'
            for tag, count in sorted(tag_counts.items())
        )

        tags_list = Gtk.Label(label=tags_text)
        tags_list.set_xalign(0)
        tags_list.set_selectable(True)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC,
            Gtk.PolicyType.AUTOMATIC,
        )
        scrolled.add(tags_list)

        content.pack_start(
            scrolled,
            True,
            True,
            0,
        )

        self.show_all()


class ProgressWindow(Gtk.Dialog):
    """Отображает ход массовой операции."""

    def __init__(self, parent, summary):
        Gtk.Dialog.__init__(
            self,
            title='Выполнение операции',
            transient_for=parent,
            modal=True,
        )

        self.set_default_size(500, 350)
        self.set_deletable(False)

        self.summary = summary
        self.finished = False
        self.stop_requested = False

        content = self.get_content_area()
        content.set_spacing(10)
        content.set_border_width(12)

        self.status_label = Gtk.Label(
            label='Подготовка к выполнению операции…'
        )
        self.status_label.set_xalign(0)
        content.pack_start(
            self.status_label,
            False,
            False,
            0,
        )

        self.current_label = Gtk.Label(
            label='Обрабатываемая заметка: —'
        )
        self.current_label.set_xalign(0)
        self.current_label.set_line_wrap(True)
        content.pack_start(
            self.current_label,
            False,
            False,
            0,
        )

        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.set_show_text(True)
        content.pack_start(
            self.progress_bar,
            False,
            False,
            0,
        )

        separator = Gtk.Separator(
            orientation=Gtk.Orientation.HORIZONTAL
        )
        content.pack_start(
            separator,
            False,
            False,
            4,
        )

        self.counter_labels = {}

        counters = (
            ('changed', 'Изменено'),
            ('unchanged', 'Без изменений'),
            ('skipped', 'Пропущено'),
            ('errors', 'Ошибок'),
            ('excluded', 'Исключено'),
            ('not_processed', 'Не обработано'),
        )

        for key, title in counters:
            label = Gtk.Label(label=f'{title}: 0')
            label.set_xalign(0)

            content.pack_start(
                label,
                False,
                False,
                0,
            )

            self.counter_labels[key] = label

        self.stop_button = Gtk.Button(
            label='Прервать'
        )

        self.stop_button.connect(
            'clicked',
            self.on_stop_clicked,
        )

        content.pack_start(
            self.stop_button,
            False,
            False,
            6,
        )

        self.show_all()

        self.update_summary(summary)

    def on_stop_clicked(self, button):
        """Запрашивает безопасное прерывание или закрывает окно."""

        if self.finished:
            self.response(Gtk.ResponseType.CLOSE)
            return

        if self.stop_requested:
            return

        self.stop_requested = True

        self.stop_button.set_label('Прерывание…')
        self.stop_button.set_sensitive(False)

        self.status_label.set_text(
            'Ожидание безопасного завершения текущей заметки…'
        )

    def update_summary(self, summary):
        """Обновляет счётчики."""

        self.summary = summary

        titles = {
            'changed': 'Изменено',
            'unchanged': 'Без изменений',
            'skipped': 'Пропущено',
            'errors': 'Ошибок',
            'excluded': 'Исключено',
            'not_processed': 'Не обработано',
        }

        for key, label in self.counter_labels.items():
            label.set_text(
                f'{titles[key]}: {getattr(summary, key)}'
            )

        processed = (
            summary.changed
            + summary.unchanged
            + summary.skipped
            + summary.errors
        )

        total = (
            summary.selected
            - summary.excluded
        )

        fraction = (
            processed / total
            if total > 0
            else 1.0
        )

        self.progress_bar.set_fraction(
            min(fraction, 1.0)
        )

        self.progress_bar.set_text(
            f'{processed} / {total}'
        )

    def update_progress(self, result, summary):
        """Обновляет текущую заметку и счётчики."""

        self.current_label.set_text(
            'Последняя обработанная заметка: '
            + str(result.record)
        )

        self.update_summary(summary)

    def finish(self, summary, interrupted=False):
        """Отображает окончательные результаты."""

        self.finished = True

        self.update_summary(summary)

        if interrupted:
            self.status_label.set_text(
                'Операция прервана.'
            )
        else:
            self.status_label.set_text(
                'Операция завершена.'
            )

        self.current_label.set_text(
            'Обработка заметок завершена.'
        )

        self.stop_button.set_label('Закрыть')
        self.stop_button.set_sensitive(True)

class ResultsWindow(Gtk.Window):
    """Окно результатов поиска по свойствам заметок."""

    def __init__(
            self,
            notebook,
            uistate,
            search_state,
            opener,
            on_add_tags,
            on_remove_broken_links,
            on_remove_tags,
        ):

        Gtk.Window.__init__(self)

        self.notebook = notebook
        self.uistate = uistate
        self.search_state = search_state
        self.opener = opener
        self.on_add_tags = on_add_tags
        self.on_remove_broken_links = on_remove_broken_links
        self.on_remove_tags = on_remove_tags

        self.set_title(
            'Результаты поиска — ' + notebook.name
        )

        self.uistate.setdefault(
            'results_window_size',
            (1100, 600),
        )

        self.set_default_size(
            *self.uistate['results_window_size']
        )

        self.connect(
            'delete-event',
            self.on_delete_event,
        )

        self.connect(
            'key-press-event',
            self.on_key_press,
        )

        # Модель данных.
        # Первые два поля — запись страницы и словарь свойств.
        # Остальные — отображаемые строки.
        model_types = [
            GObject.TYPE_PYOBJECT,
            GObject.TYPE_PYOBJECT,
        ]

        model_types.extend(
            [str] * len(RESULT_COLUMNS)
        )

        self.model = Gtk.ListStore(*model_types)

        # Таблица.
        self.treeview = Gtk.TreeView(
            model=self.model
        )

        # Разрешаем выделение нескольких строк.
        self.selection = self.treeview.get_selection()
        self.selection.set_mode(Gtk.SelectionMode.MULTIPLE)

        self.treeview.set_has_tooltip(True)

        self.treeview.connect(
            'query-tooltip',
            self.on_query_tooltip,
        )

        self.treeview.set_rules_hint(True)
        self.treeview.set_reorderable(False)

        self.treeview.connect(
            'row-activated',
            self.on_row_activated,
)

        for index, (key, title) in enumerate(
            RESULT_COLUMNS,
            start=2,
        ):

            renderer = Gtk.CellRendererText()

            column = Gtk.TreeViewColumn(title)

            column.pack_start(renderer, True)

            column.set_cell_data_func(
                renderer,
                self.on_cell_data,
                key,
            )

            self.model.set_sort_func(
                index,
                self.compare_rows,
                key,
            )

            column.set_sort_column_id(index)

            column.set_resizable(True)
            column.set_reorderable(True)
            column.set_sizing(
                Gtk.TreeViewColumnSizing.AUTOSIZE
            )

            self.treeview.append_column(column)

        scrolled = Gtk.ScrolledWindow()

        scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC,
            Gtk.PolicyType.AUTOMATIC,
        )

        scrolled.add(self.treeview)

        # Основная вертикальная компоновка.
        main_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
        )

        main_box.pack_start(
            scrolled,
            True,
            True,
            0,
        )

        # Нижняя панель.
        bottom_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=6,
        )

        bottom_box.set_margin_start(8)
        bottom_box.set_margin_end(8)
        bottom_box.set_margin_top(4)
        bottom_box.set_margin_bottom(8)

        self.selection_count_label = Gtk.Label()

        bottom_box.pack_start(
            self.selection_count_label,
            False,
            False,
            0,
        )

        # Меню операций.
        self.process_menu = Gtk.Menu()

        add_tags_item = Gtk.MenuItem(
            label='Добавить теги…'
        )

        add_tags_item.connect(
            'activate',
            self.on_add_tags_placeholder,
        )

        self.process_menu.append(add_tags_item)

        remove_broken_links_item = Gtk.MenuItem(
            label='Удалить висячие ссылки…'
        )
        remove_broken_links_item.connect(
            'activate',
            self.on_remove_broken_links_placeholder,
        )
        self.process_menu.append(remove_broken_links_item)

        remove_tags_item = Gtk.MenuItem(
            label='Удалить теги…'
        )
        remove_tags_item.connect(
            'activate',
            self.on_remove_tags_placeholder,
        )
        self.process_menu.append(remove_tags_item)

        self.process_menu.show_all()

        # Кнопка меню.
        process_button = Gtk.MenuButton()

        process_button.add(
            Gtk.Label(label='Обработать')
        )

        process_button.set_popup(self.process_menu)

        bottom_box.pack_end(
            process_button,
            False,
            False,
            0,
        )

        main_box.pack_start(
            bottom_box,
            False,
            False,
            0,
        )

        self.selection.connect(
            'changed',
            self.on_selection_changed,
        )

        self.add(main_box)

        self.update_selection_count()
        self.show_all()

    def compare_rows(self, model, iter1, iter2, key):

        properties1 = model.get_value(iter1, 1)
        properties2 = model.get_value(iter2, 1)

        value1 = properties1[key]
        value2 = properties2[key]

        # Определяем направление сортировки.
        sort_column, sort_order = model.get_sort_column_id()

        descending = (
            sort_order == Gtk.SortType.DESCENDING
        )

        # Специальные состояния.
        state_order = {
            PropertyState.VALUE: 0,
            PropertyState.ABSENT: 1,
            PropertyState.NOT_APPLICABLE: 2,
            PropertyState.ERROR: 3,
        }

        rank1 = state_order[value1.state]
        rank2 = state_order[value2.state]

        if rank1 != rank2:

            result = (rank1 > rank2) - (rank1 < rank2)

            # GTK самостоятельно меняет знак при DESCENDING.
            # Компенсируем это, чтобы состояния оставались в конце.
            if descending:
                result = -result

            return result

        # Для расположения корневые заметки всегда сверху.
        if key == 'location':

            root1 = (
                value1.state == PropertyState.VALUE
                and value1.value == 'КОРЕНЬ'
            )

            root2 = (
                value2.state == PropertyState.VALUE
                and value2.value == 'КОРЕНЬ'
            )

            if root1 != root2:
                result = -1 if root1 else 1

                if descending:
                    result = -result

                return result

        # Сравниваем обычные значения.
        if value1.state == PropertyState.VALUE:

            a = value1.value
            b = value2.value

            if isinstance(a, str):
                a = a.casefold()
                b = b.casefold()

            if a != b:
                return (a > b) - (a < b)

        # Дополнительная сортировка по полному пути.
        path1 = properties1['full_path'].value.casefold()
        path2 = properties2['full_path'].value.casefold()

        return (path1 > path2) - (path1 < path2)

    def on_row_activated(self, treeview, path, column):

        tree_iter = self.model.get_iter(path)

        record = self.model.get_value(tree_iter, 0)

        self.opener.open_page(record)

    def set_results(self, results):

        self.model.clear()

        for record, properties in results:

            row = [record, properties]

            for key, title in RESULT_COLUMNS:
                property_value = properties[key]

                row.append(
                    format_result_value(
                        property_value,
                        key,
                    )
                )

            self.model.append(row)

    def on_selection_changed(self, selection):

        self.update_selection_count()


    def update_selection_count(self):

        model, paths = self.selection.get_selected_rows()

        count = len(paths)

        self.selection_count_label.set_text(
            f'Выделено: {count}'
        )


    def on_add_tags_placeholder(self, menu_item):

        records = self.get_selected_records()

        if not records:
            return

        self.on_add_tags(records)

    def on_remove_broken_links_placeholder(self, menu_item):
        records = self.get_selected_records()
        if not records:
            return
        self.on_remove_broken_links(records)

    def on_remove_tags_placeholder(self, menu_item):
        records = self.get_selected_records()

        if not records:
            return

        self.on_remove_tags(records)

    def get_selected_records(self):
        """Возвращает PageIndexRecord выделенных строк."""

        model, paths = self.selection.get_selected_rows()

        records = []

        for path in paths:
            tree_iter = model.get_iter(path)
            record = model.get_value(tree_iter, 0)
            records.append(record)

        return records

    def on_key_press(self, window, event):

        # Ctrl+A — выделить все результаты.
        if (
            event.keyval == Gdk.KEY_a
            and event.state & Gdk.ModifierType.CONTROL_MASK
        ):
            self.selection.select_all()
            return True

        if event.keyval == Gdk.KEY_Escape:
            self.hide()
            return True

        return False

    def on_delete_event(self, window, event):

        self.save_window_state()
        self.hide()

        return True

    def save_window_state(self):

        self.uistate['results_window_size'] = (
            self.get_size()
        )

    def on_cell_data(self, column, cell, model, tree_iter, key):

        properties = model.get_value(tree_iter, 1)
        property_value = properties[key]

        cell.set_property(
            'text',
            format_result_value(property_value, key),
        )

        if (
            key == 'location'
            and property_value.state == PropertyState.VALUE
            and property_value.value == 'КОРЕНЬ'
        ):
            cell.set_property('foreground', '#3976A8')
            cell.set_property('foreground-set', True)

        elif property_value.state == PropertyState.ABSENT:
            cell.set_property('foreground', '#888888')
            cell.set_property('foreground-set', True)

        elif property_value.state == PropertyState.NOT_APPLICABLE:
            cell.set_property('foreground', '#3976A8')
            cell.set_property('foreground-set', True)

        elif property_value.state == PropertyState.ERROR:
            cell.set_property('foreground', '#CC3333')
            cell.set_property('foreground-set', True)

        else:
            cell.set_property('foreground-set', False)

    def on_query_tooltip(
        self,
        treeview,
        x,
        y,
        keyboard_mode,
        tooltip,
    ):

        result = treeview.get_path_at_pos(x, y)

        if result is None:
            return False

        path, column, cell_x, cell_y = result

        columns = treeview.get_columns()
        column_index = columns.index(column)

        if column_index >= len(RESULT_COLUMNS):
            return False

        key, title = RESULT_COLUMNS[column_index]

        tree_iter = self.model.get_iter(path)

        properties = self.model.get_value(tree_iter, 1)
        property_value = properties[key]

        if (
            property_value.state != PropertyState.ERROR
            or not property_value.error
        ):
            return False

        tooltip.set_text(
            f'{title}: {property_value.error}'
        )

        return True

class SearchWindow(Gtk.Window):
    """Окно редактора условий поиска."""

    def __init__(
            self,
            notebook,
            uistate,
            search_state,
            on_find_callback,
        ):

        Gtk.Window.__init__(self)

        self.notebook = notebook
        self.uistate = uistate
        self.search_state = search_state
        self.on_find_callback = on_find_callback

        self.set_title(
            'Поиск по свойствам заметок — ' + notebook.name
        )

        self.set_default_size(700, 500)

        self.uistate.setdefault(
            'search_window_size',
            (700, 500),
        )

        size = self.uistate['search_window_size']

        if size is not None:
            self.set_default_size(*size)

        self.connect('delete-event', self.on_delete_event)
        self.connect('key-press-event', self.on_key_press)

        main_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=8,
        )

        main_box.set_margin_top(10)
        main_box.set_margin_bottom(10)
        main_box.set_margin_start(10)
        main_box.set_margin_end(10)

        self.add(main_box)

        # Верхняя панель
        toolbar = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
        )

        main_box.pack_start(toolbar, False, False, 0)

        toolbar.pack_start(
            Gtk.Label(label='Условия объединяются:'),
            False,
            False,
            0,
        )

        self.logic_combo = Gtk.ComboBoxText()
        self.logic_combo.append('AND', 'И')
        self.logic_combo.append('OR', 'ИЛИ')
        self.logic_combo.set_active_id(
            self.search_state.conditions.operator
        )

        self.logic_combo.connect(
            'changed',
            self.on_logic_changed,
        )

        toolbar.pack_start(
            self.logic_combo,
            False,
            False,
            0,
        )

        self.include_intermediate_check = Gtk.CheckButton(
            label='Включать промежуточные страницы'
        )

        self.include_intermediate_check.set_active(
            self.search_state.include_intermediate_pages
        )

        self.include_intermediate_check.connect(
            'toggled',
            self.on_include_intermediate_toggled,
        )

        toolbar.pack_start(
            self.include_intermediate_check,
            False,
            False,
            0,
        )

        add_condition_button = Gtk.Button(
            label='Добавить условие'
        )

        add_condition_button.connect(
            'clicked',
            self.on_add_condition,
        )

        toolbar.pack_start(
            add_condition_button,
            False,
            False,
            0,
        )

        # Группы подключим следующим этапом.
        add_group_button = Gtk.Button(
            label='Добавить группу'
        )
        add_group_button.set_sensitive(False)

        toolbar.pack_start(
            add_group_button,
            False,
            False,
            0,
        )

        main_box.pack_start(
            Gtk.Separator(
                orientation=Gtk.Orientation.HORIZONTAL
            ),
            False,
            False,
            0,
        )

        # Центральная область
        self.conditions_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
        )

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC,
            Gtk.PolicyType.AUTOMATIC,
        )
        scrolled.add(self.conditions_box)

        main_box.pack_start(
            scrolled,
            True,
            True,
            0,
        )

        self.empty_label = Gtk.Label(
            label='Условия поиска пока не добавлены'
        )
        self.empty_label.set_margin_top(20)

        self.conditions_box.pack_start(
            self.empty_label,
            False,
            False,
            0,
        )

        # Нижняя панель
        main_box.pack_start(
            Gtk.Separator(
                orientation=Gtk.Orientation.HORIZONTAL
            ),
            False,
            False,
            0,
        )

        bottom_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
        )

        main_box.pack_start(
            bottom_box,
            False,
            False,
            0,
        )

        self.find_button = Gtk.Button(label='Найти')
        self.find_button.connect(
            'clicked',
            self.on_find_callback,
        )
        self.find_button.set_sensitive(False)

        bottom_box.pack_start(
            self.find_button,
            False,
            False,
            0,
        )

        close_button = Gtk.Button(label='Закрыть')
        close_button.connect(
            'clicked',
            lambda button: self.hide(),
        )

        bottom_box.pack_end(
            close_button,
            False,
            False,
            0,
        )

        self.show_all()
        self.update_intermediate_check()

    def on_logic_changed(self, combo):

        operator = combo.get_active_id()

        if operator is not None:
            self.search_state.conditions.operator = operator

    def on_include_intermediate_toggled(self, button):

        self.search_state.include_intermediate_pages = (
            button.get_active()
        )

    def has_journal_date_condition(self, group):

        for item in group.children:

            if isinstance(item, Condition):

                if item.property_key == 'journal_date':
                    return True

            elif isinstance(item, ConditionGroup):

                if self.has_journal_date_condition(item):
                    return True

        return False

    def update_intermediate_check(self):

        self.include_intermediate_check.set_sensitive(
            self.has_journal_date_condition(
                self.search_state.conditions
            )
        )

    def on_conditions_changed(self):

        self.update_find_button()
        self.update_intermediate_check()

    def update_find_button(self):

        rows = [
            child
            for child in self.conditions_box.get_children()
            if isinstance(child, ConditionRow)
        ]

        valid = (
            bool(rows)
            and all(row.is_valid() for row in rows)
        )

        self.find_button.set_sensitive(valid)

    def on_add_condition(self, button):

        self.empty_label.hide()

        row = ConditionRow(
            self.search_state.conditions,
            self.on_remove_condition,
            self.on_conditions_changed,
            self.notebook,
        )

        self.search_state.conditions.add(row.condition)

        self.conditions_box.pack_start(
            row,
            False,
            False,
            4,
        )

        row.show_all()
        row.update_value_fields()
        self.on_conditions_changed()

    def on_remove_condition(self, row):

        self.conditions_box.remove(row)

        if not self.search_state.conditions.children:
            self.empty_label.show()

        self.on_conditions_changed()

    def on_delete_event(self, window, event):

        self.save_window_state()
        self.hide()

        return True

    def save_window_state(self):

        width, height = self.get_size()

        self.uistate['search_window_size'] = (
            width,
            height,
        )

    def on_key_press(self, window, event):

        if event.keyval == Gdk.KEY_Escape:
            self.hide()
            return True

        return False
