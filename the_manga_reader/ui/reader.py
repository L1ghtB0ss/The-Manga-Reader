
import re
import zipfile
import rarfile
from .. import pdf_backend

from collections import OrderedDict

from pathlib import Path, PurePosixPath

from PySide6.QtCore import (
    Qt, Signal, QSettings, QTimer, QEvent, QRect,
    QBuffer, QIODevice, QByteArray, QSize
)
from PySide6.QtGui import (
    QPixmap, QImage, QImageReader, QKeySequence, QShortcut,
    QPainter, QColor, QFont
)
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QScrollArea,
    QSpinBox,
    QAbstractSpinBox,
    QBoxLayout,
    QComboBox,
    QCheckBox,
    QMessageBox,
    QDialog,
    QAbstractItemView,
    QListWidget,
    QListWidgetItem,
    QInputDialog,
    QLineEdit,
)


from ..archive_tools import ensure_rar_support


class ReaderCheckBox(QCheckBox):
    """Casilla cuyo rectángulo completo responde al clic."""

    def hitButton(self, pos):
        return self.rect().contains(pos)


class ArrowlessComboBox(QComboBox):
    """Combo del lector sin flecha visual; todo el campo abre la lista."""

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self.isEditable():
            self.showPopup()
            event.accept()
            return
        super().mousePressEvent(event)


class MangaReaderWidget(QWidget):

    back_requested = Signal()

    SUPPORTED_EXTENSIONS = {
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".bmp",
        ".gif",
        ".tif",
        ".tiff",
    }

    def __init__(
        self,
        volume,
        db,
        parent=None,
        settings=None
    ):
        super().__init__(parent)

        self.volume = volume
        self.db = db

        # Las tareas diferidas se crean como hijos del lector. Así se destruyen
        # junto con él y nunca intentan acceder a QScrollArea después de cerrar.
        self._closing = False
        self._deferred_timers = set()

        self.settings = settings or QSettings(
            "TheMangaReader",
            "TheMangaReader"
        )

        self.file_path = Path(
            volume.get("cbz_path") or ""
        )

        self.file_format = self.file_path.suffix.lower()

        self.archive = None
        self.pdf_document = None

        # Caché LRU limitada para páginas PDF ya renderizadas.
        # Mantiene recientes las páginas visitadas sin crecer indefinidamente.
        self._pdf_pixmap_cache = OrderedDict()
        self._pdf_pixmap_cache_bytes = 0
        self._pdf_pixmap_cache_limit = 64 * 1024 * 1024

        # Caché LRU independiente para imágenes CBZ/CBR ya decodificadas.
        # Tiene un límite fijo para evitar que los tomos largos consuman RAM
        # de forma creciente. Las páginas más recientes se conservan primero.
        self._archive_pixmap_cache = OrderedDict()
        self._archive_pixmap_cache_bytes = 0
        self._archive_pixmap_cache_limit = 40 * 1024 * 1024

        # Precarga diferida de las páginas siguientes en el modo por páginas.
        # Se ejecuta una página por turno del event loop, no en un hilo que
        # pueda acceder simultáneamente a PDFium.
        self._page_prefetch_queue = []
        self._page_prefetch_timer = QTimer(self)
        self._page_prefetch_timer.setSingleShot(True)
        self._page_prefetch_timer.setInterval(180)
        self._page_prefetch_timer.timeout.connect(
            self._prefetch_next_page
        )

        self.pages = []
        self.current_page = 0
        self.current_pixmap = QPixmap()
        self.second_pixmap = QPixmap()

        # Los errores se registran por página para que una imagen dañada no
        # impida seguir leyendo el resto del tomo.
        self.page_errors = {}

        # Modo de desplazamiento continuo. Las páginas se cargan de forma
        # diferida alrededor del viewport para mantener bajo el consumo de RAM.
        self.continuous_scroll = self.settings.value(
            "reading/continuous_scroll",
            False,
            type=bool
        )
        self.continuous_page_labels = []
        self._continuous_default_ratio = 0.70
        self._continuous_loaded_indices = set()
        self._continuous_source_sizes = {}

        # PRESENTACIÓN Y ZOOM
        self.double_page = self.settings.value(
            "reading/double_page",
            False,
            type=bool
        )

        self.single_cover = self.settings.value(
            "reading/single_cover",
            True,
            type=bool
        )

        try:
            self.zoom_factor = float(
                self.settings.value("reading/zoom", 1.0)
            )
        except (TypeError, ValueError):
            self.zoom_factor = 1.0

        self.zoom_factor = max(
            0.25,
            min(4.0, self.zoom_factor)
        )

        # DIRECCIÓN DE LECTURA

        self.reading_direction = str(
            self.settings.value(
                "reading/direction",
                "rtl"
            )
        ).lower()

        if self.reading_direction not in ("rtl", "ltr"):
            self.reading_direction = "rtl"

        # AJUSTE DE PÁGINA

        stored_fit = self.settings.value(
            "reading/page_fit",
            self.settings.value(
                "reading/fit",
                "screen"
            )
        )

        self.page_fit = str(stored_fit).lower()

        if self.page_fit not in (
            "screen",
            "width",
            "original"
        ):
            self.page_fit = "screen"

        self.setFocusPolicy(Qt.StrongFocus)

        self.setSizePolicy(
            QSizePolicy.Expanding,
            QSizePolicy.Expanding
        )

        # ABRIR ARCHIVO Y CONSTRUIR INTERFAZ

        self.open_archive()
        self.build_ui()

        self.apply_reader_settings()

        # RECUPERAR ÚLTIMA PÁGINA

        saved_page = self._read_saved_progress_page()

        saved_page = max(
            0,
            min(saved_page, len(self.pages) - 1)
        )

        # La primera página se renderiza cuando el lector ya tiene
        # su geometría definitiva. Al construir el widget, el viewport
        # todavía puede tener un tamaño provisional.
        self._initial_page_index = self.normalize_page_index(saved_page)
        self._initial_page_rendered = False
        self._initial_page_render_scheduled = False

        # Al terminar de redimensionar la ventana, vuelve a renderizar
        # el PDF a la resolución que realmente necesita el nuevo viewport.
        self._pdf_resize_timer = QTimer(self)
        self._pdf_resize_timer.setSingleShot(True)
        self._pdf_resize_timer.setInterval(180)
        self._pdf_resize_timer.timeout.connect(
            self._refresh_pdf_after_resize
        )

        # En CBZ/CBR se vuelve a decodificar a la resolución adecuada
        # después de redimensionar. El temporizador evita repetir el trabajo
        # por cada evento generado al arrastrar el borde de la ventana.
        self._archive_resize_timer = QTimer(self)
        self._archive_resize_timer.setSingleShot(True)
        self._archive_resize_timer.setInterval(180)
        self._archive_resize_timer.timeout.connect(
            self._refresh_archive_after_resize
        )

        self._continuous_update_timer = QTimer(self)
        self._continuous_update_timer.setSingleShot(True)
        self._continuous_update_timer.setInterval(55)
        self._continuous_update_timer.timeout.connect(
            self._update_continuous_visible_pages
        )

        self._continuous_progress_timer = QTimer(self)
        self._continuous_progress_timer.setSingleShot(True)
        self._continuous_progress_timer.setInterval(300)
        self._continuous_progress_timer.timeout.connect(
            self._save_continuous_progress
        )

        self._schedule_initial_page_render()
        self._configure_keyboard_shortcuts()

        self.setFocus()

    # --------------------------------------------------
    # TAREAS DIFERIDAS SEGURAS
    # --------------------------------------------------

    def _schedule_deferred_call(self, delay, callback):
        """Programa una tarea vinculada a la vida del lector.

        A diferencia de QTimer.singleShot sin contexto, este temporizador es
        hijo del widget. Se cancela al cerrar el tomo y no puede sobrevivir a
        la destrucción del QScrollArea.
        """
        if self._closing:
            return None

        timer = QTimer(self)
        timer.setSingleShot(True)
        self._deferred_timers.add(timer)

        def run_callback(timer_ref=timer, callback_ref=callback):
            self._deferred_timers.discard(timer_ref)
            timer_ref.stop()
            timer_ref.deleteLater()

            if self._closing:
                return

            callback_ref()

        timer.timeout.connect(run_callback)
        timer.start(max(0, int(delay)))
        return timer

    def _cancel_deferred_calls(self):
        """Cancela todas las tareas pendientes antes de destruir el lector."""
        for timer in tuple(self._deferred_timers):
            try:
                timer.stop()
                timer.deleteLater()
            except RuntimeError:
                # El padre pudo haber empezado ya su destrucción.
                pass

        self._deferred_timers.clear()

    # --------------------------------------------------
    # RENDERIZADO INICIAL DESPUÉS DEL LAYOUT
    # --------------------------------------------------

    def _schedule_initial_page_render(self, delay=0):

        if self._initial_page_rendered:
            return

        if self._initial_page_render_scheduled:
            return

        self._initial_page_render_scheduled = True

        self._schedule_deferred_call(
            delay,
            self._render_initial_page
        )

    def _render_initial_page(self):

        self._initial_page_render_scheduled = False

        if self._initial_page_rendered:
            return

        # Si el widget aún no se ha mostrado, showEvent volverá
        # a programar este método cuando entre en pantalla.
        if not self.isVisible():
            return

        if not self.pages:
            self._initial_page_rendered = True
            return

        self.ensurePolished()
        self.image_scroll.ensurePolished()

        layout = self.layout()
        if layout is not None:
            layout.activate()

        self.image_scroll.updateGeometry()

        viewport_size = self.image_scroll.viewport().size()

        # Esperar a que QStackedWidget / el contenedor padre termine
        # de asignar el espacio real al lector.
        if (
            viewport_size.width() <= 1
            or viewport_size.height() <= 1
        ):
            self._schedule_initial_page_render(30)
            return

        self._initial_page_rendered = True

        self.load_page(
            self._initial_page_index
        )

    # --------------------------------------------------
    # ATAJOS DE TECLADO CONFIGURABLES
    # --------------------------------------------------

    def _configure_keyboard_shortcuts(self):
        """Instala los atajos definidos en Configuración > Lectura."""

        defaults = {
            "reading/shortcuts/next_page": "Space",
            "reading/shortcuts/previous_page": "Backspace",
            "reading/shortcuts/zoom_in": "Ctrl+Up",
            "reading/shortcuts/zoom_out": "Ctrl+Down",
            "reading/shortcuts/zoom_reset": "Ctrl+0",
        }

        actions = {
            "reading/shortcuts/next_page": self.next_page,
            "reading/shortcuts/previous_page": self.previous_page,
            "reading/shortcuts/zoom_in": self.zoom_in,
            "reading/shortcuts/zoom_out": self.zoom_out,
            "reading/shortcuts/zoom_reset": self.reset_zoom,
        }

        self._reader_shortcuts = []
        used_sequences = set()

        for setting_key, callback in actions.items():
            sequence_text = str(
                self.settings.value(
                    setting_key,
                    defaults[setting_key]
                ) or ""
            ).strip()

            if not sequence_text:
                continue

            sequence = QKeySequence.fromString(
                sequence_text,
                QKeySequence.SequenceFormat.PortableText
            )

            if sequence.isEmpty():
                continue

            # Evita que dos acciones reciban accidentalmente el mismo atajo.
            sequence_id = sequence.toString(
                QKeySequence.SequenceFormat.PortableText
            ).casefold()

            if sequence_id in used_sequences:
                continue

            used_sequences.add(sequence_id)

            shortcut = QShortcut(sequence, self)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.activated.connect(callback)
            self._reader_shortcuts.append(shortcut)

    # --------------------------------------------------
    # CONTROL DE SALTO A PÁGINA
    # --------------------------------------------------

    def jump_to_page_number(self):
        if not self.pages:
            return

        target = self.normalize_page_index(
            self.page_number_spin.value() - 1
        )
        if target != self.current_page:
            self.load_page(target)
        else:
            self.update_controls()
        self.setFocus()

    def update_page_navigation(self):
        """Actualiza el campo central con la página visible actualmente."""

        if not hasattr(self, "page_number_spin"):
            return

        total = max(1, len(self.pages))
        current = max(1, min(total, self.current_page + 1))
        visible_indices = self.get_visible_page_indices()
        last_visible = max(visible_indices) + 1 if visible_indices else current
        percentage = round((last_visible / total) * 100)

        self.page_number_spin.blockSignals(True)
        self.page_number_spin.setRange(1, total)
        self.page_number_spin.setSuffix(f" / {total}")
        self.page_number_spin.setValue(current)
        self.page_number_spin.blockSignals(False)

        self.page_number_spin.setEnabled(total > 1)
        if len(visible_indices) == 2:
            visible_text = (
                f"Páginas {visible_indices[0] + 1}–"
                f"{visible_indices[1] + 1} de {total}"
            )
        else:
            visible_text = f"Página {current} de {total}"

        error_note = " Hay páginas con errores de lectura; puedes continuar y volver a intentarlo." if self.page_errors else ""
        self.page_number_spin.setToolTip(
            f"{visible_text} · {percentage}% completado. "
            "Puedes escribir otro número y pulsar Intro para ir directamente. "
            "En doble página, el salto se alinea al inicio del par."
            + error_note
        )
        self.page_label.setText(
            f"{visible_text} · {percentage}%"
        )

    # --------------------------------------------------
    # OBTENER AJUSTE DE PÁGINA
    # --------------------------------------------------

    def get_page_fit(self):

        stored_fit = self.settings.value(
            "reading/page_fit",
            self.settings.value(
                "reading/fit",
                self.page_fit
            )
        )

        fit_mode = str(
            stored_fit
        ).strip().lower()

        aliases = {
            "fit": "screen",
            "page": "screen",
            "pantalla": "screen",
            "ancho": "width",
            "actual": "original",
            "tamaño original": "original",
        }

        fit_mode = aliases.get(
            fit_mode,
            fit_mode
        )

        if fit_mode not in (
            "screen",
            "width",
            "original"
        ):
            fit_mode = "screen"

        self.page_fit = fit_mode

        return fit_mode

    # --------------------------------------------------
    # PRESENTACIÓN DE PÁGINAS
    # --------------------------------------------------

    def normalize_page_index(self, page_index):
        """Alinea el índice al inicio de una página o doble página."""

        if not self.pages:
            return 0

        if self.continuous_scroll:
            return max(0, min(int(page_index), len(self.pages) - 1))

        page_index = max(
            0,
            min(int(page_index), len(self.pages) - 1)
        )

        if not self.double_page:
            return page_index

        if self.single_cover:
            if page_index == 0:
                return 0

            return 1 + ((page_index - 1) // 2) * 2

        return (page_index // 2) * 2

    def get_visible_page_indices(self):
        """Devuelve las páginas que deben aparecer en el lector."""

        if not self.pages:
            return []

        if self.continuous_scroll:
            return [max(0, min(self.current_page, len(self.pages) - 1))]

        first = self.current_page

        if not self.double_page:
            return [first]

        if self.single_cover and first == 0:
            return [0]

        second = first + 1

        if second < len(self.pages):
            return [first, second]

        return [first]

    def set_double_page_mode(self, enabled):
        enabled = bool(enabled)
        if self.continuous_scroll:
            self.update_view_buttons()
            return
        if self.double_page == enabled:
            return

        self.double_page = enabled
        self.settings.setValue("reading/double_page", enabled)

        target_page = self.normalize_page_index(self.current_page)
        self.update_view_buttons()
        self.load_page(target_page)
        self.setFocus()

    def on_view_mode_changed(self, index):
        if not hasattr(self, "view_mode_combo"):
            return
        self.set_double_page_mode(
            bool(self.view_mode_combo.itemData(index))
        )

    def toggle_double_page(self):
        # Compatibilidad con llamadas anteriores.
        self.set_double_page_mode(not self.double_page)

    def set_single_cover_mode(self, enabled):
        enabled = bool(enabled)
        if self.single_cover == enabled:
            return

        self.single_cover = enabled
        self.settings.setValue("reading/single_cover", enabled)

        target_page = self.normalize_page_index(self.current_page)
        self.update_view_buttons()
        self.load_page(target_page)
        self.setFocus()

    def toggle_single_cover(self):
        # Compatibilidad con llamadas anteriores.
        self.set_single_cover_mode(not self.single_cover)

    # --------------------------------------------------
    # ZOOM
    # --------------------------------------------------

    def update_zoom_controls(self):
        if not hasattr(self, "zoom_label"):
            return

        self.zoom_label.setText(
            f"{round(self.zoom_factor * 100)}%"
        )

        self.zoom_out_button.setEnabled(
            self.zoom_factor > 0.25
        )

        self.zoom_in_button.setEnabled(
            self.zoom_factor < 4.0
        )

    def set_zoom(self, factor):
        self.zoom_factor = max(
            0.25,
            min(4.0, round(float(factor), 2))
        )

        self.settings.setValue(
            "reading/zoom",
            self.zoom_factor
        )

        self.update_zoom_controls()

        if self.continuous_scroll:
            if self.file_format == ".pdf":
                self.refresh_pdf_page_pixmaps(reset_scroll=False)
            else:
                self._rebuild_continuous_layout(keep_page=True)
        elif self.file_format == ".pdf":
            self.refresh_pdf_page_pixmaps(reset_scroll=False)
        else:
            self.load_page(self.current_page)

        self.setFocus()

    def zoom_in(self):
        self.set_zoom(self.zoom_factor * 1.20)

    def zoom_out(self):
        self.set_zoom(self.zoom_factor / 1.20)

    def reset_zoom(self):
        self.set_zoom(1.0)

    def update_view_buttons(self):
        if not hasattr(self, "view_mode_combo"):
            return

        self.view_mode_combo.blockSignals(True)
        self.view_mode_combo.setCurrentIndex(
            1 if self.double_page else 0
        )
        self.view_mode_combo.blockSignals(False)

        # En modo continuo no existe presentación de una/dos páginas;
        # se oculta el selector en lugar de dejarlo visible y deshabilitado.
        self.view_mode_combo.setVisible(not self.continuous_scroll)
        self.view_mode_combo.setEnabled(not self.continuous_scroll)

        self.single_cover_checkbox.blockSignals(True)
        self.single_cover_checkbox.setChecked(self.single_cover)
        self.single_cover_checkbox.setVisible(
            self.double_page and not self.continuous_scroll
        )
        self.single_cover_checkbox.blockSignals(False)

        if hasattr(self, "scroll_mode_combo"):
            self.scroll_mode_combo.blockSignals(True)
            self.scroll_mode_combo.setCurrentIndex(
                1 if self.continuous_scroll else 0
            )
            self.scroll_mode_combo.blockSignals(False)

    # --------------------------------------------------
    # AJUSTES DEL LECTOR
    # --------------------------------------------------

    def apply_reader_settings(self):

        background_map = {
            "dark": "#090b10",
            "oled": "#000000",
            "light": "#e8e8e8",
            "black": "#000000",
            "gray": "#242424",
        }

        background_name = str(
            self.settings.value(
                "reading/background",
                "dark"
            )
        ).lower()

        background_color = background_map.get(
            background_name,
            background_map["dark"]
        )

        text_color = (
            "#202020"
            if background_name == "light"
            else "#9299a8"
        )

        image_style = f"""
            QLabel {{
                background-color: {background_color};
                border: 1px solid #292e38;
                border-radius: 5px;
                color: {text_color};
            }}
        """

        self.image_label.setStyleSheet(image_style)
        self.second_image_label.setStyleSheet(image_style)
        self.image_container.setStyleSheet(
            f"background-color: {background_color};"
        )

        self.image_scroll.setStyleSheet(f"""
            QScrollArea {{
                background-color: {background_color};
                border: none;
            }}

            QScrollArea::viewport {{
                background-color: {background_color};
                border: none;
            }}
        """)

        self.image_scroll.viewport().setStyleSheet(
            f"background-color: {background_color};"
        )

    # --------------------------------------------------
    # ORDEN NATURAL
    # --------------------------------------------------

    @staticmethod
    def natural_sort_key(filename):

        parts = re.split(
            r"(\d+)",
            filename.casefold()
        )

        return tuple(
            (0, int(part)) if part.isdigit()
            else (1, part)
            for part in parts
        )

    # --------------------------------------------------
    # ABRIR ARCHIVO SEGÚN SU FORMATO
    # --------------------------------------------------

    def open_archive(self):

        if not self.file_path.is_file():
            raise FileNotFoundError(
                "No se encontró el archivo:\n"
                f"{self.file_path}"
            )

        try:

            if self.file_format == ".cbz":

                self.archive = zipfile.ZipFile(
                    self.file_path,
                    "r"
                )

                self.load_archive_pages()

            elif self.file_format == ".cbr":

                ensure_rar_support()
                self.archive = rarfile.RarFile(
                    self.file_path,
                    "r"
                )

                self.load_archive_pages()

            elif self.file_format == ".pdf":

                self.pdf_document = pdf_backend.open(
                    str(self.file_path)
                )

                if self.pdf_document.needs_pass:
                    raise ValueError(
                        "Este PDF está protegido con contraseña."
                    )

                if self.pdf_document.page_count == 0:
                    raise ValueError(
                        "El PDF no contiene páginas."
                    )

                self.pages = list(
                    range(self.pdf_document.page_count)
                )

            else:
                raise ValueError(
                    "Formato no compatible.\n\n"
                    "Formatos admitidos: CBZ, CBR y PDF."
                )

            if not self.pages:
                raise ValueError(
                    "El archivo no contiene páginas compatibles."
                )

        except Exception:
            self.close_archive()
            raise

    # --------------------------------------------------
    # LEER PÁGINAS DE CBZ Y CBR
    # --------------------------------------------------

    def load_archive_pages(self):

        for member in self.archive.infolist():

            if member.is_dir():
                continue

            member_path = PurePosixPath(
                member.filename.replace("\\", "/")
            )

            if any(
                part.startswith(".")
                or part == "__MACOSX"
                for part in member_path.parts
            ):
                continue

            if (
                member_path.suffix.lower()
                in self.SUPPORTED_EXTENSIONS
            ):
                self.pages.append(
                    member.filename
                )

        self.pages.sort(
            key=lambda filename:
            self.natural_sort_key(
                filename.replace("\\", "/")
            )
        )

    # --------------------------------------------------
    # CONSTRUIR INTERFAZ
    # --------------------------------------------------

    def build_ui(self):

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 8, 12, 10)
        root.setSpacing(10)

        # BARRA SUPERIOR

        header = QHBoxLayout()

        # BOTÓN VOLVER

        self.back_button = QPushButton(
            "← Volver al tomo"
        )

        self.back_button.setObjectName(
            "ReaderBackButton"
        )

        self.back_button.setFocusPolicy(
            Qt.NoFocus
        )

        self.back_button.clicked.connect(
            self.back_requested.emit
        )

        # NOMBRE DEL TOMO

        manga_name = (
            self.volume.get("title")
            or self.file_path.stem
        )

        title = QLabel(manga_name)

        title.setObjectName(
            "ReaderTitle"
        )

        # NOMBRE DEL ARCHIVO

        filename = QLabel(
            self.file_path.name
        )

        filename.setObjectName(
            "ReaderFilename"
        )

        # BOTÓN DE DIRECCIÓN

        self.direction_button = QPushButton(
            "Lectura: RTL"
        )

        self.direction_button.setObjectName(
            "ReaderDirectionButton"
        )

        self.direction_button.setFocusPolicy(
            Qt.NoFocus
        )

        self.direction_button.clicked.connect(
            self.toggle_reading_direction
        )

        header.addWidget(self.back_button)
        header.addSpacing(12)
        header.addWidget(title)
        header.addStretch()
        header.addWidget(filename)
        header.addWidget(self.direction_button)

        root.addLayout(header)

        # BARRA COMPACTA DE ZOOM Y PRESENTACIÓN
        view_toolbar = QHBoxLayout()
        view_toolbar.setSpacing(5)
        view_toolbar.setContentsMargins(0, 0, 0, 0)

        self.zoom_out_button = QPushButton("−")
        self.zoom_out_button.setObjectName("ReaderZoomButton")
        self.zoom_out_button.setFixedSize(30, 28)
        self.zoom_out_button.setToolTip("Alejar (Ctrl + rueda hacia abajo)")
        self.zoom_out_button.setFocusPolicy(Qt.NoFocus)
        self.zoom_out_button.clicked.connect(self.zoom_out)

        # Porcentaje informativo y botón independiente para restablecer.
        self.zoom_label = QLabel("100%")
        self.zoom_label.setObjectName("ReaderZoomValue")
        self.zoom_label.setAlignment(Qt.AlignCenter)
        self.zoom_label.setFixedSize(48, 28)
        self.zoom_label.setToolTip("Nivel actual de ampliación")

        # Botón de restablecimiento con texto, fondo y borde propios.
        # No depende del estilo global para permanecer visible en todos los temas.
        self.zoom_reset_button = QPushButton("Restablecer")
        self.zoom_reset_button.setObjectName("ReaderZoomResetButton")
        self.zoom_reset_button.setFixedSize(94, 28)
        self.zoom_reset_button.setToolTip(
            "Restablecer el zoom al 100% (Ctrl + 0)"
        )
        self.zoom_reset_button.setCursor(Qt.PointingHandCursor)
        self.zoom_reset_button.setFocusPolicy(Qt.NoFocus)

        theme = str(
            self.settings.value("appearance/theme", "dark")
        ).lower().strip()
        accent = str(
            self.settings.value("appearance/accent", "blue")
        ).lower().strip()

        if theme not in ("dark", "oled", "light"):
            theme = "dark"

        accent_palettes = {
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
        accent_color = accent_palettes.get(
            accent,
            accent_palettes["blue"]
        )[theme]

        if theme == "light":
            button_background = "#f4f7fb"
            hover_background = "#e6eef7"
            pressed_background = "#d8e5f2"
            text_color = accent_color
            disabled_color = "#929dab"
        elif theme == "oled":
            button_background = "#101010"
            hover_background = "#202020"
            pressed_background = "#303030"
            text_color = accent_color
            disabled_color = "#666666"
        else:
            button_background = "#202a36"
            hover_background = "#2b3949"
            pressed_background = "#35485d"
            text_color = accent_color
            disabled_color = "#707b89"

        self.zoom_reset_button.setStyleSheet(f"""
            QPushButton#ReaderZoomResetButton {{
                color: {text_color};
                background-color: {button_background};
                border: 1px solid {accent_color};
                border-radius: 5px;
                padding: 2px 6px;
                font-size: 8pt;
                font-weight: 700;
            }}
            QPushButton#ReaderZoomResetButton:hover {{
                background-color: {hover_background};
            }}
            QPushButton#ReaderZoomResetButton:pressed {{
                background-color: {pressed_background};
            }}
            QPushButton#ReaderZoomResetButton:disabled {{
                color: {disabled_color};
                border-color: {disabled_color};
            }}
        """)
        self.zoom_reset_button.clicked.connect(self.reset_zoom)

        self.zoom_in_button = QPushButton("+")
        self.zoom_in_button.setObjectName("ReaderZoomButton")
        self.zoom_in_button.setFixedSize(30, 28)
        self.zoom_in_button.setToolTip("Acercar (Ctrl + rueda hacia arriba)")
        self.zoom_in_button.setFocusPolicy(Qt.NoFocus)
        self.zoom_in_button.clicked.connect(self.zoom_in)

        self.view_mode_combo = ArrowlessComboBox()
        self.view_mode_combo.setObjectName("ReaderViewButton")
        self.view_mode_combo.addItem("Una página", False)
        self.view_mode_combo.addItem("Dos páginas", True)
        self.view_mode_combo.setFixedWidth(120)
        self.view_mode_combo.setToolTip("Cambiar presentación del manga")
        self.view_mode_combo.setFocusPolicy(Qt.NoFocus)
        self.view_mode_combo.currentIndexChanged.connect(
            self.on_view_mode_changed
        )

        # Selector del modo de navegación.
        self.scroll_mode_combo = ArrowlessComboBox()
        self.scroll_mode_combo.setObjectName("ReaderViewButton")
        self.scroll_mode_combo.addItem("Por páginas", False)
        self.scroll_mode_combo.addItem("Continuo", True)
        self.scroll_mode_combo.setFixedWidth(112)
        self.scroll_mode_combo.setToolTip(
            "Cambia entre navegación por páginas y desplazamiento vertical continuo."
        )
        self.scroll_mode_combo.setFocusPolicy(Qt.NoFocus)
        self.scroll_mode_combo.activated.connect(
            self.on_scroll_mode_changed
        )

        # Contenedor exclusivo del selector Por páginas / Continuo.
        self.scroll_mode_container = QWidget()
        self.scroll_mode_container.setObjectName("ReaderScrollModeContainer")
        self.scroll_mode_container_layout = QHBoxLayout(
            self.scroll_mode_container
        )
        self.scroll_mode_container_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll_mode_container_layout.setSpacing(3)
        self.scroll_mode_container_layout.addWidget(self.scroll_mode_combo)

        self.single_cover_checkbox = ReaderCheckBox("Portada aparte")
        self.single_cover_checkbox.setObjectName("ReaderHint")
        self.single_cover_checkbox.setToolTip(
            "Mostrar la primera página sola al usar doble página"
        )
        self.single_cover_checkbox.setFocusPolicy(Qt.NoFocus)
        self.single_cover_checkbox.toggled.connect(
            self.set_single_cover_mode
        )

        view_toolbar.addWidget(self.zoom_out_button)
        view_toolbar.addWidget(self.zoom_label)
        view_toolbar.addWidget(self.zoom_reset_button)
        view_toolbar.addWidget(self.zoom_in_button)
        view_toolbar.addSpacing(10)
        view_toolbar.addWidget(self.view_mode_combo)
        view_toolbar.addWidget(self.scroll_mode_container)

        # Acceso a los marcadores guardados para este tomo.
        self.bookmarks_button = QPushButton("☆ Marcadores")
        self.bookmarks_button.setObjectName("ReaderViewButton")
        self.bookmarks_button.setFixedHeight(28)
        self.bookmarks_button.setToolTip(
            "Consultar, crear, renombrar o eliminar marcadores de este tomo."
        )
        self.bookmarks_button.setFocusPolicy(Qt.NoFocus)
        self.bookmarks_button.clicked.connect(self.open_bookmarks_dialog)
        view_toolbar.addWidget(self.bookmarks_button)

        view_toolbar.addWidget(self.single_cover_checkbox)
        view_toolbar.addStretch(1)

        root.addLayout(view_toolbar)
        self.update_zoom_controls()
        self.update_view_buttons()

        # VISUALIZADOR

        self.image_scroll = QScrollArea()

        self.image_scroll.setWidgetResizable(
            False
        )

        self.image_scroll.setFrameShape(
            QScrollArea.NoFrame
        )
        self.image_scroll.setFocusPolicy(Qt.NoFocus)

        self.image_scroll.setAlignment(
            Qt.AlignCenter
        )

        self.image_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarAsNeeded
        )

        self.image_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarAsNeeded
        )

        # Contenedor de una o dos páginas.
        self.image_container = QWidget()
        self.image_container.setSizePolicy(
            QSizePolicy.Fixed,
            QSizePolicy.Fixed
        )

        self.image_container_layout = QHBoxLayout(
            self.image_container
        )
        self.image_container_layout.setContentsMargins(0, 0, 0, 0)
        self.image_container_layout.setSpacing(8)

        self.image_label = QLabel()
        self.second_image_label = QLabel()

        for page_label in (
            self.image_label,
            self.second_image_label
        ):
            page_label.setAlignment(Qt.AlignCenter)
            page_label.setMinimumSize(1, 1)
            page_label.setSizePolicy(
                QSizePolicy.Fixed,
                QSizePolicy.Fixed
            )
            page_label.setFocusPolicy(Qt.NoFocus)

        self.image_container_layout.addWidget(
            self.image_label
        )
        self.image_container_layout.addWidget(
            self.second_image_label
        )

        self.second_image_label.hide()

        self.image_scroll.setWidget(
            self.image_container
        )

        # Ctrl + rueda del ratón permite acercar y alejar.
        for target in (
            self.image_scroll.viewport(),
            self.image_label,
            self.second_image_label
        ):
            target.installEventFilter(self)

        root.addWidget(
            self.image_scroll,
            1
        )

        self.image_scroll.verticalScrollBar().valueChanged.connect(
            self._on_continuous_scroll_changed
        )

        # BARRA INFERIOR: ANTERIOR | PÁGINA ACTUAL / TOTAL | SIGUIENTE
        self.controls_layout = QHBoxLayout()
        self.controls_layout.setSpacing(9)
        self.controls_layout.setContentsMargins(0, 2, 0, 0)

        self.previous_button = QPushButton("‹")
        self.previous_button.setObjectName("ReaderPreviousButton")
        self.previous_button.setFixedSize(36, 32)
        self.previous_button.setToolTip("Página anterior")
        self.previous_button.setFocusPolicy(Qt.NoFocus)
        self.previous_button.clicked.connect(self.previous_page)

        self.next_button = QPushButton("›")
        self.next_button.setObjectName("ReaderNextButton")
        self.next_button.setFixedSize(36, 32)
        self.next_button.setToolTip("Página siguiente")
        self.next_button.setFocusPolicy(Qt.NoFocus)
        self.next_button.clicked.connect(self.next_page)

        # El mismo campo muestra la página actual y permite saltar a otra.
        self.page_label = QLabel()
        self.page_label.setObjectName("ReaderPageLabel")
        self.page_label.hide()

        self.page_number_spin = QSpinBox()
        self.page_number_spin.setObjectName("ReaderPageNumber")
        self.page_number_spin.setRange(1, max(1, len(self.pages)))
        self.page_number_spin.setKeyboardTracking(False)
        # QSpinBox muestra flechas internas para subir/bajar el número.
        # Se eliminan porque la barra ya tiene botones anterior/siguiente.
        self.page_number_spin.setButtonSymbols(
            QAbstractSpinBox.ButtonSymbols.NoButtons
        )
        self.page_number_spin.setFixedWidth(112)
        self.page_number_spin.setFixedHeight(32)
        self.page_number_spin.setAlignment(Qt.AlignCenter)
        self.page_number_spin.setToolTip(
            "Página actual. Escribe un número y pulsa Intro para ir directamente."
        )
        self.page_number_spin.editingFinished.connect(
            self.jump_to_page_number
        )

        root.addLayout(self.controls_layout)

        self.update_direction_controls()
        self.update_page_navigation()

    # --------------------------------------------------
    # MARCADORES DE LECTURA
    # --------------------------------------------------

    def _current_bookmark_page_index(self):
        """Devuelve la página que el usuario tiene abierta actualmente."""
        if not self.pages:
            return 0

        if self.continuous_scroll:
            self._sync_current_page_from_scroll()
            page_index = self.current_page
        else:
            visible = self.get_visible_page_indices()
            page_index = visible[0] if visible else self.current_page

        return max(0, min(int(page_index), len(self.pages) - 1))

    def open_bookmarks_dialog(self):
        """Abre el administrador de marcadores del tomo actual."""
        volume_id = self.volume.get("id")
        if volume_id is None:
            QMessageBox.warning(
                self,
                "Marcadores",
                "No se pudo identificar el tomo actual."
            )
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Marcadores de lectura")
        dialog.setModal(True)
        dialog.resize(510, 430)
        dialog.setMinimumSize(430, 340)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        description = QLabel(
            "Guarda páginas importantes de este tomo y vuelve a ellas "
            "cuando lo necesites. Los marcadores se conservan aunque "
            "cierres el lector o cambies el modo de lectura."
        )
        description.setWordWrap(True)
        description.setObjectName("Muted")
        layout.addWidget(description)

        bookmarks_list = QListWidget()
        bookmarks_list.setObjectName("ReaderBookmarksList")
        bookmarks_list.setAlternatingRowColors(True)
        bookmarks_list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        layout.addWidget(bookmarks_list, 1)

        status_label = QLabel("")
        status_label.setObjectName("Muted")
        layout.addWidget(status_label)

        actions = QHBoxLayout()
        actions.setSpacing(8)

        add_button = QPushButton("＋ Añadir")
        add_button.setObjectName("PrimaryButton")

        rename_button = QPushButton("Renombrar")
        rename_button.setObjectName("SecondaryButton")
        rename_button.setEnabled(False)

        delete_button = QPushButton("Eliminar")
        delete_button.setObjectName("SecondaryButton")
        delete_button.setEnabled(False)

        actions.addWidget(add_button)
        actions.addWidget(rename_button)
        actions.addWidget(delete_button)
        layout.addLayout(actions)

        footer = QHBoxLayout()
        footer.addStretch(1)

        go_button = QPushButton("Ir a la página")
        go_button.setObjectName("PrimaryButton")
        go_button.setEnabled(False)

        close_button = QPushButton("Cerrar")
        close_button.setObjectName("SecondaryButton")

        footer.addWidget(go_button)
        footer.addWidget(close_button)
        layout.addLayout(footer)

        def selected_bookmark():
            item = bookmarks_list.currentItem()
            if item is None:
                return None
            return item.data(Qt.ItemDataRole.UserRole)

        def refresh_bookmarks(select_id=None):
            bookmarks_list.clear()
            try:
                records = self.db.list_volume_bookmarks(volume_id)
            except Exception as exc:
                status_label.setText(
                    f"No se pudieron cargar los marcadores: {exc}"
                )
                rename_button.setEnabled(False)
                delete_button.setEnabled(False)
                go_button.setEnabled(False)
                return

            for record in records:
                page_index = int(record.get("page_index", 0) or 0)
                name = str(record.get("name") or "Marcador")
                item = QListWidgetItem(
                    f"◆  {name}    ·    Página {page_index + 1}"
                )
                item.setData(Qt.ItemDataRole.UserRole, record)
                bookmarks_list.addItem(item)

                if select_id is not None and record.get("id") == select_id:
                    bookmarks_list.setCurrentItem(item)

            if not records:
                status_label.setText(
                    "Todavía no hay marcadores. Pulsa «Añadir» para guardar la página actual."
                )
            else:
                status_label.setText(
                    f"{len(records)} marcador(es) guardado(s) en este tomo."
                )

            has_selection = selected_bookmark() is not None
            rename_button.setEnabled(has_selection)
            delete_button.setEnabled(has_selection)
            go_button.setEnabled(has_selection)

        def update_selection_buttons():
            has_selection = selected_bookmark() is not None
            rename_button.setEnabled(has_selection)
            delete_button.setEnabled(has_selection)
            go_button.setEnabled(has_selection)

        def add_bookmark():
            page_index = self._current_bookmark_page_index()
            default_name = f"Página {page_index + 1}"
            name, accepted = QInputDialog.getText(
                dialog,
                "Añadir marcador",
                f"Nombre del marcador para la página {page_index + 1}:",
                QLineEdit.EchoMode.Normal,
                default_name
            )
            if not accepted:
                return

            name = name.strip()
            if not name:
                QMessageBox.warning(
                    dialog,
                    "Nombre no válido",
                    "Escribe un nombre para el marcador."
                )
                return

            try:
                bookmark_id = self.db.add_volume_bookmark(
                    volume_id,
                    page_index,
                    name
                )
            except Exception as exc:
                QMessageBox.critical(
                    dialog,
                    "Error al añadir marcador",
                    f"No se pudo guardar el marcador:\n{exc}"
                )
                return

            refresh_bookmarks(select_id=bookmark_id)

        def rename_bookmark():
            record = selected_bookmark()
            if not record:
                return

            current_name = str(record.get("name") or "")
            name, accepted = QInputDialog.getText(
                dialog,
                "Renombrar marcador",
                "Nuevo nombre:",
                QLineEdit.EchoMode.Normal,
                current_name
            )
            if not accepted:
                return

            name = name.strip()
            if not name:
                QMessageBox.warning(
                    dialog,
                    "Nombre no válido",
                    "El nombre del marcador no puede estar vacío."
                )
                return

            try:
                self.db.rename_volume_bookmark(
                    record["id"],
                    name
                )
            except Exception as exc:
                QMessageBox.critical(
                    dialog,
                    "Error al renombrar",
                    f"No se pudo actualizar el marcador:\n{exc}"
                )
                return

            refresh_bookmarks(select_id=record["id"])

        def delete_bookmark():
            record = selected_bookmark()
            if not record:
                return

            answer = QMessageBox.question(
                dialog,
                "Eliminar marcador",
                f"¿Quieres eliminar el marcador «{record.get('name', 'Marcador')}»?",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

            try:
                self.db.delete_volume_bookmark(record["id"])
            except Exception as exc:
                QMessageBox.critical(
                    dialog,
                    "Error al eliminar",
                    f"No se pudo eliminar el marcador:\n{exc}"
                )
                return

            refresh_bookmarks()

        def go_to_bookmark():
            record = selected_bookmark()
            if not record:
                return

            page_index = max(
                0,
                min(int(record.get("page_index", 0)), len(self.pages) - 1)
            )
            dialog.accept()
            self.load_page(page_index)
            self.setFocus()

        add_button.clicked.connect(add_bookmark)
        rename_button.clicked.connect(rename_bookmark)
        delete_button.clicked.connect(delete_bookmark)
        go_button.clicked.connect(go_to_bookmark)
        close_button.clicked.connect(dialog.accept)
        bookmarks_list.currentItemChanged.connect(
            lambda _current, _previous: update_selection_buttons()
        )
        bookmarks_list.itemDoubleClicked.connect(
            lambda _item: go_to_bookmark()
        )

        refresh_bookmarks()
        dialog.exec()

    # --------------------------------------------------
    # DESPLAZAMIENTO CONTINUO CON CARGA DIFERIDA
    # --------------------------------------------------

    def on_scroll_mode_changed(self, index):
        if not hasattr(self, "scroll_mode_combo"):
            return

        enabled = bool(self.scroll_mode_combo.itemData(index))

        # La advertencia aparece al activar Continuo, salvo que el usuario
        # haya marcado "No volver a mostrar esta ventana" anteriormente.
        if enabled:
            warning_dismissed = self.settings.value(
                "reading/continuous_warning_dismissed",
                False,
                type=bool
            )

            if not warning_dismissed:
                warning = QMessageBox(self)
                warning.setIcon(QMessageBox.Warning)
                warning.setWindowTitle("Advertencia")
                warning.setText(
                    "ADVERTENCIA. Una vez que seleccione el modo continuo "
                    "no se guardara el proceso si sale del lector, si quiere "
                    "mantener su proceso regrese a Por Paginas"
                )
                warning.setStandardButtons(QMessageBox.Ok)

                dont_show_again = ReaderCheckBox(
                    "No volver a mostrar esta ventana",
                    warning
                )
                warning.setCheckBox(dont_show_again)
                warning.exec()

                if dont_show_again.isChecked():
                    self.settings.setValue(
                        "reading/continuous_warning_dismissed",
                        True
                    )
                    self.settings.sync()

        self.set_continuous_scroll_mode(enabled)

    def set_continuous_scroll_mode(self, enabled):
        enabled = bool(enabled)
        if self.continuous_scroll == enabled:
            self.update_view_buttons()
            return

        if enabled:
            # Capturar la página ANTES de cambiar el modo. En doble página,
            # current_page representa la primera página del pliego visible.
            # Se conserva ese índice exacto para posicionarlo en el flujo
            # continuo después de que Qt termine de reconstruir el layout.
            target_page = max(
                0,
                min(int(self.current_page), len(self.pages) - 1)
            ) if self.pages else 0

            self._page_prefetch_timer.stop()
            self._page_prefetch_queue.clear()
            self.continuous_scroll = True
            self.settings.setValue("reading/continuous_scroll", True)

            # En modo continuo no se utiliza la dirección de lectura ni
            # la navegación por flechas; solo queda el campo para saltar.
            self.update_direction_controls()
            self.update_view_buttons()
            self._build_continuous_layout()
            # _build_continuous_layout programa una primera actualización
            # para el inicio del tomo. Se cancela porque primero debemos
            # posicionarnos en la página que estaba abierta.
            self._continuous_update_timer.stop()
            self.update_controls()

            # El layout vertical puede necesitar un ciclo de eventos para
            # calcular las coordenadas definitivas de cada página. No se
            # debe desplazar usando label.y() antes de ese cálculo.
            self._schedule_deferred_call(
                0,
                lambda page=target_page:
                self._finish_continuous_mode_transition(page)
            )
        else:
            # Antes de desmontar el layout continuo, sincroniza y guarda la
            # página que realmente quedó visible. Detener el temporizador sin
            # guardar podía descartar el último cambio de posición.
            self._continuous_update_timer.stop()
            self._continuous_progress_timer.stop()
            self._sync_current_page_from_scroll()
            self._save_continuous_progress()

            self.continuous_scroll = False
            self.settings.setValue("reading/continuous_scroll", False)
            self._remove_continuous_layout()
            self.current_page = self.normalize_page_index(self.current_page)

            # Al salir del modo continuo, el zoom vuelve a 100 %.
            # El redibujado se difiere hasta que Qt haya recuperado el tamaño
            # definitivo del viewport y aplicado las políticas de scrollbars.
            self.zoom_factor = 1.0
            self.settings.setValue("reading/zoom", 1.0)
            self.update_zoom_controls()

            # Restaurar dirección y flechas al volver al modo por páginas.
            self.update_direction_controls()
            self.update_view_buttons()
            self.update_controls()

            target_page = self.current_page
            self._schedule_deferred_call(
                0,
                lambda page=target_page: self._finish_page_mode_transition(page)
            )
            return

        self.update_view_buttons()
        self.update_controls()
        self._continuous_update_timer.start(0)

    def _finish_continuous_mode_transition(self, page_index):
        """Posiciona el modo continuo en la misma página del modo anterior."""

        if self._closing or not self.continuous_scroll or not self.pages:
            return

        page_index = max(0, min(int(page_index), len(self.pages) - 1))

        self.ensurePolished()
        self.image_scroll.ensurePolished()

        root_layout = self.layout()
        if root_layout is not None:
            root_layout.activate()

        self.image_container_layout.activate()
        self._update_continuous_container_geometry()
        self.image_scroll.updateGeometry()

        if root_layout is not None:
            root_layout.activate()

        # Esperar a que QScrollArea actualice el contenido y sus barras.
        self._schedule_deferred_call(
            30,
            lambda page=page_index:
            self._restore_continuous_mode_page(page)
        )

    def _restore_continuous_mode_page(self, page_index):
        """Restaura la posición vertical de la página que estaba abierta."""

        if self._closing or not self.continuous_scroll or not self.pages:
            return

        if not self.continuous_page_labels:
            self._build_continuous_layout()

        if not self.continuous_page_labels:
            return

        page_index = max(0, min(int(page_index), len(self.pages) - 1))

        root_layout = self.layout()
        if root_layout is not None:
            root_layout.activate()

        self.image_container_layout.activate()
        self._update_continuous_container_geometry()
        self.image_container_layout.activate()

        label = self.continuous_page_labels[page_index]
        target_y = max(0, label.geometry().top())

        scrollbar = self.image_scroll.verticalScrollBar()
        scrollbar.setValue(target_y)

        # Evitar que una actualización de páginas visibles reemplace la
        # página elegida durante la transición por una posición intermedia.
        self.current_page = page_index
        self.update_controls()
        self._continuous_update_timer.start(0)

    def _configure_page_scrollbars(self):
        """Prepara las barras antes de medir el viewport del modo por páginas."""

        fit_mode = self.get_page_fit()

        if fit_mode == "screen":
            horizontal_policy = (
                Qt.ScrollBarAsNeeded
                if self.zoom_factor > 1.0
                else Qt.ScrollBarAlwaysOff
            )
            vertical_policy = horizontal_policy

        elif fit_mode == "width":
            horizontal_policy = (
                Qt.ScrollBarAsNeeded
                if self.zoom_factor > 1.0
                else Qt.ScrollBarAlwaysOff
            )
            vertical_policy = Qt.ScrollBarAsNeeded

        else:
            horizontal_policy = Qt.ScrollBarAsNeeded
            vertical_policy = Qt.ScrollBarAsNeeded

        self.image_scroll.setHorizontalScrollBarPolicy(horizontal_policy)
        self.image_scroll.setVerticalScrollBarPolicy(vertical_policy)

    def _finish_page_mode_transition(self, page_index):
        """Espera a que Qt recalcule el viewport antes de renderizar la página."""

        if self._closing or self.continuous_scroll or not self.pages:
            return

        self.ensurePolished()
        self.image_scroll.ensurePolished()

        # Reactivar los layouts después de retirar los widgets del modo continuo.
        root_layout = self.layout()
        if root_layout is not None:
            root_layout.activate()

        self.image_container_layout.activate()
        self._configure_page_scrollbars()
        self.image_scroll.updateGeometry()

        if root_layout is not None:
            root_layout.activate()

        # Dejar que Qt procese el cambio de tamaño del viewport antes de leer
        # sus dimensiones. Esto evita que la primera escala use el área antigua.
        self._schedule_deferred_call(
            30,
            lambda page=page_index: self._render_page_after_mode_transition(page)
        )

    def _render_page_after_mode_transition(self, page_index):
        """Renderiza con las dimensiones ya estabilizadas del modo por páginas."""

        if self._closing or self.continuous_scroll or not self.pages:
            return

        root_layout = self.layout()
        if root_layout is not None:
            root_layout.activate()

        self._configure_page_scrollbars()
        self.image_scroll.updateGeometry()
        if root_layout is not None:
            root_layout.activate()

        viewport = self.image_scroll.viewport().size()
        if viewport.width() <= 1 or viewport.height() <= 1:
            self._schedule_deferred_call(
                30,
                lambda page=page_index: self._render_page_after_mode_transition(page)
            )
            return

        # PDF calcula su resolución con el tamaño actual del viewport. Al
        # cargar después de estabilizar el layout evita reutilizar un renderizado
        # preparado para las dimensiones del modo continuo.
        if self.file_format == ".pdf":
            self.refresh_pdf_page_pixmaps(reset_scroll=True)
        else:
            self.load_page(page_index)

        self.setFocus()

    def _get_continuous_page_ratio(self, page_index):
        if self.file_format == ".pdf" and self.pdf_document is not None:
            try:
                rect = self.pdf_document.load_page(page_index).rect
                if rect.width > 0 and rect.height > 0:
                    return rect.width / rect.height
            except Exception:
                pass

        if page_index in self._continuous_source_sizes:
            width, height = self._continuous_source_sizes[page_index]
            if width > 0 and height > 0:
                return width / height

        if (
            page_index == self.current_page
            and not self.current_pixmap.isNull()
            and self.current_pixmap.height() > 0
        ):
            return self.current_pixmap.width() / self.current_pixmap.height()

        return self._continuous_default_ratio

    def _continuous_page_size(self, page_index, ratio=None, source_pixmap=None):
        """Calcula el tamaño visual de cada página en el modo continuo."""

        viewport = self.image_scroll.viewport().size()
        viewport_width = max(1, viewport.width() - 28)
        viewport_height = max(1, viewport.height() - 28)
        fit_mode = self.get_page_fit()

        if ratio is None or ratio <= 0:
            ratio = self._get_continuous_page_ratio(page_index)

        ratio = max(0.05, ratio)

        if fit_mode == "screen":
            # Equivale a "Ajustar a pantalla" del modo tradicional:
            # cada página debe caber COMPLETA tanto a lo ancho como a lo alto.
            # El zoom se aplica después del ajuste base.
            fit_width = min(
                viewport_width,
                viewport_height * ratio
            )
            target_width = round(fit_width * self.zoom_factor)

        elif fit_mode == "original":
            if source_pixmap is not None and not source_pixmap.isNull():
                base_width = source_pixmap.width()
            elif self.file_format == ".pdf" and self.pdf_document is not None:
                rect = self.pdf_document.load_page(page_index).rect
                dpi = 150.0 if self.get_pdf_render_quality() == "high" else 96.0
                base_width = max(1, round(rect.width * dpi / 72.0))
            elif page_index in self._continuous_source_sizes:
                base_width = self._continuous_source_sizes[page_index][0]
            elif not self.current_pixmap.isNull():
                base_width = self.current_pixmap.width()
            else:
                base_width = viewport_width
            target_width = round(base_width * self.zoom_factor)

        else:  # "width": adapta el ancho y permite desplazamiento vertical.
            target_width = round(viewport_width * self.zoom_factor)

        target_width = max(1, min(8000, target_width))
        target_height = max(1, round(target_width / ratio))
        target_height = min(12000, target_height)

        return target_width, target_height

    def _build_continuous_layout(self):
        if not self.pages or not hasattr(self, "image_container_layout"):
            return

        # Elimina los widgets del modo de página, pero conserva sus QLabel
        # para volver a utilizarlos cuando se regrese al modo tradicional.
        self.image_container_layout.removeWidget(self.image_label)
        self.image_container_layout.removeWidget(self.second_image_label)
        self.image_label.hide()
        self.second_image_label.hide()

        for label in self.continuous_page_labels:
            self.image_container_layout.removeWidget(label)
            label.deleteLater()

        self.continuous_page_labels = []
        self._continuous_loaded_indices.clear()

        self.image_container_layout.setDirection(
            QBoxLayout.Direction.TopToBottom
        )
        self.image_container_layout.setContentsMargins(10, 10, 10, 10)
        self.image_container_layout.setSpacing(12)
        self.image_container_layout.setAlignment(Qt.AlignHCenter)

        if not self.current_pixmap.isNull() and self.current_pixmap.height() > 0:
            self._continuous_default_ratio = (
                self.current_pixmap.width() / self.current_pixmap.height()
            )

        for page_index in range(len(self.pages)):
            ratio = self._get_continuous_page_ratio(page_index)
            width, height = self._continuous_page_size(
                page_index,
                ratio=ratio
            )

            label = QLabel()
            label.setObjectName("ReaderContinuousPage")
            label.setAlignment(Qt.AlignCenter)
            label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            label.setFocusPolicy(Qt.NoFocus)
            label.setProperty("continuous_loaded", False)
            label.setProperty("page_index", page_index)
            label.setFixedSize(width, height)
            label.setStyleSheet("background: transparent; border: none;")

            self.image_container_layout.addWidget(
                label,
                0,
                Qt.AlignHCenter
            )
            self.continuous_page_labels.append(label)

        self.image_scroll.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.image_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.image_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarAsNeeded
            if self.zoom_factor > 1.0 or self.get_page_fit() == "original"
            else Qt.ScrollBarAlwaysOff
        )
        self._update_continuous_container_geometry()
        self._continuous_update_timer.start(0)

    def _remove_continuous_layout(self):
        for label in self.continuous_page_labels:
            self.image_container_layout.removeWidget(label)
            label.deleteLater()

        self.continuous_page_labels = []
        self._continuous_loaded_indices.clear()

        self.image_container_layout.setDirection(
            QBoxLayout.Direction.LeftToRight
        )
        self.image_container_layout.setContentsMargins(0, 0, 0, 0)
        self.image_container_layout.setSpacing(8)
        self.image_container_layout.removeWidget(self.image_label)
        self.image_container_layout.removeWidget(self.second_image_label)
        self.image_container_layout.addWidget(self.image_label)
        self.image_container_layout.addWidget(self.second_image_label)
        self.second_image_label.hide()
        self.image_scroll.setAlignment(Qt.AlignCenter)

    def _update_continuous_container_geometry(self):
        if not self.continuous_page_labels:
            return

        viewport_width = max(1, self.image_scroll.viewport().width())
        margins = self.image_container_layout.contentsMargins()
        maximum_width = max(
            (label.width() for label in self.continuous_page_labels),
            default=viewport_width
        )
        total_height = (
            sum(label.height() for label in self.continuous_page_labels)
            + max(0, len(self.continuous_page_labels) - 1)
            * self.image_container_layout.spacing()
            + margins.top()
            + margins.bottom()
        )
        container_width = max(
            viewport_width,
            maximum_width + margins.left() + margins.right()
        )
        self.image_container.setFixedSize(
            max(1, container_width),
            max(1, total_height)
        )
        self.image_container_layout.activate()

    def _scroll_continuous_to_page(self, page_index):
        if not self.continuous_page_labels:
            self._build_continuous_layout()

        if not self.continuous_page_labels:
            return

        page_index = max(0, min(int(page_index), len(self.pages) - 1))
        self._update_continuous_container_geometry()
        self.image_container_layout.activate()
        label = self.continuous_page_labels[page_index]
        # geometry().top() refleja la posición asignada por el layout una vez
        # activado, a diferencia de una coordenada provisional previa.
        target_y = max(0, label.geometry().top())
        self.image_scroll.verticalScrollBar().setValue(target_y)
        self.current_page = page_index
        self._continuous_update_timer.start(0)
        self.update_controls()

    def _on_continuous_scroll_changed(self, _value):
        if self._closing or not self.continuous_scroll:
            return

        # Actualiza inmediatamente el índice visible y programa el guardado.
        # El temporizador se reinicia durante el desplazamiento para escribir
        # la última página cuando el usuario hace una pausa.
        self._sync_current_page_from_scroll()
        self._continuous_update_timer.start()
        self._continuous_progress_timer.start()

    def _update_continuous_visible_pages(self):
        if self._closing or not self.continuous_scroll or not self.continuous_page_labels:
            return

        self.image_container_layout.activate()
        viewport_height = max(1, self.image_scroll.viewport().height())
        scroll_top = self.image_scroll.verticalScrollBar().value()

        # Mantiene páginas cercanas listas antes de que entren al viewport:
        # media pantalla hacia atrás y una pantalla completa hacia delante.
        # Las páginas alejadas se descargan de los QLabel y la caché LRU
        # conserva solo las imágenes recientes dentro de su límite de memoria.
        preload_top = max(0, scroll_top - viewport_height // 2)
        preload_bottom = scroll_top + viewport_height * 2
        labels = self.continuous_page_labels
        label_count = len(labels)

        # Las páginas están ordenadas verticalmente. Una búsqueda binaria
        # encuentra el inicio de la zona de precarga sin recorrer todo el tomo
        # en cada evento de desplazamiento.
        low = 0
        high = label_count
        while low < high:
            middle = (low + high) // 2
            label = labels[middle]
            if label.y() + label.height() < preload_top:
                low = middle + 1
            else:
                high = middle

        first_candidate = max(0, low - 1)
        target_indices = []

        for page_index in range(first_candidate, label_count):
            label = labels[page_index]
            page_top = label.y()
            page_bottom = page_top + label.height()

            if page_top > preload_bottom:
                break

            if page_bottom >= preload_top:
                target_indices.append(page_index)

        changed_geometry = False

        # Carga únicamente las páginas cercanas al viewport.
        for page_index in target_indices:
            label = labels[page_index]
            if bool(label.property("continuous_loaded")):
                continue

            try:
                source = self.read_page_pixmap(page_index)
                if source.isNull():
                    raise ValueError("El decodificador devolvió una imagen vacía.")
                self.page_errors.pop(page_index, None)

                ratio = source.width() / max(1, source.height())
                self._continuous_source_sizes[page_index] = (
                    source.width(),
                    source.height()
                )
                target_width, target_height = self._continuous_page_size(
                    page_index,
                    ratio=ratio,
                    source_pixmap=source
                )
                scaled = source.scaled(
                    target_width,
                    target_height,
                    Qt.KeepAspectRatio,
                    self.get_transformation_quality()
                )

                label.setFixedSize(scaled.size())
                label.setPixmap(scaled)
                label.setProperty("continuous_loaded", True)
                self._continuous_loaded_indices.add(page_index)
                changed_geometry = True

            except Exception as exc:
                message = str(exc) or exc.__class__.__name__
                self.page_errors[page_index] = message
                label.setText(
                    f"Página {page_index + 1}\nNo se pudo cargar\n{message}"
                )
                label.setToolTip(
                    "Esta página no pudo leerse. Puedes continuar con la siguiente."
                )
                label.setProperty("continuous_loaded", True)
                # Se registra como cargada para que, al salir de la zona
                # visible, también se libere y pueda reintentarse al regresar.
                self._continuous_loaded_indices.add(page_index)

        # Libera solo las páginas que estaban cargadas y salieron de la zona.
        target_set = set(target_indices)
        for page_index in tuple(self._continuous_loaded_indices - target_set):
            label = labels[page_index]
            label.clear()
            label.setProperty("continuous_loaded", False)
            self._continuous_loaded_indices.discard(page_index)

            ratio = self._get_continuous_page_ratio(page_index)
            width, height = self._continuous_page_size(
                page_index,
                ratio=ratio
            )
            label.setFixedSize(width, height)
            changed_geometry = True

        if changed_geometry:
            old_value = self.image_scroll.verticalScrollBar().value()
            self._update_continuous_container_geometry()
            self.image_scroll.verticalScrollBar().setValue(old_value)
            # El layout acaba de recalcular las posiciones; una segunda pasada
            # ajusta la zona de precarga usando las nuevas coordenadas.
            self._continuous_update_timer.start(0)

        self._sync_current_page_from_scroll()

    def _sync_current_page_from_scroll(self):
        if self._closing or not self.continuous_scroll or not self.continuous_page_labels:
            return

        scroll_top = self.image_scroll.verticalScrollBar().value()
        threshold = scroll_top + 24
        labels = self.continuous_page_labels

        # La coordenada vertical es monótona, así que el índice visible
        # también puede encontrarse con búsqueda binaria.
        low = 0
        high = len(labels)
        while low < high:
            middle = (low + high) // 2
            label = labels[middle]
            if label.y() + label.height() <= threshold:
                low = middle + 1
            else:
                high = middle

        selected = min(low, len(labels) - 1)

        if selected != self.current_page:
            self.current_page = selected
            self.update_controls()

    def _volume_progress_setting_key(self):
        """Clave independiente para conservar el progreso de cada tomo."""
        volume_id = self.volume.get("id")
        if volume_id is None:
            return None
        return f"reading/volume_progress/{volume_id}"

    def _read_saved_progress_page(self):
        """Lee el progreso de SQLite y usa el checkpoint local como respaldo."""
        try:
            saved_page = int(self.volume.get("last_page", 0) or 0)
        except (TypeError, ValueError):
            saved_page = 0

        key = self._volume_progress_setting_key()
        if key:
            try:
                checkpoint = self.settings.value(key, None)
                if checkpoint not in (None, ""):
                    saved_page = int(checkpoint)
            except (TypeError, ValueError):
                pass

        if not self.pages:
            return 0
        return max(0, min(saved_page, len(self.pages) - 1))

    def _store_volume_progress(self, page_index):
        """Guarda una página con índice base cero en SQLite y QSettings."""
        if self._closing or not self.pages:
            return

        try:
            page_index = int(page_index)
        except (TypeError, ValueError):
            page_index = self.current_page

        page_index = max(0, min(page_index, len(self.pages) - 1))

        # IMPORTANTE:
        # En modo de dos páginas, page_index puede ser la última página
        # visible del pliego y se usa únicamente como punto de progreso.
        # current_page debe conservar el índice de la PRIMERA página del
        # pliego actual; modificarlo aquí provoca que, al cerrar el lector,
        # save_progress_now() calcule el siguiente pliego y avance al reabrir.
        # En modo continuo/sencillo, los llamadores ya actualizan current_page
        # antes de guardar, por lo que no es necesario modificarlo aquí.
        self.volume["last_page"] = page_index

        # El checkpoint por tomo permite restaurar la lectura aunque falle
        # temporalmente la escritura de SQLite. Se sincroniza en disco.
        key = self._volume_progress_setting_key()
        if key:
            try:
                self.settings.setValue(key, page_index)
                self.settings.sync()
            except Exception:
                pass

        try:
            self.db.update_volume_progress(
                self.volume["id"],
                page_index,
                len(self.pages)
            )
            if hasattr(self, "page_number_spin"):
                self.page_number_spin.setToolTip(
                    f"Progreso guardado: página {page_index + 1}."
                )
        except Exception as exc:
            if hasattr(self, "page_number_spin"):
                self.page_number_spin.setToolTip(
                    f"No se pudo guardar en la base de datos: {exc}. "
                    f"Se conservó una copia local en la configuración."
                )

    def _save_continuous_progress(self):
        """Guarda la última página visible después de detener el scroll."""
        if self._closing or not self.continuous_scroll or not self.pages:
            return

        # Lee la posición real del scrollbar justo antes de guardar.
        self._sync_current_page_from_scroll()
        self.current_page = max(
            0,
            min(int(self.current_page), len(self.pages) - 1)
        )
        self.update_controls()
        self._store_volume_progress(self.current_page)

    def save_progress_now(self):
        """Fuerza el guardado del progreso al abandonar el lector."""
        if self._closing or not self.pages:
            return

        if self.continuous_scroll:
            self._continuous_update_timer.stop()
            self._continuous_progress_timer.stop()
            self._sync_current_page_from_scroll()
            page_index = self.current_page
        else:
            visible_indices = self.get_visible_page_indices()
            page_index = max(visible_indices) if visible_indices else self.current_page

        self._store_volume_progress(page_index)

    def _rebuild_continuous_layout(self, keep_page=True):
        if self._closing or not self.continuous_scroll:
            return
        if keep_page:
            self._sync_current_page_from_scroll()
        target_page = self.current_page if keep_page else 0
        self._build_continuous_layout()
        self._schedule_deferred_call(
            0,
            lambda page=target_page: self._scroll_continuous_to_page(page)
        )

    # --------------------------------------------------
    # CARGAR PÁGINA SEGÚN FORMATO
    # --------------------------------------------------

    def read_page_data(self, page_index):

        if self.file_format == ".pdf":

            page = self.pdf_document.load_page(
                page_index
            )

            rendered = page.get_pixmap(
                dpi=150,
                alpha=False
            )

            return rendered.tobytes("png")

        page_name = self.pages[page_index]

        return self.archive.read(page_name)

    def get_pdf_render_quality(self):
        """Devuelve el modo de renderizado PDF elegido en Ajustes."""

        quality = str(
            self.settings.value(
                "performance/pdf_render_quality",
                "high"
            )
        ).strip().lower()

        if quality not in ("high", "fast"):
            quality = "high"

        return quality

    def _get_pdf_render_parameters(self, page_index):
        """Calcula una resolución PDF según el tamaño visible y la preferencia."""

        page = self.pdf_document.load_page(page_index)
        rect = page.rect

        viewport = self.image_scroll.viewport().size()
        viewport_width = max(1, viewport.width())
        viewport_height = max(1, viewport.height())

        # El tamaño de renderizado depende del modo de presentación de la
        # página solicitada. Esto también permite precargar páginas del
        # siguiente pliego aunque la página actual sea una portada individual.
        use_double_page = (
            self.double_page
            and not self.continuous_scroll
            and not (self.single_cover and page_index == 0)
        )

        gap = (
            self.image_container_layout.spacing()
            if use_double_page
            else 0
        )

        available_width = max(1, viewport_width - gap - 24)
        page_width = (
            max(1, available_width // 2)
            if use_double_page
            else available_width
        )

        fit_mode = self.get_page_fit()
        render_quality = self.get_pdf_render_quality()

        if self.continuous_scroll:
            if fit_mode == "original":
                scale = (
                    150.0 / 72.0
                    if render_quality == "high"
                    else 96.0 / 72.0
                )
            elif fit_mode == "screen":
                # Ajustar a pantalla también en desplazamiento continuo:
                # calcula la escala para que cada página quepa completa
                # dentro del ancho Y alto visibles, no solo por su ancho.
                fit_scale = min(
                    available_width / max(1.0, rect.width),
                    viewport_height / max(1.0, rect.height)
                )
                scale = fit_scale
            else:
                # "Ajustar al ancho" conserva el desplazamiento vertical.
                scale = page_width / max(1.0, rect.width)
        elif fit_mode == "screen":
            scale = min(
                page_width / max(1.0, rect.width),
                viewport_height / max(1.0, rect.height)
            )
        elif fit_mode == "width":
            scale = page_width / max(1.0, rect.width)
        else:
            # En tamaño original se usa 150 DPI en alta calidad y 96 DPI
            # en modo rápido. La compensación visual en display_page mantiene
            # el mismo tamaño aparente entre ambas opciones.
            scale = (
                150.0 / 72.0
                if render_quality == "high"
                else 96.0 / 72.0
            )

        scale *= self.zoom_factor

        # Alta calidad garantiza como mínimo el detalle equivalente a
        # 150 DPI en los modos de ajuste. Mayor velocidad renderiza solo
        # lo necesario para el tamaño visible.
        if (
            (self.continuous_scroll or fit_mode != "original")
            and render_quality == "high"
        ):
            scale = max(scale, 150.0 / 72.0)

        scale = max(0.05, scale)

        pixel_width = max(1, int(round(rect.width * scale)))
        pixel_height = max(1, int(round(rect.height * scale)))

        # Evita asignaciones enormes con PDFs de dimensiones extremas
        # o con zoom elevado. El límite es por página.
        max_side = 6000
        max_pixels = 10_000_000
        reduction = min(
            1.0,
            max_side / max(pixel_width, pixel_height),
            (max_pixels / max(1, pixel_width * pixel_height)) ** 0.5
        )

        if reduction < 1.0:
            scale *= reduction
            pixel_width = max(1, int(round(rect.width * scale)))
            pixel_height = max(1, int(round(rect.height * scale)))

        return page, scale, pixel_width, pixel_height

    def _cache_pdf_pixmap(self, key, pixmap):
        """Guarda una página PDF en una caché LRU con límite de memoria."""

        if pixmap.isNull():
            return

        estimated_bytes = max(
            1,
            pixmap.width() * pixmap.height() * 4
        )

        old_pixmap = self._pdf_pixmap_cache.pop(key, None)
        if old_pixmap is not None:
            self._pdf_pixmap_cache_bytes -= (
                old_pixmap.width() * old_pixmap.height() * 4
            )

        self._pdf_pixmap_cache[key] = pixmap
        self._pdf_pixmap_cache_bytes += estimated_bytes

        while (
            self._pdf_pixmap_cache_bytes > self._pdf_pixmap_cache_limit
            and len(self._pdf_pixmap_cache) > 1
        ):
            _, removed = self._pdf_pixmap_cache.popitem(last=False)
            self._pdf_pixmap_cache_bytes -= (
                removed.width() * removed.height() * 4
            )

    def _archive_pixmap_cache_key(self, page_index):
        """Clave de caché sensible al tamaño visible, zoom y modo de lectura."""
        viewport = (
            self.image_scroll.viewport().size()
            if hasattr(self, "image_scroll")
            else QSize(0, 0)
        )
        return (
            int(page_index),
            int(viewport.width()),
            int(viewport.height()),
            self.get_page_fit(),
            round(float(self.zoom_factor), 2),
            bool(self.double_page),
            bool(self.single_cover),
            bool(self.continuous_scroll),
        )

    def _get_archive_decode_size(self, page_index, reader):
        """Calcula cuánto necesita decodificarse una página CBZ/CBR.

        En los modos Ajustar a pantalla y Ajustar al ancho, no se decodifica
        una imagen de varios megapíxeles para después mostrarla en una fracción
        de la pantalla. Se conserva el tamaño original cuando corresponde y
        nunca se amplía la resolución de origen durante la decodificación.
        """
        source_size = reader.size()
        if not source_size.isValid():
            return QSize()

        source_width = max(1, source_size.width())
        source_height = max(1, source_size.height())
        self._continuous_source_sizes[page_index] = (
            source_width,
            source_height
        )

        fit_mode = self.get_page_fit()
        if fit_mode == "original":
            return QSize()

        viewport = self.image_scroll.viewport().size()
        viewport_width = max(1, viewport.width())
        viewport_height = max(1, viewport.height())

        if self.continuous_scroll:
            ratio = source_width / source_height
            continuous_width = max(1, viewport_width - 28)
            continuous_height = max(1, viewport_height - 28)

            if fit_mode == "screen":
                fit_width = min(
                    continuous_width,
                    continuous_height * ratio
                )
                target_width = fit_width * self.zoom_factor
                target_height = (fit_width / ratio) * self.zoom_factor
                scale = min(
                    target_width / source_width,
                    target_height / source_height,
                    1.0
                )
            else:  # width: conserva el desplazamiento vertical.
                target_width = continuous_width * self.zoom_factor
                scale = min(target_width / source_width, 1.0)
        else:
            use_double_page = (
                self.double_page
                and not (self.single_cover and page_index == 0)
            )
            gap = (
                self.image_container_layout.spacing()
                if use_double_page
                else 0
            )
            available_width = max(1, viewport_width - gap - 24)
            page_width = (
                max(1, available_width // 2)
                if use_double_page
                else available_width
            )

            if fit_mode == "screen":
                scale = min(
                    page_width / source_width,
                    viewport_height / source_height
                )
            else:  # width: permite desplazamiento vertical.
                scale = page_width / source_width

            scale *= self.zoom_factor
            scale = min(1.0, scale)

        target_width = max(1, int(round(source_width * scale)))
        target_height = max(1, int(round(source_height * scale)))

        # Evita que un zoom muy elevado provoque asignaciones desmesuradas.
        # El límite es equivalente al aplicado por el renderizador PDF.
        max_side = 6000
        max_pixels = 10_000_000
        reduction = min(
            1.0,
            max_side / max(target_width, target_height),
            (max_pixels / max(1, target_width * target_height)) ** 0.5
        )
        if reduction < 1.0:
            target_width = max(1, int(round(target_width * reduction)))
            target_height = max(1, int(round(target_height * reduction)))

        if target_width >= source_width and target_height >= source_height:
            return QSize()
        return QSize(target_width, target_height)

    def _cache_archive_pixmap(self, cache_key, pixmap):
        """Guarda una página CBZ/CBR decodificada sin superar el límite de RAM."""

        if pixmap.isNull():
            return

        estimated_bytes = max(
            1,
            pixmap.width() * pixmap.height() * 4
        )

        # Una sola página mayor que el presupuesto no se almacena en caché.
        if estimated_bytes > self._archive_pixmap_cache_limit:
            return

        old_pixmap = self._archive_pixmap_cache.pop(cache_key, None)
        if old_pixmap is not None:
            self._archive_pixmap_cache_bytes -= (
                old_pixmap.width() * old_pixmap.height() * 4
            )

        self._archive_pixmap_cache[cache_key] = pixmap
        self._archive_pixmap_cache_bytes += estimated_bytes

        while self._archive_pixmap_cache_bytes > self._archive_pixmap_cache_limit:
            _, removed = self._archive_pixmap_cache.popitem(last=False)
            self._archive_pixmap_cache_bytes -= (
                removed.width() * removed.height() * 4
            )

    def _is_page_pixmap_cached(self, page_index):
        """Comprueba si la página ya está preparada para el tamaño actual."""

        if self.file_format == ".pdf":
            _page, _scale, width, height = (
                self._get_pdf_render_parameters(page_index)
            )
            key = (
                page_index,
                width,
                height,
                self.get_pdf_render_quality()
            )
            return key in self._pdf_pixmap_cache

        return self._archive_pixmap_cache_key(page_index) in self._archive_pixmap_cache

    def _schedule_adjacent_page_prefetch(self):
        """Programa la precarga de las próximas páginas visibles."""

        if not hasattr(self, "_page_prefetch_timer"):
            return

        self._page_prefetch_timer.stop()
        self._page_prefetch_queue.clear()

        if self.continuous_scroll or not self.pages:
            return

        visible_indices = self.get_visible_page_indices()
        if not visible_indices:
            return

        first_visible = visible_indices[0]
        last_visible = visible_indices[-1]

        # En doble página se prepara el siguiente pliego completo.
        candidates = (last_visible + 1, last_visible + 2)

        for page_index in candidates:
            if page_index >= len(self.pages):
                continue
            if self._is_page_pixmap_cached(page_index):
                continue
            self._page_prefetch_queue.append(page_index)

        if self._page_prefetch_queue:
            self._page_prefetch_timer.start()

    def _prefetch_next_page(self):
        """Renderiza/decodifica una página por turno para no bloquear en lote."""

        if self.continuous_scroll or not self._page_prefetch_queue:
            self._page_prefetch_queue.clear()
            return

        page_index = self._page_prefetch_queue.pop(0)

        try:
            self.read_page_pixmap(page_index)
        except Exception:
            # La precarga es opcional: un error no debe interrumpir la lectura.
            pass

        # Si una página de archivo es demasiado grande para entrar en caché,
        # no seguir precargando más páginas que tampoco podrán reutilizarse.
        if (
            self.file_format != ".pdf"
            and self._archive_pixmap_cache_key(page_index)
            not in self._archive_pixmap_cache
        ):
            self._page_prefetch_queue.clear()
            return

        if self._page_prefetch_queue:
            self._page_prefetch_timer.start(90)

    def read_page_pixmap(self, page_index):

        if self.file_format == ".pdf":
            page, scale, target_width, target_height = (
                self._get_pdf_render_parameters(page_index)
            )

            cache_key = (
                page_index,
                target_width,
                target_height,
                self.get_pdf_render_quality()
            )

            cached = self._pdf_pixmap_cache.get(cache_key)
            if cached is not None:
                self._pdf_pixmap_cache.move_to_end(cache_key)
                return cached

            rendered = page.get_pixmap(
                matrix=pdf_backend.Matrix(scale, scale),
                colorspace=pdf_backend.csRGB,
                alpha=False
            )

            # Conversión directa PDFium -> QImage -> QPixmap.
            # Evita codificar PNG y volver a decodificarlo en Qt.
            image = QImage(
                rendered.samples,
                rendered.width,
                rendered.height,
                rendered.stride,
                QImage.Format.Format_RGB888
            ).copy()

            pixmap = QPixmap.fromImage(image)

            if pixmap.isNull():
                raise ValueError(
                    f"No se pudo convertir la página PDF {page_index + 1}."
                )

            self._cache_pdf_pixmap(cache_key, pixmap)
            return pixmap

        cache_key = self._archive_pixmap_cache_key(page_index)
        cached = self._archive_pixmap_cache.get(cache_key)
        if cached is not None:
            self._archive_pixmap_cache.move_to_end(cache_key)
            return cached

        image_data = self.read_page_data(page_index)
        buffer = QBuffer()
        buffer.setData(QByteArray(image_data))
        if not buffer.open(QIODevice.OpenModeFlag.ReadOnly):
            raise ValueError(
                f"No se pudo abrir el contenido de la página {page_index + 1}."
            )

        reader = QImageReader(buffer)
        reader.setAutoTransform(True)
        reader.setDecideFormatFromContent(True)

        decode_size = self._get_archive_decode_size(page_index, reader)
        if decode_size.isValid():
            reader.setScaledSize(decode_size)

        image = reader.read()
        if image.isNull():
            detail = reader.errorString() or "Formato de imagen no compatible."
            buffer.close()
            raise ValueError(
                f"No se pudo interpretar la página {page_index + 1}: {detail}"
            )

        buffer.close()
        del buffer, reader, image_data

        pixmap = QPixmap.fromImage(image)
        if pixmap.isNull():
            raise ValueError(
                f"No se pudo convertir la página {page_index + 1}."
            )

        self._cache_archive_pixmap(cache_key, pixmap)
        return pixmap

    def refresh_pdf_page_pixmaps(self, reset_scroll=False):
        """Vuelve a renderizar las páginas visibles a la resolución actual."""

        if self.pdf_document is None or not self.pages:
            return

        if self.continuous_scroll:
            self._rebuild_continuous_layout(keep_page=True)
            return

        visible_indices = self.get_visible_page_indices()
        if not visible_indices:
            return

        self.current_pixmap = self._read_page_pixmap_safe(
            visible_indices[0]
        )

        self.second_pixmap = QPixmap()
        if len(visible_indices) > 1:
            self.second_pixmap = self._read_page_pixmap_safe(
                visible_indices[1]
            )

        self.display_page(reset_scroll=reset_scroll)
        self._schedule_adjacent_page_prefetch()

    def _refresh_pdf_after_resize(self):
        if not self._initial_page_rendered:
            return

        if self.continuous_scroll:
            self._rebuild_continuous_layout(keep_page=True)
        elif (
            self.pdf_document is not None
            and not self.current_pixmap.isNull()
        ):
            self.refresh_pdf_page_pixmaps(reset_scroll=False)

    def _refresh_archive_after_resize(self):
        """Recarga CBZ/CBR usando la resolución del nuevo viewport."""
        if (
            self._closing
            or not self._initial_page_rendered
            or self.file_format not in (".cbz", ".cbr")
        ):
            return

        if self.continuous_scroll:
            self._rebuild_continuous_layout(keep_page=True)
        else:
            self.load_page(self.current_page)

    # --------------------------------------------------
    # RECUPERACIÓN DE PÁGINAS DAÑADAS
    # --------------------------------------------------

    def _create_page_error_pixmap(self, page_index, error):
        """Crea una página de aviso para poder continuar leyendo el tomo."""

        pixmap = QPixmap(560, 790)
        pixmap.fill(QColor("#171a21"))

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QColor("#f0f2f5"))

        title_font = QFont()
        title_font.setPointSize(17)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.drawText(
            QRect(35, 90, 490, 150),
            int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap),
            f"Página {page_index + 1}\nNo se pudo cargar"
        )

        detail_font = QFont()
        detail_font.setPointSize(9)
        painter.setFont(detail_font)
        painter.setPen(QColor("#b7c0cc"))
        detail = str(error).strip() or "El archivo parece estar dañado."
        if len(detail) > 260:
            detail = detail[:257] + "..."
        painter.drawText(
            QRect(55, 270, 450, 300),
            int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap),
            detail
        )
        painter.end()
        return pixmap

    def _read_page_pixmap_safe(self, page_index):
        """Lee una página y, si falla, devuelve un aviso sin detener el lector."""

        try:
            pixmap = self.read_page_pixmap(page_index)
            if pixmap.isNull():
                raise ValueError("El decodificador devolvió una imagen vacía.")
            self.page_errors.pop(page_index, None)
            return pixmap
        except Exception as exc:
            message = str(exc) or exc.__class__.__name__
            self.page_errors[page_index] = message
            return self._create_page_error_pixmap(page_index, message)

    # --------------------------------------------------
    # CARGAR Y MOSTRAR PÁGINA O DOBLE PÁGINA
    # --------------------------------------------------

    def load_page(self, page_index):

        if not self.pages:
            return

        if page_index < 0 or page_index >= len(self.pages):
            return

        if self.continuous_scroll:
            page_index = max(0, min(int(page_index), len(self.pages) - 1))
            self.current_page = page_index

            if not self.continuous_page_labels:
                self._build_continuous_layout()

            self._scroll_continuous_to_page(page_index)
            self.update_controls()
            self._store_volume_progress(page_index)
            return

        page_index = self.normalize_page_index(page_index)
        self.current_page = page_index

        visible_indices = self.get_visible_page_indices()

        # Cada página se recupera por separado. Si un lado de una doble
        # página está dañado, el otro sigue mostrándose con normalidad.
        self.current_pixmap = self._read_page_pixmap_safe(
            visible_indices[0]
        )

        self.second_pixmap = QPixmap()
        if len(visible_indices) > 1:
            self.second_pixmap = self._read_page_pixmap_safe(
                visible_indices[1]
            )

        # GUARDAR PROGRESO: en doble página se guarda la última
        # página visible, no solamente la primera del par.
        progress_page = max(visible_indices)
        self._store_volume_progress(progress_page)

        self.display_page(reset_scroll=True)
        self.update_controls()
        self._schedule_adjacent_page_prefetch()

    # --------------------------------------------------
    # CALIDAD DE ESCALADO
    # --------------------------------------------------

    def get_transformation_quality(self):

        # Los PDF utilizan su propio ajuste de calidad. Así, la opción
        # de miniaturas no altera la nitidez de las páginas PDF.
        if self.file_format == ".pdf":
            return (
                Qt.SmoothTransformation
                if self.get_pdf_render_quality() == "high"
                else Qt.FastTransformation
            )

        # CBZ y CBR conservan el ajuste general de miniaturas.
        quality = str(
            self.settings.value(
                "performance/thumbnail_quality",
                "smooth"
            )
        ).lower()

        if quality == "fast":
            return Qt.FastTransformation

        return Qt.SmoothTransformation

    # --------------------------------------------------
    # MOSTRAR IMAGEN(ES)
    # --------------------------------------------------

    def display_page(self, reset_scroll=False):

        if self.continuous_scroll:
            if not self.continuous_page_labels:
                self._build_continuous_layout()
            else:
                self._update_continuous_container_geometry()
                self._continuous_update_timer.start()
            return

        if self.current_pixmap.isNull():
            return

        # Las políticas deben fijarse ANTES de medir el viewport. Al volver
        # del modo continuo, las barras visibles pueden cambiar su tamaño.
        self._configure_page_scrollbars()
        self.image_scroll.updateGeometry()
        root_layout = self.layout()
        if root_layout is not None:
            root_layout.activate()

        viewport_size = self.image_scroll.viewport().size()

        if (
            viewport_size.width() <= 0
            or viewport_size.height() <= 0
        ):
            return

        horizontal_bar = self.image_scroll.horizontalScrollBar()
        vertical_bar = self.image_scroll.verticalScrollBar()

        horizontal_ratio = (
            horizontal_bar.value()
            / max(1, horizontal_bar.maximum())
        )
        vertical_ratio = (
            vertical_bar.value()
            / max(1, vertical_bar.maximum())
        )

        transformation = self.get_transformation_quality()
        fit_mode = self.get_page_fit()
        pixmaps = [self.current_pixmap]

        if (
            self.double_page
            and not self.second_pixmap.isNull()
        ):
            pixmaps.append(self.second_pixmap)

        gap = self.image_container_layout.spacing() if len(pixmaps) == 2 else 0
        available_width = max(1, viewport_size.width() - gap)
        native_total_width = sum(pixmap.width() for pixmap in pixmaps)
        native_max_height = max(pixmap.height() for pixmap in pixmaps)

        if fit_mode == "screen":
            base_scale = min(
                available_width / max(1, native_total_width),
                viewport_size.height() / max(1, native_max_height)
            )

        elif fit_mode == "width":
            base_scale = (
                available_width / max(1, native_total_width)
            )

        else:
            base_scale = 1.0

        scale = max(0.01, base_scale * self.zoom_factor)

        # El modo rápido del PDF original renderiza a 96 DPI para reducir
        # el trabajo. Compensamos la escala visual para conservar el mismo
        # tamaño aparente que el modo de alta calidad (150 DPI).
        if (
            fit_mode == "original"
            and self.file_format == ".pdf"
            and self.get_pdf_render_quality() == "fast"
        ):
            scale *= 150.0 / 96.0

        scaled_pixmaps = []
        for pixmap in pixmaps:
            target_width = max(1, round(pixmap.width() * scale))
            target_height = max(1, round(pixmap.height() * scale))

            if (
                target_width == pixmap.width()
                and target_height == pixmap.height()
            ):
                scaled = pixmap
            else:
                scaled = pixmap.scaled(
                    target_width,
                    target_height,
                    Qt.KeepAspectRatio,
                    transformation
                )

            scaled_pixmaps.append(scaled)

        # Orden visual: en RTL la primera página del par queda a la derecha.
        self.image_container_layout.removeWidget(self.image_label)
        self.image_container_layout.removeWidget(self.second_image_label)

        self.image_label.clear()
        self.second_image_label.clear()

        first_scaled = scaled_pixmaps[0]
        self.image_label.setPixmap(first_scaled)
        self.image_label.setFixedSize(first_scaled.size())
        self.image_label.show()

        if len(scaled_pixmaps) == 2:
            second_scaled = scaled_pixmaps[1]
            self.second_image_label.setPixmap(second_scaled)
            self.second_image_label.setFixedSize(second_scaled.size())
            self.second_image_label.show()

            if self.reading_direction == "rtl":
                self.image_container_layout.addWidget(
                    self.second_image_label
                )
                self.image_container_layout.addWidget(
                    self.image_label
                )
            else:
                self.image_container_layout.addWidget(
                    self.image_label
                )
                self.image_container_layout.addWidget(
                    self.second_image_label
                )

            container_width = (
                first_scaled.width()
                + second_scaled.width()
                + gap
            )
            container_height = max(
                first_scaled.height(),
                second_scaled.height()
            )

        else:
            self.second_image_label.hide()
            self.image_container_layout.addWidget(
                self.image_label
            )
            container_width = first_scaled.width()
            container_height = first_scaled.height()

        self.image_container_layout.invalidate()
        self.image_container.setFixedSize(
            max(1, container_width),
            max(1, container_height)
        )

        self.image_scroll.setAlignment(Qt.AlignCenter)

        if reset_scroll:
            horizontal_bar.setValue(0)
            vertical_bar.setValue(0)
        else:
            horizontal_bar.setValue(
                round(horizontal_ratio * horizontal_bar.maximum())
            )
            vertical_bar.setValue(
                round(vertical_ratio * vertical_bar.maximum())
            )

    # --------------------------------------------------
    # ZOOM CON RUEDA DEL RATÓN
    # --------------------------------------------------

    def eventFilter(self, watched, event):
        if (
            event.type() == QEvent.Wheel
            and event.modifiers() & Qt.ControlModifier
        ):
            delta = event.angleDelta().y()

            if delta > 0:
                self.zoom_in()
            elif delta < 0:
                self.zoom_out()

            event.accept()
            return True

        return super().eventFilter(watched, event)

    # --------------------------------------------------
    # CAMBIAR DIRECCIÓN DE LECTURA
    # --------------------------------------------------

    def _reorder_visible_spread(self):
        """Cambia el orden de un pliego sin recalcular el tamaño de las páginas.

        El cambio RTL/LTR solo altera qué página queda a cada lado. Volver a
        llamar display_page() recalculaba la escala con el viewport del mismo
        instante en que se reconstruía la barra inferior y podía introducir
        una diferencia de unos píxeles. Reordenar los QLabel ya escalados
        conserva exactamente el zoom y las dimensiones actuales.
        """
        if (
            self.continuous_scroll
            or not self.double_page
            or self.second_pixmap.isNull()
        ):
            return

        layout = self.image_container_layout
        horizontal_bar = self.image_scroll.horizontalScrollBar()
        vertical_bar = self.image_scroll.verticalScrollBar()
        horizontal_value = horizontal_bar.value()
        vertical_value = vertical_bar.value()
        container_size = self.image_container.size()

        layout.removeWidget(self.image_label)
        layout.removeWidget(self.second_image_label)

        if self.reading_direction == "rtl":
            layout.addWidget(self.second_image_label)
            layout.addWidget(self.image_label)
        else:
            layout.addWidget(self.image_label)
            layout.addWidget(self.second_image_label)

        # No se modifica setFixedSize() ni los pixmaps: solo cambia su orden.
        layout.invalidate()
        layout.activate()
        self.image_container.setFixedSize(container_size)
        self.image_container.updateGeometry()
        self.image_container.update()

        horizontal_bar.setValue(horizontal_value)
        vertical_bar.setValue(vertical_value)

    def toggle_reading_direction(self):

        if self.continuous_scroll:
            return

        if self.reading_direction == "rtl":
            self.reading_direction = "ltr"
        else:
            self.reading_direction = "rtl"

        self.settings.setValue(
            "reading/direction",
            self.reading_direction
        )

        self.update_direction_controls()
        self._reorder_visible_spread()
        self.setFocus()

    # --------------------------------------------------
    # ACTUALIZAR CONTROLES DE DIRECCIÓN
    # --------------------------------------------------

    def update_direction_controls(self):
        """Actualiza los controles según el modo de lectura activo."""

        # Retirar los elementos de la distribución anterior sin cambiar
        # el padre de los widgets. QWidget.setParent(None) los convierte
        # temporalmente en ventanas independientes; al cambiar RTL/LTR
        # eso provoca que los botones aparezcan como pequeñas ventanas
        # durante un instante. takeAt() basta para quitar cada elemento
        # del layout y permite volver a insertarlo conservando su padre.
        while self.controls_layout.count():
            self.controls_layout.takeAt(0)

        if self.continuous_scroll:
            # El desplazamiento continuo no necesita dirección RTL/LTR
            # ni botones de página anterior/siguiente.
            self.direction_button.hide()
            self.previous_button.hide()
            self.next_button.hide()

            # Se conserva el salto directo a una página específica.
            self.controls_layout.addStretch(1)
            self.controls_layout.addWidget(self.page_number_spin)
            self.controls_layout.addStretch(1)

        else:
            self.direction_button.show()
            self.previous_button.show()
            self.next_button.show()

            if self.reading_direction == "rtl":
                self.direction_button.setText("Dirección: RTL")
                self.direction_button.setToolTip(
                    "Dirección japonesa: derecha a izquierda. "
                    "Pulsa para cambiar a LTR."
                )
                self.next_button.setToolTip(
                    "Página siguiente · dirección japonesa"
                )
                self.previous_button.setToolTip(
                    "Página anterior · dirección japonesa"
                )

                self.controls_layout.addStretch(1)
                self.controls_layout.addWidget(self.next_button)
                self.controls_layout.addWidget(self.page_number_spin)
                self.controls_layout.addWidget(self.previous_button)
                self.controls_layout.addStretch(1)
            else:
                self.direction_button.setText("Dirección: LTR")
                self.direction_button.setToolTip(
                    "Dirección occidental: izquierda a derecha. "
                    "Pulsa para cambiar a RTL."
                )
                self.previous_button.setToolTip("Página anterior")
                self.next_button.setToolTip("Página siguiente")

                self.controls_layout.addStretch(1)
                self.controls_layout.addWidget(self.previous_button)
                self.controls_layout.addWidget(self.page_number_spin)
                self.controls_layout.addWidget(self.next_button)
                self.controls_layout.addStretch(1)

        self.update_controls()
        self.update_view_buttons()

    # --------------------------------------------------
    # ACTUALIZAR CONTROLES
    # --------------------------------------------------

    def update_controls(self):

        total = len(self.pages)

        visible_indices = self.get_visible_page_indices()

        if len(visible_indices) == 2:
            self.page_label.setText(
                f"Páginas {visible_indices[0] + 1}–"
                f"{visible_indices[1] + 1} / {total}"
            )
        elif visible_indices:
            self.page_label.setText(
                f"Página {visible_indices[0] + 1} / {total}"
            )
        else:
            self.page_label.setText(
                f"Página 0 / {total}"
            )

        self.previous_button.setEnabled(
            self.current_page > 0
        )

        self.next_button.setEnabled(
            bool(visible_indices)
            and visible_indices[-1] < total - 1
        )

        self.update_page_navigation()

    # --------------------------------------------------
    # NAVEGACIÓN
    # --------------------------------------------------

    def next_page(self):

        if self.continuous_scroll:
            target_page = min(len(self.pages) - 1, self.current_page + 1)
            if target_page != self.current_page:
                self.load_page(target_page)
            return

        visible_indices = self.get_visible_page_indices()
        if not visible_indices:
            return

        target_page = visible_indices[-1] + 1

        if target_page < len(self.pages):
            self.load_page(target_page)

    def previous_page(self):

        if self.continuous_scroll:
            target_page = max(0, self.current_page - 1)
            if target_page != self.current_page:
                self.load_page(target_page)
            return

        if self.current_page <= 0:
            return

        if self.double_page:
            if self.single_cover and self.current_page == 1:
                target_page = 0
            else:
                target_page = max(
                    0,
                    self.current_page - 2
                )
        else:
            target_page = self.current_page - 1

        self.load_page(target_page)

    # --------------------------------------------------
    # TECLADO
    # --------------------------------------------------

    def keyPressEvent(self, event):

        key = event.key()

        if key == Qt.Key_Right:

            if self.reading_direction == "rtl":
                self.previous_page()
            else:
                self.next_page()

        elif key == Qt.Key_Left:

            if self.reading_direction == "rtl":
                self.next_page()
            else:
                self.previous_page()

        elif key == Qt.Key_PageDown:
            self.next_page()

        elif key == Qt.Key_PageUp:
            self.previous_page()

        elif key == Qt.Key_Home:
            self.load_page(0)

        elif key == Qt.Key_End:
            self.load_page(len(self.pages) - 1)

        elif key == Qt.Key_Escape:
            self.back_requested.emit()

        else:
            super().keyPressEvent(event)

    # --------------------------------------------------
    # MOSTRAR LECTOR
    # --------------------------------------------------

    def showEvent(self, event):

        super().showEvent(event)

        if not self._initial_page_rendered:
            self._schedule_initial_page_render()

    # --------------------------------------------------
    # REDIMENSIONAMIENTO
    # --------------------------------------------------

    def resizeEvent(self, event):

        super().resizeEvent(event)

        if self.continuous_scroll:
            timer = getattr(self, "_pdf_resize_timer", None)
            if timer is not None:
                timer.start()
        else:
            self.display_page(
                reset_scroll=False
            )
            if self.file_format in (".cbz", ".cbr"):
                timer = getattr(self, "_archive_resize_timer", None)
                if timer is not None:
                    timer.start()

        if (
            self.file_format == ".pdf"
            and self.pdf_document is not None
            and self._initial_page_rendered
            and not self.continuous_scroll
        ):
            self._pdf_resize_timer.start()

    # --------------------------------------------------
    # CERRAR RECURSOS
    # --------------------------------------------------

    def close_archive(self):

        # Puede llamarse desde MainWindow y después nuevamente desde closeEvent.
        if self._closing:
            return

        # Guardar primero mientras los widgets y el documento siguen vivos.
        # También cubre el modo por páginas y cualquier salida por el botón
        # Volver o por el cierre de la ventana principal.
        self.save_progress_now()

        # Marcar el lector como cerrado y cancelar callbacks diferidos antes
        # de cerrar documentos o permitir que Qt destruya image_scroll.
        self._closing = True
        self._cancel_deferred_calls()

        for timer_name in (
            "_continuous_update_timer",
            "_continuous_progress_timer",
            "_pdf_resize_timer",
            "_archive_resize_timer",
            "_page_prefetch_timer",
        ):
            timer = getattr(self, timer_name, None)
            if timer is not None:
                try:
                    timer.stop()
                except RuntimeError:
                    pass

        if self.archive is not None:
            self.archive.close()
            self.archive = None

        if self.pdf_document is not None:
            self.pdf_document.close()
            self.pdf_document = None

        if hasattr(self, "_page_prefetch_timer"):
            self._page_prefetch_timer.stop()
        if hasattr(self, "_page_prefetch_queue"):
            self._page_prefetch_queue.clear()

        # Libera también las referencias que QLabel y los atributos del lector
        # mantienen fuera de las cachés LRU. Esto evita que un tomo grande deje
        # decenas de MB retenidos mientras se reconstruye la ficha del manga.
        for label in getattr(self, "continuous_page_labels", []):
            try:
                layout = getattr(self, "image_container_layout", None)
                if layout is not None:
                    layout.removeWidget(label)
                label.clear()
                label.deleteLater()
            except RuntimeError:
                pass

        self.continuous_page_labels = []
        self._continuous_loaded_indices.clear()

        for label_name in ("image_label", "second_image_label"):
            label = getattr(self, label_name, None)
            if label is not None:
                try:
                    label.clear()
                    label.hide()
                except RuntimeError:
                    pass

        self.current_pixmap = QPixmap()
        self.second_pixmap = QPixmap()
        self._pdf_pixmap_cache.clear()
        self._pdf_pixmap_cache_bytes = 0
        self._archive_pixmap_cache.clear()
        self._archive_pixmap_cache_bytes = 0
        self._continuous_source_sizes.clear()
        self._page_prefetch_queue.clear()
        self.page_errors.clear()
        self.pages.clear()

    def closeEvent(self, event):

        # close_archive centraliza el guardado final para cubrir tanto el
        # cierre normal como el regreso a la ficha desde MainWindow.
        self.close_archive()
        super().closeEvent(event)
