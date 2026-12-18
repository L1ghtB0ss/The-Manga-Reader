from datetime import datetime

from PySide6.QtWidgets import QFileDialog, QMessageBox

from .backups import (
    create_backup_archive,
    restore_backup_archive,
    get_backup_directories,
)
from pathlib import Path

from ..version import APP_VERSION

from PySide6.QtCore import (
    Qt, Signal, QUrl, Property,
    QPropertyAnimation, QEasingCurve,
    QPointF, QRectF
)

from PySide6.QtGui import (
    QDesktopServices,
    QPainter,
    QPen,
    QColor,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QWidget,
    QFrame,
    QLabel,
    QPushButton,
    QComboBox,
    QCheckBox,
    QVBoxLayout,
    QHBoxLayout,
    QStackedWidget,
    QScrollArea,
    QKeySequenceEdit,
)

class AnimatedCheckBox(QCheckBox):

    def __init__(
        self,
        checked=False,
        theme="dark",
        accent="blue",
        parent=None
    ):
        super().__init__(parent)

        self.progress = 1.0 if checked else 0.0
        self.setChecked(checked)

        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)

        # Colores
        palettes = {
            "blue": {
                "dark": "#66c0f4",
                "oled": "#66c0f4",
                "light": "#247db5",
            },
            "green": {
                "dark": "#65ff9b",
                "oled": "#65ff9b",
                "light": "#16834b",
            },
            "purple": {
                "dark": "#b69cff",
                "oled": "#b69cff",
                "light": "#7650c7",
            },
        }

        self.theme = theme if theme in ("dark", "oled", "light") else "dark"

        self.accent_color = QColor(
            palettes.get(accent, palettes["blue"])[self.theme]
        )

        self.background_color = QColor({
            "dark": "#101319",
            "oled": "#050505",
            "light": "#ffffff",
        }[self.theme])

        self.border_color = QColor({
            "dark": "#596273",
            "oled": "#606060",
            "light": "#aeb7c3",
        }[self.theme])

        # Animación
        self.animation = QPropertyAnimation(
            self,
            b"checkProgress",
            self
        )

        self.animation.setDuration(200)

        self.toggled.connect(self.animate_check)

    # La casilla se dibuja manualmente; por eso hacemos que toda su
    # superficie visible responda al clic, incluido el borde derecho.
    def hitButton(self, pos):
        return self.rect().contains(pos)

    # Propiedad animable
    def get_progress(self):
        return self.progress

    def set_progress(self, value):
        self.progress = float(value)
        self.update()

    checkProgress = Property(
        float,
        get_progress,
        set_progress
    )

    # Animación en ambos sentidos
    def animate_check(self, checked):
        self.animation.stop()

        self.animation.setStartValue(self.progress)
        self.animation.setEndValue(1.0 if checked else 0.0)

        self.animation.setEasingCurve(
            QEasingCurve.OutCubic
            if checked
            else QEasingCurve.InCubic
        )

        self.animation.start()

    # Mezclar colores progresivamente
    @staticmethod
    def mix_color(first, second, amount):
        return QColor(
            round(first.red() + (second.red() - first.red()) * amount),
            round(first.green() + (second.green() - first.green()) * amount),
            round(first.blue() + (second.blue() - first.blue()) * amount),
        )

    # Dibujar casilla y palomita
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        progress = max(0.0, min(1.0, self.progress))

        background = self.mix_color(
            self.background_color,
            self.accent_color,
            progress
        )

        border = self.mix_color(
            self.border_color,
            self.accent_color,
            progress
        )

        rect = QRectF(4, 4, 18, 18)

        painter.setBrush(background)
        painter.setPen(QPen(border, 1.5))
        painter.drawRoundedRect(rect, 4, 4)

        # Palomita animada
        if progress > 0:
            painter.setPen(
                QPen(
                    QColor("#ffffff"),
                    2.2,
                    Qt.SolidLine,
                    Qt.RoundCap,
                    Qt.RoundJoin
                )
            )

            p1 = QPointF(8, 13)
            p2 = QPointF(11, 16)
            p3 = QPointF(18, 8)

            length1 = 4.2426
            length2 = 10.6301
            distance = progress * (length1 + length2)

            if distance <= length1:
                ratio = distance / length1

                current = QPointF(
                    p1.x() + (p2.x() - p1.x()) * ratio,
                    p1.y() + (p2.y() - p1.y()) * ratio
                )

                painter.drawLine(p1, current)

            else:
                painter.drawLine(p1, p2)

                ratio = min(
                    1.0,
                    (distance - length1) / length2
                )

                current = QPointF(
                    p2.x() + (p3.x() - p2.x()) * ratio,
                    p2.y() + (p3.y() - p2.y()) * ratio
                )

                painter.drawLine(p2, current)

        painter.end()

class StyledComboBox(QComboBox):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.arrow_color = QColor("#66c0f4")

    def set_arrow_color(self, color):
        self.arrow_color = QColor(color)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        color = QColor(self.arrow_color)

        if not self.isEnabled():
            color.setAlpha(100)

        painter.setPen(
            QPen(
                color,
                2,
                Qt.SolidLine,
                Qt.RoundCap,
                Qt.RoundJoin
            )
        )

        x = self.width() - 17
        y = self.height() / 2

        # Flecha en forma de V
        painter.drawLine(
            int(x - 4), int(y - 2),
            int(x), int(y + 2)
        )

        painter.drawLine(
            int(x), int(y + 2),
            int(x + 4), int(y - 2)
        )

        painter.end()

class SettingsPage(QWidget):

    setting_changed = Signal(str, object)
    category_changed = Signal(int)
    backup_restored = Signal()
    check_updates_requested = Signal()

    def __init__(
        self,
        settings,
        data_dir,
        db_path,
        parent=None,
        initial_category=0
    ):
        super().__init__(parent)

        self.settings = settings
        self.data_dir = Path(data_dir)
        self.db_path = Path(db_path)

        self.current_category = 0

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)

        # Navegación
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(185)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(10, 14, 10, 14)
        sidebar_layout.setSpacing(7)

        sidebar_title = QLabel("PREFERENCIAS")
        sidebar_title.setObjectName("Muted")
        sidebar_title.setStyleSheet(
            "font-size: 9pt; font-weight: 750; padding: 8px;"
        )

        sidebar_layout.addWidget(sidebar_title)

        self.stack = QStackedWidget()
        self.nav_buttons = []

        categories = [
            ("🌐  General", self.build_general_page),
            ("📖  Lectura", self.build_reading_page),
            ("📚  Biblioteca", self.build_library_page),
            ("🎨  Apariencia", self.build_appearance_page),
            ("⚡  Rendimiento", self.build_performance_page),
            ("💾  Almacenamiento", self.build_storage_page),
            ("ℹ️  Información", self.build_information_page),
        ]

        for index, (name, builder) in enumerate(categories):

            button = QPushButton(name)
            button.setObjectName("NavButton")
            button.setCursor(Qt.PointingHandCursor)

            button.clicked.connect(
                lambda checked=False, i=index:
                self.select_category(i)
            )

            sidebar_layout.addWidget(button)
            self.nav_buttons.append(button)

            self.stack.addWidget(builder())

        sidebar_layout.addStretch()

        root.addWidget(sidebar)
        root.addWidget(self.stack, 1)

        self.select_category(initial_category)

    def showEvent(self, event):
        """Actualiza selectores desde QSettings al volver a esta pantalla."""
        super().showEvent(event)

        for combo in self.findChildren(StyledComboBox):
            key = combo.property("setting_key")
            if not key:
                continue

            default = combo.property("setting_default")
            stored_value = self.settings.value(key, default)
            selected_index = combo.findData(stored_value)

            if selected_index < 0:
                selected_index = combo.findData(str(stored_value))

            if selected_index >= 0:
                combo.blockSignals(True)
                combo.setCurrentIndex(selected_index)
                combo.blockSignals(False)

    def set_update_status(self, text, checking=False):
        """Refresh the updater message and prevent duplicate manual checks."""
        if hasattr(self, "update_status_label"):
            self.update_status_label.setText(str(text))
        if hasattr(self, "update_check_button"):
            self.update_check_button.setEnabled(not bool(checking))

    # ----------------------------------------------
    # NAVEGACIÓN
    # ----------------------------------------------

    def select_category(self, index):

        try:
            index = int(index)
        except (TypeError, ValueError):
            index = 0

        if not self.nav_buttons:
            return

        if index < 0 or index >= len(self.nav_buttons):
            index = 0

        self.current_category = index
        self.stack.setCurrentIndex(index)

        for i, button in enumerate(self.nav_buttons):

            active = i == index

            button.setProperty("active", active)
            button.style().unpolish(button)
            button.style().polish(button)

        self.category_changed.emit(index)

    # ----------------------------------------------
    # CONSTRUCCIÓN DE PÁGINAS
    # ----------------------------------------------

    def create_page(self, title, description):

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        scroll.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }
        """)

        scroll.viewport().setStyleSheet(
            "background: transparent;"
        )

        content = QWidget()
        content.setStyleSheet(
            "background: transparent;"
        )

        layout = QVBoxLayout(content)
        layout.setContentsMargins(5, 5, 12, 12)
        layout.setSpacing(13)

        heading = QLabel(title)
        heading.setObjectName("PageTitle")

        explanation = QLabel(description)
        explanation.setObjectName("Muted")
        explanation.setWordWrap(True)

        layout.addWidget(heading)
        layout.addWidget(explanation)
        layout.addSpacing(5)

        scroll.setWidget(content)

        return scroll, layout

    # ----------------------------------------------
    # ESTILO DE SELECTORES SEGÚN EL TEMA
    # ----------------------------------------------


    def style_combo(self, combo):

        theme = str(
            self.settings.value("appearance/theme", "dark")
        ).lower()

        accent = str(
            self.settings.value("appearance/accent", "blue")
        ).lower()

        palettes = {
            "blue": {
                "dark": "#66c0f4",
                "oled": "#66c0f4",
                "light": "#247db5",
            },
            "green": {
                "dark": "#65ff9b",
                "oled": "#65ff9b",
                "light": "#16834b",
            },
            "purple": {
                "dark": "#b69cff",
                "oled": "#b69cff",
                "light": "#7650c7",
            },
        }

        if theme == "light":
            background = "#ffffff"
            text = "#202735"
            border = "#cbd2dc"
            selection = "#dce4ef"

        elif theme == "oled":
            background = "#090909"
            text = "#ffffff"
            border = "#292929"
            selection = "#303030"

        else:
            background = "#202630"
            text = "#ffffff"
            border = "#343d4b"
            selection = "#354457"

        arrow_color = palettes.get(
            accent,
            palettes["blue"]
        ).get(theme, "#66c0f4")

        combo.set_arrow_color(arrow_color)

        combo.setStyleSheet(f"""
            QComboBox#SettingCombo {{
                background-color: {background};
                color: {text};
                border: 1px solid {border};
                border-radius: 7px;
                padding: 8px 12px;
                padding-right: 32px;
                min-height: 20px;
            }}

            QComboBox#SettingCombo:hover,
            QComboBox#SettingCombo:focus {{
                border: 1px solid {arrow_color};
            }}

            QComboBox::drop-down {{
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 30px;
                border: none;
                background: transparent;
            }}

            QComboBox::down-arrow {{
                image: none;
                width: 0px;
                height: 0px;
            }}

            QComboBox QAbstractItemView {{
                background-color: {background};
                color: {text};
                border: 1px solid {border};
                selection-background-color: {selection};
                selection-color: {text};
                outline: none;
                padding: 4px;
            }}

            QComboBox QAbstractItemView::item {{
                min-height: 26px;
                padding: 4px 8px;
            }}
        """)

    # ----------------------------------------------
    # TARJETA DE OPCIÓN
    # ----------------------------------------------

    def add_combo(
        self,
        layout,
        title,
        description,
        key,
        options,
        default
    ):

        card = QFrame()
        card.setObjectName("MangaCard")

        row = QHBoxLayout(card)
        row.setContentsMargins(16, 13, 16, 13)
        row.setSpacing(15)

        text_column = QVBoxLayout()
        text_column.setSpacing(4)

        heading = QLabel(title)
        heading.setObjectName("CardTitle")

        explanation = QLabel(description)
        explanation.setObjectName("Muted")
        explanation.setWordWrap(True)

        text_column.addWidget(heading)
        text_column.addWidget(explanation)

        # Selector
        combo = StyledComboBox()
        combo.setObjectName("SettingCombo")
        combo.setMinimumWidth(190)
        combo.setProperty("setting_key", key)
        combo.setProperty("setting_default", default)

        self.style_combo(combo)

        for label, value in options:
            combo.addItem(label, value)

        stored_value = self.settings.value(key, default)

        selected_index = combo.findData(stored_value)

        if selected_index < 0:
            selected_index = combo.findData(
                str(stored_value)
            )

        if selected_index >= 0:
            combo.setCurrentIndex(selected_index)

        combo.currentIndexChanged.connect(
            lambda index, setting_key=key, control=combo:
            self.save_combo(setting_key, control)
        )

        row.addLayout(text_column, 1)
        row.addWidget(combo)

        layout.addWidget(card)

    # ----------------------------------------------
    # CASILLAS DE VERIFICACIÓN
    # ----------------------------------------------

    def add_checkbox(
        self,
        layout,
        title,
        description,
        key,
        default=False
    ):

        card = QFrame()
        card.setObjectName("MangaCard")

        row = QHBoxLayout(card)
        row.setContentsMargins(16, 13, 16, 13)
        row.setSpacing(12)

        text_column = QVBoxLayout()
        text_column.setSpacing(4)

        heading = QLabel(title)
        heading.setObjectName("CardTitle")

        explanation = QLabel(description)
        explanation.setObjectName("Muted")
        explanation.setWordWrap(True)

        text_column.addWidget(heading)
        text_column.addWidget(explanation)

        theme = str(
            self.settings.value("appearance/theme", "dark")
        ).lower()

        accent = str(
            self.settings.value("appearance/accent", "blue")
        ).lower()

        checked = self.settings.value(
            key,
            default,
            type=bool
        )

        checkbox = AnimatedCheckBox(
            checked=checked,
            theme=theme,
            accent=accent
        )

        checkbox.toggled.connect(
            lambda checked, setting_key=key:
            self.save_checkbox(setting_key, checked)
        )

        row.addLayout(text_column, 1)
        row.addWidget(checkbox)

        layout.addWidget(card)

    # ----------------------------------------------
    # GUARDAR PREFERENCIAS
    # ----------------------------------------------

    def save_combo(self, key, combo):

        value = combo.currentData()

        self.settings.setValue(key, value)
        self.setting_changed.emit(key, value)

    def save_checkbox(self, key, checked):

        self.settings.setValue(key, bool(checked))
        self.setting_changed.emit(key, bool(checked))

    def add_shortcut(
        self,
        layout,
        title,
        description,
        key,
        default
    ):
        """Fila compacta para editar un atajo dentro de un único grupo."""

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(4, 3, 4, 3)
        row_layout.setSpacing(8)

        heading = QLabel(title)
        heading.setObjectName("CardTitle")
        heading.setMinimumWidth(145)
        heading.setToolTip(description)

        stored = str(self.settings.value(key, default) or "")
        editor = QKeySequenceEdit()
        editor.setObjectName("SettingShortcut")
        editor.setFixedWidth(145)
        editor.setMaximumHeight(30)
        editor.setKeySequence(
            QKeySequence.fromString(
                stored,
                QKeySequence.SequenceFormat.PortableText
            )
        )
        editor.setToolTip(
            f"{description} Haz clic y pulsa la combinación deseada."
        )
        editor.editingFinished.connect(
            lambda setting_key=key, control=editor:
            self.save_shortcut(setting_key, control)
        )

        reset_button = QPushButton("↺")
        reset_button.setObjectName("SecondaryButton")
        reset_button.setFixedSize(30, 28)
        reset_button.setToolTip("Restaurar atajo predeterminado")
        reset_button.clicked.connect(
            lambda checked=False, setting_key=key,
                   control=editor, default_value=default:
            self.reset_shortcut(
                setting_key,
                control,
                default_value
            )
        )

        row_layout.addWidget(heading, 1)
        row_layout.addWidget(editor)
        row_layout.addWidget(reset_button)
        layout.addWidget(row)

    def save_shortcut(self, key, editor):
        sequence = editor.keySequence().toString(
            QKeySequence.SequenceFormat.PortableText
        )

        # Evita guardar combinaciones ya asignadas a otra acción.
        shortcut_keys = {
            "reading/shortcuts/next_page": "Space",
            "reading/shortcuts/previous_page": "Backspace",
            "reading/shortcuts/zoom_in": "Ctrl+Up",
            "reading/shortcuts/zoom_out": "Ctrl+Down",
            "reading/shortcuts/zoom_reset": "Ctrl+0",
        }

        if sequence:
            reserved_values = (
                "Left", "Right", "PageUp", "PageDown",
                "Home", "End", "Escape"
            )
            reserved_sequences = {
                QKeySequence(value).toString(
                    QKeySequence.SequenceFormat.PortableText
                ).casefold()
                for value in reserved_values
            }

            duplicate = sequence.casefold() in reserved_sequences

            for other_key, other_default in shortcut_keys.items():
                if other_key == key:
                    continue

                other_sequence = str(
                    self.settings.value(other_key, other_default) or ""
                ).strip()

                normalized_other = QKeySequence.fromString(
                    other_sequence,
                    QKeySequence.SequenceFormat.PortableText
                ).toString(
                    QKeySequence.SequenceFormat.PortableText
                ).casefold()

                if normalized_other and normalized_other == sequence.casefold():
                    duplicate = True
                    break

            if duplicate:
                QMessageBox.warning(
                    self,
                    "Atajo no disponible",
                    "Esa combinación ya está reservada para otra acción "
                    "o está asignada a otro atajo. Elige una combinación "
                    "diferente."
                )
                previous = str(
                    self.settings.value(key, shortcut_keys[key]) or ""
                )
                editor.setKeySequence(
                    QKeySequence.fromString(
                        previous,
                        QKeySequence.SequenceFormat.PortableText
                    )
                )
                return

        self.settings.setValue(key, sequence)
        self.setting_changed.emit(key, sequence)
        self.refresh_keyboard_shortcut_help()

    def reset_shortcut(self, key, editor, default):
        editor.setKeySequence(QKeySequence(default))
        self.save_shortcut(key, editor)

    def get_keyboard_shortcut_help(self):
        """Genera una ayuda breve con las combinaciones actualmente guardadas."""

        shortcuts = [
            ("reading/shortcuts/next_page", "Space", "siguiente página"),
            ("reading/shortcuts/previous_page", "Backspace", "página anterior"),
            ("reading/shortcuts/zoom_in", "Ctrl+Up", "acercar zoom"),
            ("reading/shortcuts/zoom_out", "Ctrl+Down", "alejar zoom"),
            ("reading/shortcuts/zoom_reset", "Ctrl+0", "restablecer zoom"),
        ]

        descriptions = []
        for key, default, action in shortcuts:
            stored = str(self.settings.value(key, default) or "").strip()
            if stored:
                sequence = QKeySequence.fromString(
                    stored,
                    QKeySequence.SequenceFormat.PortableText
                ).toString(QKeySequence.SequenceFormat.NativeText)
            else:
                sequence = "Sin asignar"
            descriptions.append(f"{sequence}: {action}")

        return (
            "Atajos configurados: " + " · ".join(descriptions) + "\n"
            "También funcionan: ← / → para navegar según RTL o LTR; "
            "RePág / AvPág para anterior / siguiente; Inicio / Fin para "
            "primera / última página; Esc para volver al tomo; "
            "Ctrl + rueda del ratón para acercar o alejar."
        )

    def refresh_keyboard_shortcut_help(self):
        if hasattr(self, "shortcut_help_label"):
            self.shortcut_help_label.setText(
                self.get_keyboard_shortcut_help()
            )

    # ----------------------------------------------
    # GENERAL
    # ----------------------------------------------

    def build_general_page(self):
        page, layout = self.create_page(
            "General",
            "Controla las preferencias generales de la aplicación, incluido el idioma de la interfaz."
        )

        self.add_combo(
            layout,
            "Idioma de la interfaz",
            "Selecciona el idioma de los menús, botones y mensajes de la aplicación.",
            "language",
            [
                ("Español", "es"),
                ("English", "en"),
            ],
            "es"
        )

        layout.addStretch()
        return page

    # ----------------------------------------------
    # LECTURA
    # ----------------------------------------------

    def build_reading_page(self):

        page, layout = self.create_page(
            "Lectura",
            "Personaliza la forma en la que se muestran "
            "las páginas de tus mangas."
        )

        direction_hint = QLabel(
            "La dirección de lectura (RTL/LTR) se cambia desde el botón "
            "de dirección dentro del lector."
        )
        direction_hint.setObjectName("Muted")
        direction_hint.setWordWrap(True)
        layout.addWidget(direction_hint)

        self.add_combo(
            layout,
            "Ajuste de página",
            "Controla el tamaño de las páginas en el lector.",
            "reading/page_fit",
            [
                ("Ajustar a pantalla", "screen"),
                ("Ajustar al ancho", "width"),
                ("Tamaño original", "original"),
            ],
            "screen"
        )

        self.add_combo(
            layout,
            "Fondo del lector",
            "Selecciona el color que rodea las páginas.",
            "reading/background",
            [
                ("Oscuro", "dark"),
                ("Negro OLED", "oled"),
                ("Claro", "light"),
            ],
            "dark"
        )

        self.add_checkbox(
            layout,
            "Utilizar toda la ventana",
            "Oculta la barra superior y la barra lateral "
            "al abrir un tomo.",
            "reader/full_window",
            False
        )

        # Ayuda visible para que las combinaciones y funciones sean fáciles de consultar.
        self.shortcut_help_label = QLabel(
            self.get_keyboard_shortcut_help()
        )
        self.shortcut_help_label.setObjectName("Muted")
        self.shortcut_help_label.setWordWrap(True)
        layout.addWidget(self.shortcut_help_label)

        # Los editores permanecen plegados para no saturar la pantalla.
        shortcuts_toggle = QPushButton("›  Personalizar atajos")
        shortcuts_toggle.setObjectName("NavButton")
        shortcuts_toggle.setCheckable(True)
        shortcuts_toggle.setChecked(False)
        shortcuts_toggle.setCursor(Qt.PointingHandCursor)
        shortcuts_toggle.setToolTip(
            "Mostrar u ocultar la personalización de atajos."
        )
        layout.addWidget(shortcuts_toggle)

        shortcuts_content = QFrame()
        shortcuts_content.setObjectName("MangaCard")
        shortcuts_content_layout = QVBoxLayout(shortcuts_content)
        shortcuts_content_layout.setContentsMargins(10, 7, 10, 7)
        shortcuts_content_layout.setSpacing(3)
        shortcuts_content.setVisible(False)

        shortcuts_description = QLabel(
            "Selecciona un campo y pulsa la combinación deseada. "
            "Usa ↺ para recuperar el atajo predeterminado."
        )
        shortcuts_description.setObjectName("Muted")
        shortcuts_description.setWordWrap(True)
        shortcuts_content_layout.addWidget(shortcuts_description)

        self.add_shortcut(
            shortcuts_content_layout,
            "Siguiente página",
            "Avanza una página o un par de páginas.",
            "reading/shortcuts/next_page",
            "Space"
        )

        self.add_shortcut(
            shortcuts_content_layout,
            "Página anterior",
            "Retrocede una página o un par de páginas.",
            "reading/shortcuts/previous_page",
            "Backspace"
        )

        self.add_shortcut(
            shortcuts_content_layout,
            "Acercar zoom",
            "Aumenta la ampliación del contenido.",
            "reading/shortcuts/zoom_in",
            "Ctrl+Up"
        )

        self.add_shortcut(
            shortcuts_content_layout,
            "Alejar zoom",
            "Reduce la ampliación del contenido.",
            "reading/shortcuts/zoom_out",
            "Ctrl+Down"
        )

        self.add_shortcut(
            shortcuts_content_layout,
            "Restablecer zoom",
            "Regresa al zoom del 100 %.",
            "reading/shortcuts/zoom_reset",
            "Ctrl+0"
        )

        layout.addWidget(shortcuts_content)
        def toggle_shortcuts_section(expanded):
            shortcuts_content.setVisible(expanded)
            shortcuts_toggle.setText(
                "⌄  Personalizar atajos"
                if expanded
                else "›  Personalizar atajos"
            )

        shortcuts_toggle.toggled.connect(toggle_shortcuts_section)

        layout.addStretch()
        return page

    # ----------------------------------------------
    # BIBLIOTECA
    # ----------------------------------------------

    def build_library_page(self):

        page, layout = self.create_page(
            "Biblioteca",
            "Personaliza la organización y presentación "
            "de tus mangas."
        )

        self.add_combo(
            layout,
            "Ordenar mangas por",
            "Elige el criterio utilizado en la biblioteca.",
            "library/sort",
            [
                ("Título", "title"),
                ("Autor", "author"),
                ("Fecha de incorporación", "created_at"),
                ("Progreso de lectura", "progress"),
            ],
            "title"
        )

        self.add_combo(
            layout,
            "Orden",
            "Orden ascendente o descendente.",
            "library/descending",
            [
                ("Ascendente", False),
                ("Descendente", True),
            ],
            False
        )

        self.add_combo(
            layout,
            "Tamaño de tarjetas",
            "Modifica el tamaño de las tarjetas de manga.",
            "library/card_size",
            [
                ("Compacto", "small"),
                ("Normal", "medium"),
                ("Grande", "large"),
            ],
            "medium"
        )

        self.add_combo(
            layout,
            "Columnas de la biblioteca",
            "Cantidad de tarjetas que se muestran por fila.",
            "library/columns",
            [
                ("3 columnas", 3),
                ("4 columnas", 4),
                ("5 columnas", 5),
                ("6 columnas", 6),
            ],
            5
        )

        layout.addStretch()
        return page

    # ----------------------------------------------
    # APARIENCIA
    # ----------------------------------------------

    def build_appearance_page(self):

        page, layout = self.create_page(
            "Apariencia",
            "Personaliza los colores y la presentación "
            "visual de The Manga Reader."
        )

        self.add_combo(
            layout,
            "Tema",
            "Selecciona el aspecto general de la aplicación.",
            "appearance/theme",
            [
                ("Oscuro", "dark"),
                ("Negro OLED", "oled"),
                ("Claro", "light"),
            ],
            "dark"
        )

        self.add_combo(
            layout,
            "Color de acento",
            "Color utilizado en botones y elementos destacados.",
            "appearance/accent",
            [
                ("Azul", "blue"),
                ("Verde", "green"),
                ("Morado", "purple"),
            ],
            "blue"
        )

        self.add_combo(
            layout,
            "Fuente de la interfaz",
            "Elige la tipografía general de la aplicación.",
            "appearance/font",
            [
                ("Segoe UI", "Segoe UI"),
                ("Bahnschrift", "Bahnschrift"),
                ("Arial", "Arial"),
            ],
            "Segoe UI"
        )

        self.add_combo(
            layout,
            "Desenfoque de portadas",
            "Intensidad del fondo difuminado en las fichas.",
            "appearance/cover_blur",
            [
                ("Desactivado", 0),
                ("Suave", 8),
                ("Normal", 16),
                ("Intenso", 24),
            ],
            16
        )

        layout.addStretch()
        return page

    # ----------------------------------------------
    # RENDIMIENTO
    # ----------------------------------------------

    def build_performance_page(self):

        page, layout = self.create_page(
            "Rendimiento",
            "Controla la cantidad de elementos que se cargan "
            "y la calidad de las imágenes."
        )

        self.add_combo(
            layout,
            "Tomos por carga",
            "Cantidad de tomos que se muestran inicialmente "
            "y en cada carga adicional.",
            "performance/batch_size",
            [
                ("10 tomos", 10),
                ("15 tomos", 15),
                ("25 tomos", 25),
                ("50 tomos", 50),
            ],
            15
        )

        self.add_checkbox(
            layout,
            "Caché de portadas",
            "Conserva miniaturas procesadas en memoria "
            "para acelerar su visualización.",
            "performance/cache_enabled",
            True
        )

        self.add_combo(
            layout,
            "Calidad de miniaturas",
            "La calidad alta suaviza las imágenes; "
            "la rápida reduce el trabajo de escalado.",
            "performance/thumbnail_quality",
            [
                ("Alta calidad", "smooth"),
                ("Mayor rendimiento", "fast"),
            ],
            "smooth"
        )

        self.add_combo(
            layout,
            "Calidad de renderizado PDF",
            "Elige entre mayor detalle o menor tiempo de carga. "
            "Solo afecta archivos PDF.",
            "performance/pdf_render_quality",
            [
                ("Alta calidad (más lento)", "high"),
                ("Mayor velocidad (menos detalle)", "fast"),
            ],
            "high"
        )

        # Advertencia visible para que la persona conozca las
        # consecuencias de reducir la resolución de los PDF.
        warning_card = QFrame()
        warning_card.setObjectName("MangaCard")

        warning_layout = QVBoxLayout(warning_card)
        warning_layout.setContentsMargins(16, 13, 16, 13)
        warning_layout.setSpacing(5)

        warning_title = QLabel("⚠️ Advertencia sobre la calidad PDF")
        warning_title.setObjectName("CardTitle")

        warning_text = QLabel(
            "Alta calidad renderiza las páginas a una resolución mínima "
            "de 150 DPI cuando se ajustan a pantalla o al ancho. Esto mejora "
            "la definición de textos y trazos, pero puede aumentar el tiempo "
            "de carga y el uso de memoria.\n\n"
            "Mayor velocidad renderiza solo la resolución necesaria para "
            "el tamaño visible. Las páginas pueden verse menos nítidas, "
            "especialmente al ampliar con zoom.\n\n"
            "Esta opción no modifica archivos CBZ o CBR. En el modo "
            "«Tamaño original» ambas opciones conservan el mismo tamaño "
            "aparente, pero el modo rápido puede verse menos definido."
        )
        warning_text.setObjectName("Muted")
        warning_text.setWordWrap(True)

        warning_layout.addWidget(warning_title)
        warning_layout.addWidget(warning_text)
        layout.addWidget(warning_card)

        layout.addStretch()
        return page

    # ----------------------------------------------
    # DATOS Y ALMACENAMIENTO
    # ----------------------------------------------

    def build_storage_page(self):

        page, layout = self.create_page(
            "Datos y almacenamiento",
            "Consulta dónde se guardan tus datos y protégelos mediante "
            "copias de seguridad."
        )

        # ------------------------------------------
        # UBICACIONES
        # ------------------------------------------

        card = QFrame()
        card.setObjectName("MangaCard")

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 15, 16, 15)
        card_layout.setSpacing(10)

        heading = QLabel("Ubicaciones")
        heading.setObjectName("CardTitle")

        data_label = QLabel(
            f"Carpeta de datos:\n{self.data_dir}"
        )
        data_label.setObjectName("Muted")
        data_label.setWordWrap(True)
        data_label.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )

        database_label = QLabel(
            f"Base de datos:\n{self.db_path}"
        )
        database_label.setObjectName("Muted")
        database_label.setWordWrap(True)
        database_label.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )

        open_data = QPushButton("Abrir carpeta de datos")
        open_data.setObjectName("SecondaryButton")
        open_data.clicked.connect(
            lambda: self.open_folder(self.data_dir)
        )

        open_database = QPushButton(
            "Abrir ubicación de la base de datos"
        )
        open_database.setObjectName("SecondaryButton")
        open_database.clicked.connect(
            lambda: self.open_folder(self.db_path.parent)
        )

        card_layout.addWidget(heading)
        card_layout.addWidget(data_label)
        card_layout.addWidget(database_label)
        card_layout.addWidget(open_data)
        card_layout.addWidget(open_database)

        layout.addWidget(card)

        # ------------------------------------------
        # COPIAS DE SEGURIDAD
        # ------------------------------------------

        backup_card = QFrame()
        backup_card.setObjectName("MangaCard")

        backup_layout = QVBoxLayout(backup_card)
        backup_layout.setContentsMargins(16, 15, 16, 15)
        backup_layout.setSpacing(10)

        backup_heading = QLabel("Copias de seguridad")
        backup_heading.setObjectName("CardTitle")

        backup_description = QLabel(
            "Guarda o restaura tu biblioteca, los registros de "
            "lectura y las portadas administradas por la aplicación."
        )
        backup_description.setObjectName("Muted")
        backup_description.setWordWrap(True)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)

        create_button = QPushButton(
            "＋ Crear respaldo"
        )
        create_button.setObjectName("PrimaryButton")
        create_button.clicked.connect(self.create_backup)

        restore_button = QPushButton(
            "↻ Restaurar respaldo"
        )
        restore_button.setObjectName("SecondaryButton")
        restore_button.clicked.connect(self.restore_backup)

        buttons.addWidget(create_button)
        buttons.addWidget(restore_button)

        warning = QLabel(
            "Los archivos originales CBZ, CBR y PDF no se incluyen "
            "en el respaldo. Sus rutas se conservan, por lo que "
            "deben permanecer en su ubicación original."
        )
        warning.setObjectName("Muted")
        warning.setWordWrap(True)

        backup_layout.addWidget(backup_heading)
        backup_layout.addWidget(backup_description)
        backup_layout.addLayout(buttons)
        backup_layout.addWidget(warning)

        layout.addWidget(backup_card)

        # ------------------------------------------
        # RESPALDOS AUTOMÁTICOS
        # ------------------------------------------

        self.add_checkbox(
            layout,
            "Crear respaldos automáticamente",
            "Realiza una copia de seguridad en segundo plano al iniciar "
            "la aplicación cuando haya vencido el intervalo elegido. "
            "La primera copia se realizará después de activar esta opción.",
            "backup/automatic_enabled",
            False
        )

        self.add_combo(
            layout,
            "Frecuencia de respaldo",
            "Indica cada cuánto tiempo se debe crear una nueva copia.",
            "backup/automatic_interval_days",
            [
                ("Cada día", 1),
                ("Cada 3 días", 3),
                ("Cada semana", 7),
                ("Cada 2 semanas", 14),
            ],
            1
        )

        self.add_combo(
            layout,
            "Versiones automáticas a conservar",
            "Las copias antiguas solo se eliminarán después de crear "
            "una copia nueva correctamente.",
            "backup/automatic_keep_count",
            [
                ("3 copias", 3),
                ("5 copias", 5),
                ("10 copias", 10),
                ("20 copias", 20),
            ],
            5
        )

        backup_folders = get_backup_directories(self.data_dir)
        backup_root = backup_folders["root"]
        auto_backup_folder = backup_folders["automatic"]

        last_backup = str(
            self.settings.value("backup/automatic_last_success", "") or ""
        ).strip()
        last_error = str(
            self.settings.value("backup/automatic_last_error", "") or ""
        ).strip()

        status_card = QFrame()
        status_card.setObjectName("MangaCard")
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(16, 15, 16, 15)
        status_layout.setSpacing(8)

        status_heading = QLabel("Estado de los respaldos automáticos")
        status_heading.setObjectName("CardTitle")

        if last_backup:
            status_text = f"Último respaldo automático correcto:\n{last_backup}"
        else:
            status_text = "Todavía no se ha creado ningún respaldo automático."

        if last_error:
            status_text += f"\n\nÚltimo error: {last_error}"

        status_label = QLabel(status_text)
        status_label.setObjectName("Muted")
        status_label.setWordWrap(True)

        folder_label = QLabel(
            f"Carpeta general de respaldos:\n{backup_root}\n\n"
            f"Respaldos automáticos:\n{auto_backup_folder}\n"
            f"Manuales:\n{backup_folders['manual']}\n"
            f"Previos a restauración:\n{backup_folders['pre_restore']}"
        )
        folder_label.setObjectName("Muted")
        folder_label.setWordWrap(True)
        folder_label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        open_auto_folder = QPushButton("Abrir carpeta de respaldos")
        open_auto_folder.setObjectName("SecondaryButton")
        open_auto_folder.clicked.connect(
            lambda: self.open_folder(backup_root)
        )

        status_layout.addWidget(status_heading)
        status_layout.addWidget(status_label)
        status_layout.addWidget(folder_label)
        status_layout.addWidget(open_auto_folder)
        layout.addWidget(status_card)

        layout.addStretch()

        return page

    # ----------------------------------------------
    # CREAR RESPALDO
    # ----------------------------------------------

    def create_backup(self):

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        manual_backup_folder = get_backup_directories(self.data_dir)["manual"]
        manual_backup_folder.mkdir(parents=True, exist_ok=True)
        suggested_path = (
            manual_backup_folder
            / f"TheMangaReader_backup_{timestamp}.tmrbackup"
        )

        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Crear copia de seguridad",
            str(suggested_path),
            "Respaldos de The Manga Reader (*.tmrbackup);;Archivos ZIP (*.zip)"
        )

        if not filename:
            return

        destination = Path(filename)

        if not destination.suffix:
            destination = destination.with_suffix(".tmrbackup")

        if destination.exists():

            answer = QMessageBox.question(
                self,
                "Reemplazar archivo",
                "Este archivo ya existe. ¿Quieres reemplazarlo?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )

            if answer != QMessageBox.Yes:
                return

        try:

            result = create_backup_archive(
                self.data_dir,
                self.db_path,
                destination
            )

            size_mb = result["size_bytes"] / (1024 * 1024)

            QMessageBox.information(
                self,
                "Respaldo creado",
                "La copia de seguridad se creó correctamente.\n\n"
                f"Mangas: {result['manga_count']}\n"
                f"Tomos: {result['volume_count']}\n"
                f"Portadas: {result['cover_count']}\n"
                f"Tamaño: {size_mb:.2f} MB\n\n"
                f"Ubicación:\n{destination}"
            )

        except Exception as exc:

            QMessageBox.critical(
                self,
                "Error al crear respaldo",
                f"No se pudo crear la copia de seguridad:\n\n{exc}"
            )

    # ----------------------------------------------
    # RESTAURAR RESPALDO
    # ----------------------------------------------

    def restore_backup(self):

        backup_root = get_backup_directories(self.data_dir)["root"]
        backup_root.mkdir(parents=True, exist_ok=True)
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar copia de seguridad",
            str(backup_root),
            "Respaldos (*.tmrbackup *.zip)"
        )

        if not filename:
            return

        answer = QMessageBox.warning(
            self,
            "Confirmar restauración",
            "ATENCIÓN:\n\n"
            "La restauración reemplazará tu biblioteca actual, "
            "incluyendo sus registros de mangas, tomos, progreso "
            "de lectura y portadas administradas.\n\n"
            "Esta operación no se puede deshacer desde la aplicación.\n\n"
            "Los archivos CBZ, CBR y PDF originales no se modificarán.\n\n"
            "¿Quieres continuar?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        try:

            # Protección previa: permite volver al estado actual si se eligió
            # un respaldo incorrecto o la restauración no produce el resultado esperado.
            safety_directory = get_backup_directories(self.data_dir)["pre_restore"]
            safety_directory.mkdir(parents=True, exist_ok=True)

            safety_timestamp = datetime.now().strftime(
                "%Y%m%d_%H%M%S_%f"
            )
            safety_backup = safety_directory / (
                f"TheMangaReader_pre_restore_{safety_timestamp}.tmrbackup"
            )

            safety_result = create_backup_archive(
                self.data_dir,
                self.db_path,
                safety_backup
            )

            if not safety_backup.is_file() or safety_backup.stat().st_size <= 0:
                raise RuntimeError(
                    "No se pudo crear la copia de seguridad previa a la restauración."
                )

            result = restore_backup_archive(
                filename,
                self.data_dir,
                self.db_path
            )

            QMessageBox.information(
                self,
                "Restauración completada",
                "La biblioteca se restauró correctamente.\n\n"
                f"Mangas recuperados: {result['manga_count']}\n"
                f"Tomos recuperados: {result['volume_count']}\n"
                f"Portadas recuperadas: {result['cover_count']}\n\n"
                "También se guardó una copia del estado anterior por seguridad en:\n"
                f"{safety_backup}\n\n"
                "La biblioteca se actualizará ahora."
            )

            self.backup_restored.emit()

        except Exception as exc:

            QMessageBox.critical(
                self,
                "Error al restaurar",
                f"No se pudo restaurar el respaldo:\n\n{exc}"
            )

    # ----------------------------------------------
    # INFORMACIÓN DE LA APLICACIÓN
    # ----------------------------------------------

    def build_information_page(self):
        page, layout = self.create_page(
            "Información",
            "Conoce The Manga Reader, sus funciones principales y la información útil para utilizar la aplicación."
        )

        # ==================================================
        # PORTADA DE INFORMACIÓN: IDENTIDAD DE LA APLICACIÓN
        # ==================================================
        hero_card = QFrame()
        hero_card.setObjectName("InfoHeroCard")
        hero_layout = QVBoxLayout(hero_card)
        hero_layout.setContentsMargins(24, 22, 24, 22)
        hero_layout.setSpacing(12)

        hero_top = QHBoxLayout()
        hero_top.setSpacing(12)

        brand_block = QVBoxLayout()
        brand_block.setSpacing(5)

        hero_kicker = QLabel("BIBLIOTECA  •  LECTOR  •  PERSONALIZACIÓN")
        hero_kicker.setObjectName("InfoHeroKicker")

        hero_title = QLabel("THE MANGA READER")
        hero_title.setObjectName("InfoHeroTitle")
        hero_title.setWordWrap(True)

        hero_subtitle = QLabel("Tu biblioteca, tu ritmo, tu forma de leer.")
        hero_subtitle.setObjectName("InfoHeroSubtitle")
        hero_subtitle.setWordWrap(True)

        brand_block.addWidget(hero_kicker)
        brand_block.addWidget(hero_title)
        brand_block.addWidget(hero_subtitle)
        hero_top.addLayout(brand_block, 1)

        beta_badge = QLabel("BETA")
        beta_badge.setObjectName("InfoHeroBadge")
        beta_badge.setAlignment(Qt.AlignCenter)
        beta_badge.setMinimumWidth(82)
        beta_badge.setMaximumHeight(38)
        hero_top.addWidget(beta_badge, 0, Qt.AlignTop)

        hero_layout.addLayout(hero_top)
        layout.addWidget(hero_card)

        # ==================================================
        # ACTUALIZACIONES
        # ==================================================
        update_card = QFrame()
        update_card.setObjectName("InfoAboutCard")
        update_layout = QVBoxLayout(update_card)
        update_layout.setContentsMargins(20, 17, 20, 18)
        update_layout.setSpacing(9)

        update_heading = QLabel("Actualizaciones")
        update_heading.setObjectName("InfoAboutHeading")

        update_description = QLabel(
            "Busca nuevas versiones de The Manga Reader publicadas en GitHub. "
            "La comprobación automática se realiza en segundo plano."
        )
        update_description.setObjectName("InfoAboutText")
        update_description.setWordWrap(True)

        update_version_label = QLabel(
            f"Versión instalada: {APP_VERSION}"
        )
        update_version_label.setObjectName("Muted")

        self.update_status_label = QLabel(
            "La comprobación automática se ejecutará al iniciar la aplicación."
        )
        self.update_status_label.setObjectName("Muted")
        self.update_status_label.setWordWrap(True)

        update_actions = QHBoxLayout()
        update_actions.addStretch()
        self.update_check_button = QPushButton("Buscar actualizaciones")
        self.update_check_button.setObjectName("PrimaryButton")
        self.update_check_button.setCursor(Qt.PointingHandCursor)
        self.update_check_button.clicked.connect(
            lambda checked=False: self.check_updates_requested.emit()
        )
        update_actions.addWidget(self.update_check_button)

        update_layout.addWidget(update_heading)
        update_layout.addWidget(update_description)
        update_layout.addWidget(update_version_label)
        update_layout.addWidget(self.update_status_label)
        update_layout.addLayout(update_actions)
        layout.addWidget(update_card)

        # ==================================================
        # AVISO BETA: PRIMER ELEMENTO DESTACADO DE LA PÁGINA
        # ==================================================
        beta_card = QFrame()
        beta_card.setObjectName("InfoBetaCard")
        beta_layout = QVBoxLayout(beta_card)
        beta_layout.setContentsMargins(20, 17, 20, 18)
        beta_layout.setSpacing(8)

        beta_heading = QLabel("AVISO DE VERSIÓN BETA")
        beta_heading.setObjectName("InfoBetaHeading")

        beta_notice = QLabel(
            "ESTA ES UNA BETA. La aplicación está en constante mejora. "
            "Si encuentran algún problema, me encargaré de resolverlo y "
            "de agregar más opciones a The Manga Reader. "
            "¡AGRADEZCO SU PACIENCIA!"
        )
        beta_notice.setObjectName("InfoBetaText")
        beta_notice.setWordWrap(True)

        beta_layout.addWidget(beta_heading)
        beta_layout.addWidget(beta_notice)
        layout.addWidget(beta_card)

        # ==================================================
        # PRESENTACIÓN DEL PROYECTO
        # ==================================================
        about_card = QFrame()
        about_card.setObjectName("InfoAboutCard")
        about_layout = QVBoxLayout(about_card)
        about_layout.setContentsMargins(20, 18, 20, 19)
        about_layout.setSpacing(9)

        about_heading = QLabel("Sobre el proyecto")
        about_heading.setObjectName("InfoAboutHeading")

        about_description = QLabel(
            "The Manga Reader es una aplicación de biblioteca y lectura "
            "diseñada para ofrecerte una experiencia de lectura más fluida, "
            "minimalista y personalizable. Es un proyecto independiente "
            "desarrollado por una sola persona. Agradecería mucho tu apoyo "
            "para que esta aplicación alcance su objetivo. Con el tiempo "
            "llegarán nuevas opciones, temas, pestañas, ajustes y muchas otras "
            "mejoras. ¡Mantente al tanto de las próximas actualizaciones!"
        )
        about_description.setObjectName("InfoAboutText")
        about_description.setWordWrap(True)

        about_layout.addWidget(about_heading)
        about_layout.addWidget(about_description)
        layout.addWidget(about_card)

        def add_information_card(title, description, selectable=False):
            card = QFrame()
            card.setObjectName("MangaCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 14, 16, 14)
            card_layout.setSpacing(7)

            heading = QLabel(title)
            heading.setObjectName("CardTitle")

            body = QLabel(description)
            body.setObjectName("Muted")
            body.setWordWrap(True)
            if selectable:
                body.setTextInteractionFlags(Qt.TextSelectableByMouse)

            card_layout.addWidget(heading)
            card_layout.addWidget(body)
            layout.addWidget(card)
            return card

        add_information_card(
            "Formatos compatibles",
            "CBZ: cómics y mangas comprimidos en ZIP.\n"
            "CBR: archivos RAR; requieren tener instalado un extractor "
            "compatible, como WinRAR o 7-Zip.\n"
            "PDF: documentos PDF con navegación y renderizado de páginas."
        )

        add_information_card(
            "Herramientas de lectura",
            "El lector ofrece dirección de lectura de derecha a izquierda "
            "(RTL) o de izquierda a derecha (LTR), vista de una o dos páginas, "
            "desplazamiento continuo, ajuste de página, zoom, marcadores y "
            "guardado del progreso por tomo."
        )

        add_information_card(
            "Organización de la biblioteca",
            "Puedes organizar tus mangas por estado, añadirlos a Favoritos, "
            "consultar la sección Leyendo y administrar las portadas de mangas "
            "y tomos. El estado automático se puede activar o desactivar "
            "desde la ventana para añadir o editar un manga."
        )

        add_information_card(
            "Ubicación de tus datos",
            "La base de datos, las portadas administradas por la aplicación "
            "y los respaldos se guardan por separado del código del programa, "
            "en esta carpeta:\n" + str(self.data_dir),
            selectable=True
        )

        add_information_card(
            "Respaldos y archivos originales",
            "Puedes crear respaldos manuales o automáticos desde "
            "Ajustes > Almacenamiento. Los respaldos incluyen la información "
            "de la biblioteca y las portadas administradas por la aplicación, "
            "pero no copian los archivos originales CBZ, CBR ni PDF. "
            "Mantén esos archivos en una ubicación estable."
        )

        add_information_card(
            "Consejo útil",
            "Conserva una copia de tus archivos originales y crea respaldos "
            "periódicos. Si reinstalas la aplicación, tus datos se mantienen "
            "en la carpeta de usuario siempre que no la elimines manualmente."
        )

        layout.addStretch()
        return page

    # ----------------------------------------------
    # ABRIR CARPETAS
    # ----------------------------------------------

    @staticmethod
    def open_folder(folder):

        path = Path(folder)

        if not path.exists():
            return

        QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(path))
        )
