
import re
import sys
import weakref
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import (
    Qt, Signal, QObject, QRunnable, QThread, QThreadPool, QSettings, QTimer,
    QSize, QUrl, QPropertyAnimation, QEasingCurve
)
from PySide6.QtGui import (
    QDesktopServices,
    QIcon,
    QPixmap,
    QImage,
    QPainterPath,
    QRegion,
    QPixmapCache,
    QImageReader,
)
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QFrame,
    QLabel,
    QPushButton,
    QLineEdit,
    QScrollArea,
    QGridLayout,
    QMessageBox,
    QDialog,
    QMenu,
    QSizePolicy,
    QGraphicsBlurEffect,
    QGraphicsOpacityEffect,
    QStackedLayout,
    QFileDialog,
    QInputDialog,
    QProgressBar,
)

from .settings_page import SettingsPage
from ..native_window_theme import apply_native_titlebar_theme
from ..version import APP_VERSION
from ..updater import check_latest_release, UpdateCheckError
from ..i18n import set_language
from .backups import create_backup_archive, get_backup_directories
from .styles import APP_STYLE, get_app_style
from .add_manga_dialog import AddMangaDialog
from .reader import MangaReaderWidget
from ..covers import (
    store_cover,
    delete_managed_cover,
    extract_archive_cover,
    cleanup_orphaned_managed_covers,
)


def _branding_asset_path(filename):
    """Obtiene recursos de marca desde el código fuente o el bundle PyInstaller."""
    bundle_root = getattr(sys, "_MEIPASS", None)
    base_path = (
        Path(bundle_root)
        if bundle_root
        else Path(__file__).resolve().parents[2]
    )
    return base_path / "assets" / "branding" / filename


STATUS_LABELS = {
    "planned": "Pendiente",
    "reading": "Leyendo",
    "completed": "Completado",
    "paused": "En pausa",
}

SECTION_LABELS = {
    "Biblioteca": "📚  Mi biblioteca",
    "Leyendo": "📖  Leyendo ahora",
    "Favoritos": "⭐  Mis favoritos",
    "Configuración": "⚙️  Ajustes",
}


# ==================================================
# MINIATURAS
# ==================================================

def _thumbnail_info(path, size, settings=None):
    """Devuelve la información estable necesaria para cargar una miniatura."""
    if not path or size.width() <= 0 or size.height() <= 0:
        return None

    image_path = Path(path)
    if not image_path.is_file():
        return None

    cache_enabled = True
    quality = "smooth"
    if settings is not None:
        cache_enabled = settings.value(
            "performance/cache_enabled", True, type=bool
        )
        quality = str(
            settings.value("performance/thumbnail_quality", "smooth")
        ).lower().strip()

    if quality not in ("smooth", "fast"):
        quality = "smooth"

    try:
        stat = image_path.stat()
        resolved_path = str(image_path.resolve())
        modified = stat.st_mtime_ns
        file_size = stat.st_size
    except OSError:
        return None

    decode_factor = 3 if quality == "smooth" else 1
    cache_key = (
        f"TheMangaReader:thumb_async_v1:{resolved_path}:{modified}:"
        f"{file_size}:{size.width()}x{size.height()}:"
        f"{quality}:{decode_factor}"
    )

    return {
        "path": str(image_path),
        "quality": quality,
        "decode_factor": decode_factor,
        "cache_key": cache_key,
        "cache_enabled": bool(cache_enabled),
        "size": QSize(size),
    }


def load_thumbnail(path, size, settings=None):
    """Carga síncrona para fichas y miniaturas puntuales fuera de la biblioteca."""
    info = _thumbnail_info(path, size, settings)
    if info is None:
        return QPixmap()

    cache_key = info["cache_key"]
    if info["cache_enabled"]:
        cached = QPixmap()
        if QPixmapCache.find(cache_key, cached):
            return cached

    try:
        reader = QImageReader(info["path"])
        reader.setAutoTransform(True)
        source_size = reader.size()
        if source_size.isValid():
            decode_box = QSize(
                size.width() * info["decode_factor"],
                size.height() * info["decode_factor"]
            )
            decode_size = source_size.scaled(
                decode_box, Qt.KeepAspectRatio
            )
            if decode_size.isValid() and decode_size != source_size:
                reader.setScaledSize(decode_size)

        image = reader.read()
        if image.isNull():
            return QPixmap()

        final_size = image.size().scaled(size, Qt.KeepAspectRatio)
        if image.size() != final_size:
            transform = (
                Qt.SmoothTransformation
                if info["quality"] == "smooth"
                else Qt.FastTransformation
            )
            image = image.scaled(
                final_size, Qt.KeepAspectRatio, transform
            )

        pixmap = QPixmap.fromImage(image)
        if not pixmap.isNull() and info["cache_enabled"]:
            QPixmapCache.insert(cache_key, pixmap)
        return pixmap
    except Exception:
        return QPixmap()


class _ThumbnailWorkerSignals(QObject):
    finished = Signal(int, str, QImage, str)


class _ThumbnailWorker(QRunnable):
    """Decodifica una imagen en un hilo de trabajo y devuelve un QImage."""

    def __init__(self, request_id, info):
        super().__init__()
        self.request_id = request_id
        self.info = info
        self.signals = _ThumbnailWorkerSignals()

    def run(self):
        image = QImage()
        error = ""
        try:
            reader = QImageReader(self.info["path"])
            reader.setAutoTransform(True)
            source_size = reader.size()
            if source_size.isValid():
                target = self.info["size"]
                decode_box = QSize(
                    target.width() * self.info["decode_factor"],
                    target.height() * self.info["decode_factor"]
                )
                decode_size = source_size.scaled(
                    decode_box, Qt.KeepAspectRatio
                )
                if decode_size.isValid() and decode_size != source_size:
                    reader.setScaledSize(decode_size)

            image = reader.read()
            if image.isNull():
                error = reader.errorString() or "No se pudo decodificar la imagen."
            else:
                target = self.info["size"]
                final_size = image.size().scaled(
                    target, Qt.KeepAspectRatio
                )
                if image.size() != final_size:
                    transform = (
                        Qt.SmoothTransformation
                        if self.info["quality"] == "smooth"
                        else Qt.FastTransformation
                    )
                    image = image.scaled(
                        final_size, Qt.KeepAspectRatio, transform
                    )
        except Exception as exc:
            error = str(exc)
            image = QImage()

        self.signals.finished.emit(
            self.request_id,
            self.info["cache_key"],
            image,
            error
        )


# ==================================================
# TARJETA DE MANGA
# ==================================================

class MangaCard(QFrame):
    clicked = Signal(int)
    delete_requested = Signal(int)
    favorite_requested = Signal(int, bool)

    def __init__(
        self,
        manga,
        parent=None,
        card_size="medium",
        settings=None
    ):
        super().__init__(parent)

        self.manga_id = manga["id"]
        self.is_favorite = bool(manga.get("is_favorite", 0))

        self.setObjectName("MangaCard")
        self.setCursor(Qt.PointingHandCursor)

        dimensions = {
            "small": (165, 300, 145, 200),
            "medium": (190, 340, 170, 235),
            "large": (220, 390, 200, 275),
        }

        card_width, card_height, cover_width, cover_height = (
            dimensions.get(card_size, dimensions["medium"])
        )

        self.setFixedSize(card_width, card_height)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 9, 9, 11)
        layout.setSpacing(7)

        cover = QLabel()
        cover.setObjectName("CoverPlaceholder")
        cover.setFixedSize(cover_width, cover_height)
        cover.setAlignment(Qt.AlignCenter)
        self.cover_label = cover
        self.thumbnail_info = _thumbnail_info(
            manga.get("cover_path") or "", cover.size(), settings
        )
        cover.setProperty("missing", self.thumbnail_info is None)
        self.thumbnail_loaded = False
        # Las tarjetas de páginas ocultas pueden suspender sus pixmaps para
        # mantener acotado el uso de memoria sin destruir la cuadrícula.
        self.thumbnail_suspended = False

        if self.thumbnail_info is None:
            cover.setText("NO COVER\n\n＋")
        elif self.thumbnail_info["cache_enabled"]:
            cached = QPixmap()
            if QPixmapCache.find(
                self.thumbnail_info["cache_key"], cached
            ):
                cover.setPixmap(cached)
                self.thumbnail_loaded = True
            else:
                cover.setText("CARGANDO...")
        else:
            cover.setText("CARGANDO...")

        layout.addWidget(cover, alignment=Qt.AlignCenter)

        title_row = QHBoxLayout()
        title_row.setSpacing(5)

        title = QLabel(manga["title"])
        title.setObjectName("CardTitle")
        title.setWordWrap(True)
        title.setMaximumHeight(40)

        title_row.addWidget(title, 1)

        if self.is_favorite:
            star = QLabel("★")
            star.setToolTip("Este manga está en favoritos")
            star.setAlignment(Qt.AlignTop | Qt.AlignRight)
            star.setStyleSheet("""
                color: #F5C542;
                font-size: 17pt;
                font-weight: 800;
                background: transparent;
                border: none;
            """)
            title_row.addWidget(star, 0, Qt.AlignTop)

        layout.addLayout(title_row)

        author = QLabel(manga.get("author") or "Autor sin especificar")
        author.setObjectName("Muted")
        author.setWordWrap(True)
        author.setMaximumHeight(20)
        layout.addWidget(author)

        status_text = STATUS_LABELS.get(
            manga.get("status"), "Pendiente"
        )

        volume_count = int(manga.get("volume_count", 0) or 0)
        volume_word = "tomo" if volume_count == 1 else "tomos"

        pages_total = int(manga.get("pages_total", 0) or 0)
        progress = float(manga.get("progress_percent", 0) or 0)

        status_content = (
            f"{status_text}  ·  {volume_count} {volume_word}"
        )

        if pages_total > 0:
            status_content += f"  ·  {progress:.2f}%"

        status = QLabel(status_content)
        status.setWordWrap(True)
        status.setObjectName("StatusTag")
        self.status_label = status

        layout.addWidget(status)
        layout.addStretch()

    def update_reading_summary(self, manga):
        """Actualiza solo el progreso, sin reconstruir la tarjeta."""
        status_text = STATUS_LABELS.get(
            manga.get("status"), "Pendiente"
        )
        volume_count = int(manga.get("volume_count", 0) or 0)
        volume_word = "tomo" if volume_count == 1 else "tomos"
        pages_total = int(manga.get("pages_total", 0) or 0)
        progress = float(manga.get("progress_percent", 0) or 0)

        text = f"{status_text}  ·  {volume_count} {volume_word}"
        if pages_total > 0:
            text += f"  ·  {progress:.2f}%"
        self.status_label.setText(text)

    def _set_cover_missing_state(self, missing):
        """Actualiza el estilo dinámico del recuadro de portada."""
        missing = bool(missing)
        if self.cover_label.property("missing") == missing:
            return

        self.cover_label.setProperty("missing", missing)
        style = self.cover_label.style()
        style.unpolish(self.cover_label)
        style.polish(self.cover_label)
        self.cover_label.update()

    def set_thumbnail_pixmap(self, pixmap):
        if pixmap is None or pixmap.isNull():
            self.show_missing_thumbnail()
            return
        self._set_cover_missing_state(False)
        self.cover_label.setText("")
        self.cover_label.setPixmap(pixmap)
        self.thumbnail_loaded = True

    def show_missing_thumbnail(self):
        self._set_cover_missing_state(True)
        self.cover_label.setPixmap(QPixmap())
        self.cover_label.setText("NO COVER\n\n＋")
        self.thumbnail_loaded = False

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.manga_id)

        super().mousePressEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)

        new_state = not self.is_favorite
        favorite_text = (
            "⭐  Quitar de favoritos"
            if self.is_favorite
            else "⭐  Añadir a favoritos"
        )

        favorite_action = menu.addAction(favorite_text)
        menu.addSeparator()
        delete_action = menu.addAction("🗑️  Eliminar manga")

        selected = menu.exec(event.globalPos())

        if selected == favorite_action:
            self.favorite_requested.emit(
                self.manga_id, new_state
            )
        elif selected == delete_action:
            self.delete_requested.emit(self.manga_id)


# ==================================================
# PORTADA DIFUMINADA
# ==================================================

class BlurredCoverLabel(QLabel):
    def __init__(self, pixmap, blur_radius=16, parent=None):
        super().__init__(parent)

        self.source_pixmap = pixmap
        self.setAlignment(Qt.AlignCenter)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

        if blur_radius > 0:
            blur = QGraphicsBlurEffect(self)
            blur.setBlurRadius(blur_radius)
            self.setGraphicsEffect(blur)

    def resizeEvent(self, event):
        if (
            not self.source_pixmap.isNull()
            and self.width() > 0
            and self.height() > 0
        ):
            scaled = self.source_pixmap.scaled(
                self.size(),
                Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation
            )

            x = max(0, (scaled.width() - self.width()) // 2)
            y = max(0, (scaled.height() - self.height()) // 2)

            self.setPixmap(
                scaled.copy(x, y, self.width(), self.height())
            )

        super().resizeEvent(event)


# ==================================================
# CONTENEDORES Y FILAS CLICABLES
# ==================================================

class RoundedHeroFrame(QFrame):
    def resizeEvent(self, event):
        super().resizeEvent(event)

        path = QPainterPath()
        path.addRoundedRect(self.rect(), 9.0, 9.0)

        self.setMask(
            QRegion(path.toFillPolygon().toPolygon())
        )


class ClickableVolumeRow(QFrame):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()

        super().mousePressEvent(event)




class UpdateCheckWorker(QThread):
    """Queries GitHub Releases without blocking the GUI thread."""

    result_ready = Signal(object)

    def __init__(self, current_version, parent=None):
        super().__init__(parent)
        self.current_version = str(current_version)

    def run(self):
        try:
            result = check_latest_release(self.current_version)
        except UpdateCheckError as exc:
            result = {"status": "error", "error": str(exc)}
        except Exception as exc:
            result = {"status": "error", "error": str(exc)}
        self.result_ready.emit(result)


class AutomaticBackupWorker(QThread):
    """Crea un respaldo automático sin bloquear la interfaz."""

    def __init__(self, data_dir, db_path, destination, parent=None):
        super().__init__(parent)
        self.data_dir = Path(data_dir)
        self.db_path = Path(db_path)
        self.destination = Path(destination)
        self.result = None
        self.error = ""

    def run(self):
        try:
            self.result = create_backup_archive(
                self.data_dir,
                self.db_path,
                self.destination
            )

            if (
                not self.destination.is_file()
                or self.destination.stat().st_size <= 0
            ):
                raise RuntimeError(
                    "El módulo de respaldos no generó un archivo válido."
                )

        except Exception as exc:
            self.error = str(exc)


# ==================================================
# VENTANA PRINCIPAL
# ==================================================

class MainWindow(QMainWindow):

    def __init__(self, db, data_dir):
        super().__init__()

        self.db = db
        self.data_dir = data_dir


        # Carga asíncrona y limitada de miniaturas. Solo dos decodificaciones
        # simultáneas para evitar saturar CPU, disco y memoria.
        self._thumbnail_pool = QThreadPool(self)
        self._thumbnail_pool.setMaxThreadCount(2)
        self._thumbnail_pool.setExpiryTimeout(30000)
        self._thumbnail_pending = deque()
        self._thumbnail_active = 0
        self._thumbnail_generation = 0
        self._thumbnail_request_serial = 0
        self._thumbnail_jobs = {}

        # Límite global de caché de miniaturas: 64 MiB.
        # Qt libera entradas antiguas automáticamente al alcanzar el límite.
        QPixmapCache.setCacheLimit(64 * 1024)

        self.current_section = "Biblioteca"
        self.selected_manga_id = None
        self.settings_category_index = 0
        self.active_reader = None
        # Carga progresiva de la biblioteca
        self._library_records = []
        self._library_snapshot = []
        self._library_next_index = 0
        self._library_grid = None
        self._library_columns = 5
        self._library_card_size = "medium"
        self._library_count_label = None

        # La biblioteca permanece montada mientras se abre una ficha o un tomo.
        # Así se conservan tarjetas, miniaturas ya cargadas y posición de scroll.
        self._cached_library_page_items = None
        self._cached_library_context = None
        self._cached_library_cards = []

        # Presupuesto para imágenes retenidas en páginas ocultas. Las tarjetas
        # y su posición se conservan, pero sus pixmaps se liberan al superar
        # este límite y se vuelven a obtener de QPixmapCache al regresar.
        self._hidden_thumbnail_memory_limit = 48 * 1024 * 1024

        # Conserva una cuadrícula independiente para Biblioteca, Favoritos y
        # Leyendo. Así cambiar de pestaña no destruye tarjetas ni miniaturas.
        self._section_page_cache = {}

        self._library_load_timer = QTimer(self)
        self._library_load_timer.setSingleShot(True)
        self._library_load_timer.timeout.connect(
            self.load_next_library_batch
        )

        # Mostrar el indicador solo si la carga tarda más de 300 ms
        self._library_indicator_visible = False

        self._library_indicator_timer = QTimer(self)
        self._library_indicator_timer.setSingleShot(True)
        self._library_indicator_timer.timeout.connect(
            self.show_library_loading_indicator
        )

        # Evita reconstruir la biblioteca por cada tecla escrita.
        self._library_search_timer = QTimer(self)
        self._library_search_timer.setSingleShot(True)
        self._library_search_timer.setInterval(180)
        self._library_search_timer.timeout.connect(self.refresh_library)

        self.settings = QSettings(
            "TheMangaReader",
            "TheMangaReader"
        )

        self._update_worker = None
        self._update_checking = False
        self._update_status = (
            "La comprobación automática se ejecutará al iniciar la aplicación."
        )

        self.full_window_reading = self.settings.value(
            "reader/full_window", False, type=bool
        )

        self.setWindowTitle("The Manga Reader")
        self.brand_logo = None
        self._brand_logo_opacity_effect = None
        self._brand_logo_animation = None
        self._brand_logo_animation_serial = 0
        self._brand_logo_current_name = None
        self._brand_logo_target_name = None
        self._brand_logo_intro_pending = True
        self._theme_transition_overlay = None
        self._theme_transition_effect = None
        self._theme_transition_animation = None
        self.update_branding_for_theme(animate=False)
        self.resize(1440, 900)
        self.setMinimumSize(1050, 680)

        self.apply_appearance_settings()
        self.build_ui()
        self.update_branding_for_theme()
        # Prepara las primeras filas antes de que la ventana se muestre.
        # Así el primer fotograma ya contiene tarjetas y una altura de contenido
        # estable; las siguientes tarjetas siguen cargándose progresivamente.
        self.refresh_library(startup=True)

        # La limpieza de portadas huérfanas se difiere ligeramente para que
        # no retrase la primera presentación de la biblioteca.
        self._orphan_cover_cleanup_timer = QTimer(self)
        self._orphan_cover_cleanup_timer.setSingleShot(True)
        self._orphan_cover_cleanup_timer.timeout.connect(
            self.cleanup_orphaned_covers
        )
        self._orphan_cover_cleanup_timer.start(1500)

        # Respaldos automáticos: una comprobación inicial y revisiones periódicas.
        self._auto_backup_worker = None

        self._auto_backup_start_timer = QTimer(self)
        self._auto_backup_start_timer.setSingleShot(True)
        self._auto_backup_start_timer.timeout.connect(
            self.check_automatic_backup
        )
        self._auto_backup_start_timer.start(7000)

        self._auto_backup_check_timer = QTimer(self)
        self._auto_backup_check_timer.setInterval(30 * 60 * 1000)
        self._auto_backup_check_timer.timeout.connect(
            self.check_automatic_backup
        )
        self._auto_backup_check_timer.start()

        # Las consultas de actualización se retrasan para no competir con la
        # carga inicial de la biblioteca ni con el primer respaldo automático.
        self._auto_update_timer = QTimer(self)
        self._auto_update_timer.setSingleShot(True)
        self._auto_update_timer.timeout.connect(
            self.check_updates_automatically
        )
        self._auto_update_timer.start(12000)


    # --------------------------------------------------
    # ACTUALIZACIONES
    # --------------------------------------------------

    def _update_delay_until_due(self, key, interval_seconds):
        raw_value = str(self.settings.value(key, "") or "").strip()
        if not raw_value:
            return 0

        try:
            previous = datetime.fromisoformat(raw_value)
            if previous.tzinfo is None:
                previous = previous.astimezone()
            age = (datetime.now().astimezone() - previous).total_seconds()
            if age < 0:
                return int(interval_seconds * 1000)
            remaining = max(0.0, interval_seconds - age)
            return int(remaining * 1000)
        except (TypeError, ValueError, OverflowError):
            return 0

    def check_updates_automatically(self):
        """Check after startup, then keep the 24-hour schedule while open."""
        worker = self._update_worker
        if worker is not None and worker.isRunning():
            self._auto_update_timer.start(60 * 60 * 1000)
            return

        # Successful checks are cached for 24 hours. Failed attempts are
        # retried after six hours to avoid hammering GitHub when offline.
        success_delay = self._update_delay_until_due(
            "updates/last_success", 24 * 60 * 60
        )
        if success_delay > 0:
            self._auto_update_timer.start(success_delay)
            return

        attempt_delay = self._update_delay_until_due(
            "updates/last_attempt", 6 * 60 * 60
        )
        if attempt_delay > 0:
            self._auto_update_timer.start(attempt_delay)
            return

        self.start_update_check(manual=False)
        self._auto_update_timer.start(24 * 60 * 60 * 1000)

    def check_updates_manually(self):
        self.start_update_check(manual=True)

    def start_update_check(self, manual=False):
        worker = self._update_worker
        if worker is not None and worker.isRunning():
            if manual:
                self._set_update_status(
                    "La comprobación de actualizaciones ya está en curso.",
                    checking=True
                )
            return

        self._update_checking = True
        self.settings.setValue(
            "updates/last_attempt",
            datetime.now().astimezone().isoformat()
        )
        self._set_update_status("Comprobando actualizaciones...", checking=True)

        worker = UpdateCheckWorker(APP_VERSION, self)
        worker.result_ready.connect(
            lambda result, was_manual=bool(manual):
            self.on_update_check_result(result, was_manual)
        )
        worker.finished.connect(self.on_update_worker_finished)
        self._update_worker = worker
        worker.start()

    def _set_update_status(self, message, checking=False):
        self._update_status = str(message)
        self._update_checking = bool(checking)
        for page in self.findChildren(SettingsPage):
            page.set_update_status(self._update_status, self._update_checking)

    def on_update_check_result(self, result, manual=False):
        status = str((result or {}).get("status") or "error")
        if status != "error":
            self.settings.setValue(
                "updates/last_success",
                datetime.now().astimezone().isoformat()
            )
            if hasattr(self, "_auto_update_timer"):
                self._auto_update_timer.start(24 * 60 * 60 * 1000)
        elif not manual and hasattr(self, "_auto_update_timer"):
            self._auto_update_timer.start(6 * 60 * 60 * 1000)

        if status == "available":
            tag_name = str(result.get("tag_name") or "")
            release_url = str(result.get("url") or "")
            self._set_update_status(
                f"Hay una nueva versión disponible: {tag_name}",
                checking=False
            )
            self.show_update_available(tag_name, release_url)
            return

        if status == "up_to_date":
            self._set_update_status(
                "Ya tienes la versión más reciente.",
                checking=False
            )
            if manual:
                QMessageBox.information(
                    self,
                    "Sin actualizaciones",
                    "Ya tienes la versión más reciente."
                )
            return

        if status == "no_releases":
            self._set_update_status(
                "Todavía no hay versiones publicadas en GitHub.",
                checking=False
            )
            if manual:
                QMessageBox.information(
                    self,
                    "Sin versiones publicadas",
                    "Todavía no hay versiones publicadas en GitHub."
                )
            return

        if status == "invalid_version":
            tag_name = str(result.get("tag_name") or "")
            self._set_update_status(
                f"La etiqueta de versión publicada no es compatible: {tag_name}",
                checking=False
            )
            if manual:
                QMessageBox.warning(
                    self,
                    "Versión no reconocida",
                    self._update_status
                )
            return

        detail = str((result or {}).get("error") or "Error desconocido")
        self._set_update_status(
            f"No se pudo comprobar si hay actualizaciones: {detail}",
            checking=False
        )
        if manual:
            QMessageBox.warning(
                self,
                "Error al buscar actualizaciones",
                self._update_status
            )

    def show_update_available(self, tag_name, release_url):
        if not release_url:
            release_url = "https://github.com/L1ghtB0ss/The-Manga-Reader/releases"

        answer = QMessageBox.question(
            self,
            "Actualización disponible",
            f"Hay una nueva versión disponible: {tag_name}\n\n"
            "¿Quieres abrir la página de descarga en GitHub?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )
        if answer == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl(release_url))

    def on_update_worker_finished(self):
        worker = self.sender()
        if worker is self._update_worker:
            self._update_worker = None


    # --------------------------------------------------
    # RESPALDOS AUTOMÁTICOS
    # --------------------------------------------------

    def automatic_backup_directory(self):
        """Carpeta de respaldos automáticos dentro de la carpeta de datos."""
        return get_backup_directories(self.data_dir)["automatic"]

    def check_automatic_backup(self):
        """Inicia un respaldo si está activado y ya venció el intervalo."""
        worker = self._auto_backup_worker
        if worker is not None and worker.isRunning():
            return

        enabled = self.settings.value(
            "backup/automatic_enabled", False, type=bool
        )
        if not enabled:
            return

        try:
            interval_days = int(
                self.settings.value("backup/automatic_interval_days", 1)
            )
        except (TypeError, ValueError):
            interval_days = 1
        interval_days = max(1, min(interval_days, 30))

        now = datetime.now().astimezone()
        last_success = str(
            self.settings.value("backup/automatic_last_success", "") or ""
        ).strip()

        due = not bool(last_success)
        if last_success:
            try:
                last_datetime = datetime.fromisoformat(last_success)
                if last_datetime.tzinfo is None:
                    last_datetime = last_datetime.astimezone()
                due = (now - last_datetime) >= timedelta(days=interval_days)
            except (TypeError, ValueError, OverflowError):
                # Una fecha dañada no debe desactivar permanentemente los respaldos.
                due = True

        if not due:
            return

        backup_directory = self.automatic_backup_directory()
        backup_directory.mkdir(parents=True, exist_ok=True)

        timestamp = now.strftime("%Y%m%d_%H%M%S_%f")
        destination = backup_directory / (
            f"TheMangaReader_auto_{timestamp}.tmrbackup"
        )

        self._auto_backup_worker = AutomaticBackupWorker(
            self.data_dir,
            self.db.db_path,
            destination,
            self
        )
        self._auto_backup_worker.finished.connect(
            self.on_automatic_backup_finished
        )
        self._auto_backup_worker.start()

    def on_automatic_backup_finished(self):
        worker = self._auto_backup_worker
        if worker is None:
            return

        if worker.error:
            self.settings.setValue(
                "backup/automatic_last_error", worker.error
            )
        else:
            self.settings.setValue(
                "backup/automatic_last_success",
                datetime.now().astimezone().isoformat(timespec="seconds")
            )
            self.settings.remove("backup/automatic_last_error")
            self.prune_automatic_backups()

        self._auto_backup_worker = None
        worker.deleteLater()

    def prune_automatic_backups(self):
        """Conserva únicamente las versiones automáticas más recientes."""
        try:
            keep_count = int(
                self.settings.value("backup/automatic_keep_count", 5)
            )
        except (TypeError, ValueError):
            keep_count = 5
        keep_count = max(1, min(keep_count, 50))

        folder = self.automatic_backup_directory()
        if not folder.exists():
            return

        backups = sorted(
            folder.glob("TheMangaReader_auto_*.tmrbackup"),
            key=lambda item: item.stat().st_mtime,
            reverse=True
        )

        for obsolete in backups[keep_count:]:
            try:
                obsolete.unlink()
            except OSError:
                # Un archivo bloqueado no debe impedir el funcionamiento.
                pass

    # --------------------------------------------------
    # IDENTIDAD VISUAL ADAPTATIVA
    # --------------------------------------------------

    def _start_brand_logo_animation(
        self, start_value, end_value, duration_ms, easing, on_finished=None
    ):
        """Anima la opacidad del logo y conserva viva la animación Qt."""
        effect = self._brand_logo_opacity_effect
        if effect is None:
            if on_finished is not None:
                on_finished()
            return

        previous = self._brand_logo_animation
        if previous is not None:
            try:
                previous.stop()
                previous.deleteLater()
            except RuntimeError:
                pass
            self._brand_logo_animation = None

        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(max(100, min(int(duration_ms), 900)))
        animation.setStartValue(float(start_value))
        animation.setEndValue(float(end_value))
        animation.setEasingCurve(easing)

        def finished():
            if self._brand_logo_animation is animation:
                self._brand_logo_animation = None
            animation.deleteLater()
            if on_finished is not None:
                on_finished()

        animation.finished.connect(finished)
        self._brand_logo_animation = animation
        animation.start()

    def _animate_brand_logo_intro(self):
        """Entrada inicial breve y suave del logo al mostrar la ventana."""
        if not self._brand_logo_intro_pending:
            return
        self._brand_logo_intro_pending = False
        effect = self._brand_logo_opacity_effect
        if effect is None or self.brand_logo is None:
            return
        effect.setOpacity(0.0)
        self._start_brand_logo_animation(
            0.0, 1.0, 520, QEasingCurve.Type.OutCubic
        )

    def update_branding_for_theme(self, animate=True):
        """Actualiza logo e icono; el logo cruza suavemente entre variantes."""
        theme = str(
            self.settings.value("appearance/theme", "dark") or "dark"
        ).lower().strip()
        dark_theme = theme in ("dark", "oled")

        logo_name = (
            "TheMangaReader_Logo_White_1024.png"
            if dark_theme
            else "TheMangaReader_Logo_1024.png"
        )
        icon_name = (
            "TheMangaReader_Dark.ico"
            if dark_theme
            else "TheMangaReader.ico"
        )

        logo_widget = getattr(self, "brand_logo", None)
        if logo_widget is not None:
            logo_path = _branding_asset_path(logo_name)
            if logo_path.is_file():
                pixmap = QPixmap(str(logo_path))
                if not pixmap.isNull():
                    scaled_pixmap = pixmap.scaled(
                        logo_widget.size(),
                        Qt.KeepAspectRatio,
                        Qt.SmoothTransformation
                    )
                    current_name = self._brand_logo_current_name
                    target_name = self._brand_logo_target_name
                    effect = self._brand_logo_opacity_effect

                    if current_name is None or not animate or not self.isVisible():
                        previous = self._brand_logo_animation
                        if previous is not None:
                            try:
                                previous.stop()
                                previous.deleteLater()
                            except RuntimeError:
                                pass
                            self._brand_logo_animation = None
                        logo_widget.setPixmap(scaled_pixmap)
                        self._brand_logo_current_name = logo_name
                        self._brand_logo_target_name = logo_name
                        if effect is not None and current_name is None:
                            # El logo espera a showEvent para su animación de entrada.
                            effect.setOpacity(0.0 if self._brand_logo_intro_pending else 1.0)
                    elif logo_name == current_name and logo_name != target_name:
                        # Si el usuario vuelve rápidamente al tema original mientras
                        # el logo se desvanece, cancelamos el cambio pendiente y lo
                        # recuperamos desde la opacidad actual.
                        self._brand_logo_animation_serial += 1
                        self._brand_logo_target_name = logo_name
                        previous = self._brand_logo_animation
                        if previous is not None:
                            try:
                                previous.stop()
                                previous.deleteLater()
                            except RuntimeError:
                                pass
                            self._brand_logo_animation = None
                        if effect is not None and effect.opacity() < 1.0:
                            self._start_brand_logo_animation(
                                effect.opacity(),
                                1.0,
                                220,
                                QEasingCurve.Type.OutCubic,
                            )
                    elif logo_name != target_name and logo_name != current_name:
                        self._brand_logo_animation_serial += 1
                        serial = self._brand_logo_animation_serial
                        self._brand_logo_target_name = logo_name

                        def swap_to_target(
                            expected_serial=serial,
                            target_pixmap=scaled_pixmap,
                            target_name=logo_name,
                        ):
                            if expected_serial != self._brand_logo_animation_serial:
                                return
                            try:
                                logo_widget.setPixmap(target_pixmap)
                                self._brand_logo_current_name = target_name
                            except RuntimeError:
                                return
                            self._start_brand_logo_animation(
                                0.0,
                                1.0,
                                340,
                                QEasingCurve.Type.OutCubic,
                            )

                        current_opacity = effect.opacity() if effect is not None else 1.0
                        self._start_brand_logo_animation(
                            current_opacity,
                            0.0,
                            150,
                            QEasingCurve.Type.InCubic,
                            swap_to_target,
                        )

        icon_path = _branding_asset_path(icon_name)
        if icon_path.is_file():
            icon = QIcon(str(icon_path))
            if not icon.isNull():
                self.setWindowIcon(icon)
                application = QApplication.instance()
                if application is not None:
                    application.setWindowIcon(icon)

    def _capture_theme_transition_frame(self):
        """Captura el aspecto visible actual para cruzarlo suavemente al nuevo tema."""
        if not self.isVisible():
            return None
        try:
            frame = self.grab()
            return frame if frame is not None and not frame.isNull() else None
        except (RuntimeError, TypeError):
            return None

    def _stop_theme_transition(self):
        """Detiene y libera una transición anterior, si existe."""
        animation = self._theme_transition_animation
        self._theme_transition_animation = None
        if animation is not None:
            try:
                animation.stop()
                animation.deleteLater()
            except RuntimeError:
                pass

        overlay = self._theme_transition_overlay
        self._theme_transition_overlay = None
        self._theme_transition_effect = None
        if overlay is not None:
            try:
                overlay.hide()
                overlay.deleteLater()
            except RuntimeError:
                pass

    def _start_theme_transition(self, frame, duration_ms=440):
        """Hace un fundido de la captura anterior hacia toda la interfaz tematizada."""
        if frame is None or frame.isNull() or not self.isVisible():
            return

        self._stop_theme_transition()

        overlay = QLabel(self)
        overlay.setObjectName("ThemeTransitionOverlay")
        overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        overlay.setFocusPolicy(Qt.NoFocus)
        overlay.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        overlay.setContentsMargins(0, 0, 0, 0)
        overlay.setStyleSheet("background: transparent; border: none; padding: 0px;")
        overlay.setGeometry(self.rect())
        overlay.setPixmap(frame)
        overlay.setScaledContents(True)

        effect = QGraphicsOpacityEffect(overlay)
        effect.setOpacity(1.0)
        overlay.setGraphicsEffect(effect)
        overlay.show()
        overlay.raise_()

        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(max(280, min(int(duration_ms), 700)))
        animation.setStartValue(1.0)
        animation.setEndValue(0.0)
        animation.setEasingCurve(QEasingCurve.Type.InOutCubic)

        def finish():
            if self._theme_transition_animation is animation:
                self._theme_transition_animation = None
                self._theme_transition_overlay = None
                self._theme_transition_effect = None
            try:
                overlay.hide()
                overlay.deleteLater()
                animation.deleteLater()
            except RuntimeError:
                pass

        animation.finished.connect(finish)
        self._theme_transition_overlay = overlay
        self._theme_transition_effect = effect
        self._theme_transition_animation = animation
        animation.start()

    # --------------------------------------------------
    # APARIENCIA
    # --------------------------------------------------

    def apply_appearance_settings(self, sync_native_titlebar=True):
        fonts = {
            "Segoe UI": "Segoe UI",
            "Bahnschrift": "Bahnschrift",
            "Arial": "Arial",
        }

        font_name = str(
            self.settings.value("appearance/font", "Segoe UI")
        )
        font_name = fonts.get(font_name, "Segoe UI")

        theme = str(
            self.settings.value("appearance/theme", "dark")
        ).lower().strip()

        if theme not in ("dark", "oled", "light"):
            theme = "dark"

        accent = str(
            self.settings.value("appearance/accent", "blue")
        ).lower().strip()

        stylesheet = get_app_style(theme, accent)
        stylesheet = stylesheet.replace(
            'font-family: "Segoe UI";',
            f'font-family: "{font_name}";'
        )

        # Aplicar el tema a nivel de QApplication para que alcance también
        # diálogos, páginas reconstruidas y widgets que no cuelgan directamente
        # de la ventana principal. Antes se aplicaba solo a QMainWindow, lo que
        # podía dejar partes de la interfaz con estilos anteriores.
        application = QApplication.instance()
        if application is not None:
            # Elimina una posible hoja local antigua de la ventana y establece
            # una única fuente global de estilos para toda la aplicación.
            self.setStyleSheet("")
            application.setStyleSheet(stylesheet)
        else:
            self.setStyleSheet(stylesheet)

        self.update()

        if self.isVisible() and sync_native_titlebar:
            self.update_windows_titlebar()

    def get_theme_surface_colors(self):
        theme = str(
            self.settings.value("appearance/theme", "dark")
        ).lower()

        if theme == "light":
            return {
                "page": "#edf0f5",
                "card": "#ffffff",
                "info_box": "rgba(255, 255, 255, 220)",
                "info_border": "rgba(30, 40, 55, 35)",
                "overlay": "rgba(255, 255, 255, 90)",
                "text": "#202735",
                "secondary": "#657080",
            }

        if theme == "oled":
            return {
                "page": "#000000",
                "card": "#090909",
                "info_box": "rgba(8, 12, 20, 150)",
                "info_border": "rgba(255, 255, 255, 25)",
                "overlay": "rgba(15, 19, 27, 175)",
                "text": "#FFFFFF",
                "secondary": "#C4CDD8",
            }

        return {
            "page": "#171a21",
            "card": "#202630",
            "info_box": "rgba(8, 12, 20, 150)",
            "info_border": "rgba(255, 255, 255, 25)",
            "overlay": "rgba(15, 19, 27, 175)",
            "text": "#FFFFFF",
            "secondary": "#C4CDD8",
        }

    # --------------------------------------------------
    # CONSTRUIR INTERFAZ
    # --------------------------------------------------

    def build_ui(self):
        central = QWidget()
        central.setObjectName("CentralWidget")
        self.setCentralWidget(central)

        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Barra lateral
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(225)
        self.sidebar = sidebar

        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 20, 16, 16)
        side.setSpacing(7)

        # El PNG conserva su canal alfa: no se dibuja ninguna placa de fondo.
        # La variante se elige según el tema y también se actualiza en caliente.
        self.brand_logo = QLabel()
        self.brand_logo.setObjectName("BrandLogo")
        self.brand_logo.setFixedSize(70, 70)
        self.brand_logo.setAlignment(Qt.AlignCenter)
        self.brand_logo.setStyleSheet(
            "background-color: transparent; border: none; padding: 0px;"
        )
        self._brand_logo_opacity_effect = QGraphicsOpacityEffect(self.brand_logo)
        self._brand_logo_opacity_effect.setOpacity(0.0)
        self.brand_logo.setGraphicsEffect(self._brand_logo_opacity_effect)
        side.addWidget(self.brand_logo, alignment=Qt.AlignCenter)
        self.update_branding_for_theme(animate=False)

        brand = QLabel("THE MANGA\nREADER")
        brand.setObjectName("Brand")
        side.addWidget(brand)

        self.nav_buttons = {}
        self.nav_count_labels = {}

        for section, label in SECTION_LABELS.items():
            nav_row = QWidget()
            nav_row.setFixedHeight(48)

            nav_layout = QHBoxLayout(nav_row)
            nav_layout.setContentsMargins(0, 0, 0, 0)
            nav_layout.setSpacing(8)

            button = QPushButton(label)
            button.setObjectName("NavButton")
            button.setCursor(Qt.PointingHandCursor)
            button.setSizePolicy(
                QSizePolicy.Expanding,
                QSizePolicy.Fixed
            )
            button.clicked.connect(
                lambda checked=False, name=section:
                self.change_section(name)
            )

            count = QLabel("0")
            count.setObjectName("NavCount")
            count.setAlignment(Qt.AlignCenter)
            count.setFixedSize(30, 24)

            if section not in (
                "Biblioteca", "Leyendo", "Favoritos"
            ):
                count.hide()

            nav_layout.addWidget(button, 1)
            nav_layout.addWidget(count)
            side.addWidget(nav_row)

            self.nav_buttons[section] = button
            self.nav_count_labels[section] = count

        side.addStretch()

        version = QLabel(f"THE MANGA READER  ·  v{APP_VERSION}")
        version.setObjectName("Muted")
        side.addWidget(version)

        root.addWidget(sidebar)

        # Contenido
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # Barra superior
        top = QFrame()
        top.setObjectName("TopBar")
        self.top_bar = top

        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(24, 14, 24, 14)
        top_layout.setSpacing(12)

        self.search = QLineEdit()
        self.search.setPlaceholderText(
            "Buscar manga por título, autor o ilustrador..."
        )
        self.search.setMaximumWidth(600)
        self.search.textChanged.connect(self.on_search_changed)

        top_layout.addWidget(self.search)
        top_layout.addStretch()

        self.add_button = QPushButton("+ Añadir manga")
        self.add_button.setObjectName("PrimaryButton")
        self.add_button.clicked.connect(self.add_manga)
        top_layout.addWidget(self.add_button)

        content_layout.addWidget(top)

        # Página
        self.page_area = QWidget()
        self.page_layout = QVBoxLayout(self.page_area)
        self.page_layout.setContentsMargins(28, 25, 28, 24)
        self.page_layout.setSpacing(16)

        content_layout.addWidget(self.page_area, 1)
        root.addWidget(content, 1)

    # --------------------------------------------------
    # NAVEGACIÓN Y AJUSTES
    # --------------------------------------------------

    def on_search_changed(self):
        if self.selected_manga_id is None:
            self._library_search_timer.start()

    def change_section(self, section):
        if section == self.current_section and self.selected_manga_id is None:
            return

        previous_section = self.current_section
        was_in_detail = self.selected_manga_id is not None

        if not was_in_detail and previous_section in (
            "Biblioteca", "Favoritos", "Leyendo"
        ):
            stashed = self._stash_section_page(previous_section)
            if not stashed:
                # Las secciones vacías no se almacenan en caché. Se reconstruyen
                # al volver a ellas para evitar reutilizar widgets y sublayouts
                # del estado vacío (título, barra y panel informativo).
                self._discard_cached_library_page()
                self._discard_section_page_cache(previous_section)
                self.clear_page()
        else:
            # Si se navega desde una ficha, la página que estaba debajo ya no
            # debe restaurarse como si el usuario hubiera pulsado Volver.
            self._discard_cached_library_page()
            self.clear_page()

        self.current_section = section
        self.selected_manga_id = None

        for name, button in self.nav_buttons.items():
            active = name == section
            button.setProperty("active", active)
            button.style().unpolish(button)
            button.style().polish(button)

            count = self.nav_count_labels[name]
            count.setProperty("active", active)
            count.style().unpolish(count)
            count.style().polish(count)

        if section in ("Biblioteca", "Favoritos", "Leyendo"):
            if self._restore_section_page(section):
                return

        # No se invalida el trabajo que ya está ejecutándose para las páginas
        # ocultas. Los resultados pueden completar sus tarjetas en segundo
        # plano; las tareas pendientes de la página anterior se reprograman
        # cuando esa sección vuelva a mostrarse.
        self.refresh_library(preserve_other_section_cache=True)

    def on_settings_category_changed(self, index):
        try:
            index = int(index)
        except (TypeError, ValueError):
            index = 0

        self.settings_category_index = max(0, min(index, 6))

    def set_full_window_reading(self, enabled):
        self.full_window_reading = bool(enabled)
        self.settings.setValue(
            "reader/full_window",
            self.full_window_reading
        )

    def on_backup_restored(self):
        QPixmapCache.clear()
        self.selected_manga_id = None
        self.refresh_library()

    def on_setting_changed(self, key, value):
        is_theme_change = key == "appearance/theme"
        theme_transition_frame = (
            self._capture_theme_transition_frame() if is_theme_change else None
        )

        if key == "reader/full_window":
            self.set_full_window_reading(value)
        else:
            self.settings.setValue(key, value)

        if key == "language":
            # El cambio se aplica a todos los widgets existentes sin reconstruir
            # la página ni interrumpir el selector que acaba de emitir la señal.
            set_language(value)
            self._discard_cached_library_page()
            for cached_section in list(self._section_page_cache.keys()):
                self._discard_section_page_cache(cached_section)
            return

        if key == "backup/automatic_enabled" and bool(value):
            self.check_automatic_backup()

        if key.startswith("appearance/"):
            # Las páginas de biblioteca guardadas en caché conservan varios
            # estilos locales (fondos de scroll, placeholders y colores de
            # tarjetas) calculados con el tema que tenían al crearse. Si se
            # restauran después de cambiar de tema, mantienen la paleta vieja.
            # Invalidamos todas esas páginas antes de aplicar la nueva paleta.
            self._discard_cached_library_page()
            for cached_section in list(self._section_page_cache.keys()):
                self._discard_section_page_cache(cached_section)

            # En un cambio de tema no aplicamos primero la barra nativa de golpe:
            # dejamos que DWM anime desde la paleta anterior hasta la nueva.
            self.apply_appearance_settings(sync_native_titlebar=not is_theme_change)
            # El fundido de toda la ventana ya incluye el logo; evitamos duplicar
            # dos animaciones independientes sobre el mismo elemento.
            self.update_branding_for_theme(animate=not bool(theme_transition_frame))

            if self.selected_manga_id is not None:
                self.show_manga_detail(self.selected_manga_id)
            else:
                # También reconstruye SettingsPage para actualizar sus
                # selectores personalizados y casillas dibujadas a mano.
                self.refresh_library()

            if theme_transition_frame is not None:
                self._start_theme_transition(theme_transition_frame, duration_ms=440)

            # DWM debe recibir el HWND real de esta QMainWindow, una vez que Qt
            # terminó de reconstruir los widgets del tema. Aplicarlo a la lista
            # genérica de topLevelWidgets podía actualizar otra ventana nativa
            # o perderse cuando Qt repintaba el marco después del cambio.
            # La primera llamada anima desde la paleta previamente aplicada;
            # la segunda reafirma el color final después del fundido de Qt.
            QTimer.singleShot(0, lambda: self.update_windows_titlebar(animate=True))
            QTimer.singleShot(620, lambda: self.update_windows_titlebar(animate=False))

        elif key.startswith("library/"):
            if self.current_section != "Configuración":
                self.refresh_library()

        elif key == "performance/cache_enabled":
            if not value:
                QPixmapCache.clear()

        elif key == "performance/thumbnail_quality":
            # Elimina las miniaturas generadas con el modo anterior.
            QPixmapCache.clear()

            # Si el ajuste se cambia desde una ficha abierta, reconstruirla
            # para volver a cargar la portada principal y las de sus tomos.
            if self.selected_manga_id is not None:
                self.show_manga_detail(self.selected_manga_id)

            # La página de ajustes no contiene miniaturas. Al salir de ella,
            # change_section() vuelve a construir la biblioteca con el modo
            # recién guardado. En cualquier otra sección, refrescar ahora.
            elif self.current_section != "Configuración":
                self.refresh_library()

    # --------------------------------------------------
    # LIMPIAR Y ACTUALIZAR INTERFAZ
    # --------------------------------------------------

    def _cards_from_items(self, items):
        """Obtiene las tarjetas contenidas en elementos de layout sin duplicarlas."""
        cards = []
        seen = set()

        def add_widget(widget):
            if widget is None:
                return
            candidates = []
            if isinstance(widget, MangaCard):
                candidates.append(widget)
            try:
                candidates.extend(widget.findChildren(MangaCard))
            except RuntimeError:
                pass
            for card in candidates:
                marker = id(card)
                if marker not in seen:
                    seen.add(marker)
                    cards.append(card)

        def walk_layout(layout):
            if layout is None:
                return
            for index in range(layout.count()):
                child = layout.itemAt(index)
                if child is None:
                    continue
                if child.widget() is not None:
                    add_widget(child.widget())
                elif child.layout() is not None:
                    walk_layout(child.layout())

        for item in items or []:
            if item is None:
                continue
            if item.widget() is not None:
                add_widget(item.widget())
            elif item.layout() is not None:
                walk_layout(item.layout())
        return cards

    @staticmethod
    def _card_thumbnail_bytes(card):
        """Estima la memoria del pixmap visible de una tarjeta."""
        try:
            pixmap = card.cover_label.pixmap()
            if pixmap is None or pixmap.isNull():
                return 0
            return max(0, pixmap.width() * pixmap.height() * 4)
        except (AttributeError, RuntimeError):
            return 0

    def _suspend_card_thumbnail(self, card):
        """Libera la imagen de una tarjeta oculta y conserva sus metadatos."""
        try:
            card.thumbnail_suspended = True
            if getattr(card, "thumbnail_loaded", False):
                card.cover_label.clear()
                if getattr(card, "thumbnail_info", None):
                    card.cover_label.setText("CARGANDO...")
                else:
                    card.cover_label.setText("NO COVER\n\n＋")
                card.thumbnail_loaded = False
        except RuntimeError:
            pass

    def _release_thumbnail_resources_from_widget(self, widget):
        """Libera referencias a pixmaps antes de destruir una página Qt."""
        if widget is None:
            return
        cards = []
        if isinstance(widget, MangaCard):
            cards.append(widget)
        try:
            cards.extend(widget.findChildren(MangaCard))
        except RuntimeError:
            pass
        seen = set()
        for card in cards:
            if id(card) in seen:
                continue
            seen.add(id(card))
            self._suspend_card_thumbnail(card)

    def _trim_hidden_thumbnail_memory(self):
        """Aplica un presupuesto LRU a los pixmaps de páginas ocultas."""
        collections = []

        # Los caches de sección están en orden de uso: el primero es el más
        # antiguo y se libera antes que la biblioteca recién abierta en detalle.
        for state in self._section_page_cache.values():
            collections.append(state.get("cards", []))

        if self._cached_library_page_items:
            if not self._cached_library_cards:
                self._cached_library_cards = self._cards_from_items(
                    self._cached_library_page_items
                )
            collections.append(self._cached_library_cards)

        total_bytes = sum(
            self._card_thumbnail_bytes(card)
            for cards in collections
            for card in cards
        )
        limit = max(0, int(self._hidden_thumbnail_memory_limit))
        if total_bytes <= limit:
            return

        for cards in collections:
            for card in cards:
                if total_bytes <= limit:
                    return
                used = self._card_thumbnail_bytes(card)
                if used <= 0:
                    continue
                self._suspend_card_thumbnail(card)
                total_bytes = max(0, total_bytes - used)

    def clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)

            if item.widget():
                self._release_thumbnail_resources_from_widget(item.widget())
                item.widget().deleteLater()
            elif item.layout():
                self.clear_layout(item.layout())
                item.layout().deleteLater()

    def _current_library_context(self):
        """Opciones que determinan si una biblioteca almacenada sigue vigente."""
        return (
            self.current_section,
            self.search.text().strip(),
            str(self.settings.value("library/sort", "title")),
            self.settings.value("library/descending", False, type=bool),
            int(self.settings.value("library/columns", 5)),
            str(self.settings.value("library/card_size", "medium")),
            bool(self.settings.value("performance/cache_enabled", True, type=bool)),
            str(self.settings.value("performance/thumbnail_quality", "smooth")),
        )

    def _set_layout_item_visible(self, item, visible):
        """Oculta/restaura widgets contenidos en un elemento de layout."""
        widget = item.widget()
        if widget is not None:
            widget.setVisible(visible)
            return

        layout = item.layout()
        if layout is not None:
            for index in range(layout.count()):
                child = layout.itemAt(index)
                if child is not None:
                    self._set_layout_item_visible(child, visible)

    def _stash_library_page(self):
        """Retira la biblioteca del layout sin destruir sus widgets."""
        if self._cached_library_page_items is not None:
            return
        if self.page_layout.count() == 0:
            return

        self._library_load_timer.stop()
        self._library_indicator_timer.stop()

        items = []
        while self.page_layout.count():
            item = self.page_layout.takeAt(0)
            if item is not None:
                self._set_layout_item_visible(item, False)
                items.append(item)

        if items:
            self._cached_library_page_items = items
            self._cached_library_context = self._current_library_context()
            self._cached_library_cards = self._cards_from_items(items)
            for card in self._cached_library_cards:
                card.thumbnail_suspended = True
            self._trim_hidden_thumbnail_memory()

    def _discard_cached_library_page(self):
        """Libera la biblioteca almacenada cuando cambian sus filtros."""
        items = self._cached_library_page_items
        self._cached_library_page_items = None
        self._cached_library_context = None

        cards = self._cached_library_cards
        self._cached_library_cards = []
        for card in cards:
            self._suspend_card_thumbnail(card)

        if not items:
            return

        for item in items:
            widget = item.widget()
            if widget is not None:
                self._release_thumbnail_resources_from_widget(widget)
                widget.deleteLater()
                continue

            layout = item.layout()
            if layout is not None:
                self.clear_layout(layout)
                layout.deleteLater()

    def _restore_library_page(self):
        """Restaura la cuadrícula existente y conserva el scroll y las portadas."""
        items = self._cached_library_page_items
        if not items:
            return False

        if self._cached_library_context != self._current_library_context():
            return False

        try:
            query = self.search.text().strip()
            sort_field = str(self.settings.value("library/sort", "title"))
            descending = self.settings.value(
                "library/descending", False, type=bool
            )

            if self.current_section == "Favoritos":
                records = self.db.list_favorites(
                    query=query, sort_by=sort_field, descending=descending
                )
            else:
                status = "reading" if self.current_section == "Leyendo" else None
                records = self.db.list_manga(
                    query=query, status=status,
                    sort_by=sort_field, descending=descending
                )
        except Exception:
            return False

        old_records = self._library_snapshot
        old_ids = [row.get("id") for row in old_records]
        new_ids = [row.get("id") for row in records]
        if old_ids != new_ids:
            return False

        # Si se editaron datos que afectan a las tarjetas, es más seguro
        # reconstruir la biblioteca. El progreso y los tomos sí se actualizan
        # en el sitio, sin volver a crear todas las tarjetas.
        identity_fields = (
            "title", "original_title", "author", "artist", "publisher",
            "description", "status", "cover_path", "is_favorite",
        )
        old_by_id = {row.get("id"): row for row in old_records}
        for row in records:
            old_row = old_by_id.get(row.get("id"), {})
            if any(old_row.get(key) != row.get(key) for key in identity_fields):
                return False

        # Elimina únicamente la ficha/lector actual. La biblioteca continúa
        # viva, aunque esté temporalmente oculta.
        self.clear_page(preserve_library=True)

        for item in items:
            self.page_layout.addItem(item)
            self._set_layout_item_visible(item, True)

        restored_cards = self._cached_library_cards or self._cards_from_items(items)
        self._cached_library_page_items = None
        self._cached_library_context = None
        self._cached_library_cards = []

        records_by_id = {row.get("id"): row for row in records}
        for card in restored_cards:
            card.thumbnail_suspended = False
            record = records_by_id.get(getattr(card, "manga_id", None))
            if record is not None:
                card.update_reading_summary(record)
                if not card.thumbnail_loaded and not self._thumbnail_is_scheduled(card):
                    self.queue_thumbnail_for_card(card)

        # Si la cuadrícula aún estaba creando lotes, usa los datos frescos
        # para las tarjetas que faltan y reanuda donde se había detenido.
        if self._library_grid is not None:
            self._library_records = [dict(row) for row in records]

        self._library_snapshot = [dict(row) for row in records]
        self.update_sidebar_counts()

        total = len(records)
        if self._library_count_label is not None:
            if self._library_grid is None:
                self._library_count_label.setText(f"{total} manga{'s' if total != 1 else ''}")
            elif self._library_indicator_visible:
                self._library_count_label.setText(
                    f"Cargando {self._library_next_index} de {total} mangas..."
                )
            else:
                self._library_count_label.setText("")

        if (
            self._library_grid is not None
            and self._library_next_index < total
        ):
            if not self._library_indicator_visible:
                self._library_indicator_timer.start(300)
            self._library_load_timer.start(1)

        return True

    def _discard_section_page_cache(self, section):
        """Destruye una página almacenada para una sección concreta."""
        cached = self._section_page_cache.pop(section, None)
        if not cached:
            return

        for card in cached.get("cards", []):
            self._suspend_card_thumbnail(card)

        for item in cached.get("items", []):
            widget = item.widget()
            if widget is not None:
                self._release_thumbnail_resources_from_widget(widget)
                widget.deleteLater()
                continue

            layout = item.layout()
            if layout is not None:
                self.clear_layout(layout)
                layout.deleteLater()

    def _stash_section_page(self, section):
        """Oculta páginas con mangas; las páginas vacías se reconstruyen."""
        if section not in ("Biblioteca", "Favoritos", "Leyendo"):
            return False
        if self.page_layout.count() == 0:
            return False

        # Una página vacía solo contiene el título, la barra de recuento y el
        # panel informativo. No hay tarjetas ni scroll que preservar: guardar
        # esos widgets y volver a insertarlos puede dejar geometrías obsoletas.
        # Se descarta cualquier caché antigua y se deja que change_section()
        # limpie la página para que refresh_library() la reconstruya al volver.
        if not self._library_records and not self._library_snapshot:
            self._discard_section_page_cache(section)
            return False

        # Una sola instantánea por sección. Si ya había una, se libera antes
        # de guardar la página que está actualmente visible.
        self._discard_section_page_cache(section)

        self._library_load_timer.stop()
        self._library_indicator_timer.stop()
        self._library_search_timer.stop()

        items = []
        while self.page_layout.count():
            item = self.page_layout.takeAt(0)
            if item is not None:
                self._set_layout_item_visible(item, False)
                items.append(item)

        if not items:
            return False

        cards = self._cards_from_items(items)
        for card in cards:
            card.thumbnail_suspended = True

        state = {
            "items": items,
            "cards": cards,
            "context": self._current_library_context(),
            "records": [dict(row) for row in self._library_records],
            "snapshot": [dict(row) for row in self._library_snapshot],
            "next_index": self._library_next_index,
            "grid": self._library_grid,
            "columns": self._library_columns,
            "card_size": self._library_card_size,
            "count_label": self._library_count_label,
            "indicator_visible": self._library_indicator_visible,
        }
        self._section_page_cache[section] = state
        self._trim_hidden_thumbnail_memory()

        # Las tareas ya iniciadas pueden terminar y rellenar las tarjetas
        # ocultas. Las que aún no comenzaron se vuelven a encolar al restaurar.
        self._thumbnail_pending.clear()

        # Desacopla los datos de la sección oculta de los atributos activos.
        self._library_records = []
        self._library_snapshot = []
        self._library_next_index = 0
        self._library_grid = None
        self._library_count_label = None
        self._library_indicator_visible = False
        return True

    def _get_records_for_section(self, section):
        query = self.search.text().strip()
        sort_field = str(self.settings.value("library/sort", "title"))
        descending = self.settings.value(
            "library/descending", False, type=bool
        )

        if section == "Favoritos":
            return self.db.list_favorites(
                query=query,
                sort_by=sort_field,
                descending=descending
            )

        status = "reading" if section == "Leyendo" else None
        return self.db.list_manga(
            query=query,
            status=status,
            sort_by=sort_field,
            descending=descending
        )

    def _thumbnail_is_scheduled(self, card):
        """Evita encolar dos veces una miniatura que ya está en curso."""
        for _, card_ref, _, generation in self._thumbnail_pending:
            if card_ref() is card and generation == self._thumbnail_generation:
                return True

        for job in self._thumbnail_jobs.values():
            if (
                job.get("card_ref", lambda: None)() is card
                and job.get("generation") == self._thumbnail_generation
            ):
                return True
        return False

    def _restore_section_page(self, section):
        """Restaura una pestaña existente si su consulta sigue siendo válida."""
        cached = self._section_page_cache.get(section)
        if not cached:
            return False

        # Defensa adicional: nunca restaurar una instantánea de sección vacía.
        if not cached.get("records") and not cached.get("snapshot"):
            self._discard_section_page_cache(section)
            return False

        if cached.get("context") != self._current_library_context():
            self._discard_section_page_cache(section)
            return False

        try:
            records = self._get_records_for_section(section)
        except Exception:
            self._discard_section_page_cache(section)
            return False

        old_records = cached.get("snapshot", [])
        if [row.get("id") for row in old_records] != [
            row.get("id") for row in records
        ]:
            self._discard_section_page_cache(section)
            return False

        identity_fields = (
            "title", "original_title", "author", "artist", "publisher",
            "description", "status", "cover_path", "is_favorite",
        )
        old_by_id = {row.get("id"): row for row in old_records}
        for row in records:
            old_row = old_by_id.get(row.get("id"), {})
            if any(old_row.get(key) != row.get(key) for key in identity_fields):
                self._discard_section_page_cache(section)
                return False

        cached = self._section_page_cache.pop(section)
        self.clear_page(preserve_library=False, invalidate_thumbnails=False)

        for item in cached["items"]:
            self.page_layout.addItem(item)
            self._set_layout_item_visible(item, True)

        self._library_records = [dict(row) for row in cached.get("records", [])]
        self._library_snapshot = [dict(row) for row in records]
        self._library_next_index = cached.get("next_index", 0)
        self._library_grid = cached.get("grid")
        self._library_columns = cached.get("columns", self._library_columns)
        self._library_card_size = cached.get("card_size", self._library_card_size)
        self._library_count_label = cached.get("count_label")
        self._library_indicator_visible = cached.get("indicator_visible", False)

        # Actualiza los datos de progreso sin reconstruir las tarjetas y
        # reactiva las miniaturas que se hubieran descargado por memoria.
        records_by_id = {row.get("id"): row for row in records}
        restored_cards = cached.get("cards") or self._cards_from_items(
            cached.get("items", [])
        )
        for card in restored_cards:
            card.thumbnail_suspended = False
            record = records_by_id.get(getattr(card, "manga_id", None))
            if record is not None:
                card.update_reading_summary(record)

            if (
                record is not None
                and not getattr(card, "thumbnail_loaded", False)
                and not self._thumbnail_is_scheduled(card)
            ):
                self.queue_thumbnail_for_card(card)

        self.update_sidebar_counts()

        total = len(records)
        if self._library_count_label is not None:
            if self._library_grid is None:
                self._library_count_label.setText(f"{total} manga{'s' if total != 1 else ''}")
            elif self._library_indicator_visible:
                self._library_count_label.setText(
                    f"Cargando {self._library_next_index} de {total} mangas..."
                )
            else:
                self._library_count_label.setText("")

        if (
            self._library_grid is not None
            and self._library_next_index < len(self._library_records)
        ):
            if not self._library_indicator_visible:
                self._library_indicator_timer.start(300)
            self._library_load_timer.start(1)

        return True

    def clear_page(self, preserve_library=False, invalidate_thumbnails=True):
        self._library_search_timer.stop()
        self._library_load_timer.stop()
        self._library_indicator_timer.stop()

        if not preserve_library:
            if invalidate_thumbnails:
                self._invalidate_thumbnail_queue()
            self._library_indicator_visible = False
            self._library_records = []
            self._library_snapshot = []
            self._library_next_index = 0
            self._library_grid = None
            self._library_count_label = None

        self.clear_layout(self.page_layout)

    def back_to_library(self):
        self.selected_manga_id = None
        if self._restore_library_page():
            return

        self._discard_cached_library_page()
        self.refresh_library()

    def update_sidebar_counts(self):
        counts = self.db.get_library_counts()

        self.nav_count_labels["Biblioteca"].setText(
            str(counts["total"])
        )
        self.nav_count_labels["Leyendo"].setText(
            str(counts["reading"])
        )
        self.nav_count_labels["Favoritos"].setText(
            str(counts["favorites"])
        )

    # --------------------------------------------------
    # FAVORITOS
    # --------------------------------------------------

    def toggle_manga_favorite(self, manga_id, is_favorite):
        try:
            self.db.set_manga_favorite(manga_id, is_favorite)
            self.refresh_library()
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error al actualizar favoritos",
                f"No se pudo modificar el favorito:\n{exc}"
            )

    # --------------------------------------------------
    # BIBLIOTECA
    # --------------------------------------------------

    def refresh_library(
        self,
        preserve_other_section_cache=False,
        startup=False
    ):
        self._discard_cached_library_page()
        self._discard_section_page_cache(self.current_section)
        self.update_sidebar_counts()
        self.selected_manga_id = None
        self.clear_page(
            invalidate_thumbnails=not preserve_other_section_cache
        )

        title = QLabel(
            SECTION_LABELS.get(
                self.current_section,
                self.current_section
            )
        )
        title.setObjectName("PageTitle")
        self.page_layout.addWidget(title)

        if self.current_section == "Configuración":
            settings_page = SettingsPage(
                self.settings,
                self.data_dir,
                self.db.db_path,
                self.page_area,
                initial_category=self.settings_category_index
            )

            settings_page.setting_changed.connect(
                self.on_setting_changed
            )
            settings_page.category_changed.connect(
                self.on_settings_category_changed
            )
            settings_page.backup_restored.connect(
                self.on_backup_restored
            )
            settings_page.check_updates_requested.connect(
                self.check_updates_manually
            )
            settings_page.set_update_status(
                self._update_status,
                checking=self._update_checking
            )

            self.page_layout.addWidget(settings_page, 1)
            return

        query = self.search.text().strip()

        sort_field = str(
            self.settings.value("library/sort", "title")
        )
        descending = self.settings.value(
            "library/descending", False, type=bool
        )

        # Los filtros y el ordenamiento se ejecutan en SQLite.
        # Esto evita ordenar y filtrar repetidamente en Python.
        if self.current_section == "Favoritos":
            records = self.db.list_favorites(
                query=query,
                sort_by=sort_field,
                descending=descending
            )
        else:
            status = (
                "reading"
                if self.current_section == "Leyendo"
                else None
            )
            records = self.db.list_manga(
                query=query,
                status=status,
                sort_by=sort_field,
                descending=descending
            )

        toolbar = QHBoxLayout()
        count = QLabel(f"{len(records)} manga{'s' if len(records) != 1 else ''}")
        count.setObjectName("Muted")

        toolbar.addWidget(count)
        toolbar.addStretch()
        self.page_layout.addLayout(toolbar)

        if not records:
            self.show_empty_state()
            return

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        colors = self.get_theme_surface_colors()
        scroll.setStyleSheet(
            f"QScrollArea {{ background-color: {colors['page']}; border: none; }}"
        )

        body = QWidget()
        body.setStyleSheet(
            f"background-color: {colors['page']};"
        )

        grid = QGridLayout(body)
        grid.setContentsMargins(2, 4, 8, 8)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(16)
        grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)

        columns = int(
            self.settings.value("library/columns", 5)
        )
        columns = max(3, min(columns, 6))

        card_size = str(
            self.settings.value("library/card_size", "medium")
        )

        # Preparar carga progresiva y conservar una instantánea para validar
        # si podemos restaurar esta misma cuadrícula al volver de una ficha.
        self._library_records = records
        self._library_snapshot = [dict(row) for row in records]
        self._library_next_index = 0
        self._library_grid = grid
        self._library_columns = columns
        self._library_card_size = card_size
        self._library_count_label = count

        # El indicador solo aparecerá si la carga supera los 300 ms.
        count.setText("")
        self._library_indicator_visible = False
        self._library_indicator_timer.start(300)

        scroll.setWidget(body)
        self.page_layout.addWidget(scroll, 1)

        if startup:
            # Crea las primeras tres filas antes del primer repintado visible.
            # El resto se añade mediante el temporizador normal en pequeños lotes.
            self.load_next_library_batch(initial=True)
        else:
            # En búsquedas y actualizaciones posteriores, deja que la interfaz
            # procese primero el evento y continúa con la carga progresiva.
            self._library_load_timer.start(1)

    def show_library_loading_indicator(self):
        """Muestra el indicador solo si la carga continúa activa."""

        if (
            self._library_grid is None
            or self._library_next_index >= len(self._library_records)
            or self._library_count_label is None
        ):
            return

        self._library_indicator_visible = True
        total = len(self._library_records)
        self._library_count_label.setText(
            f"Cargando {self._library_next_index} de {total} mangas..."
        )

    def queue_thumbnail_for_card(self, card):
        """Programa la portada de una tarjeta sin bloquear la interfaz."""
        info = getattr(card, "thumbnail_info", None)
        if (
            not info
            or getattr(card, "thumbnail_loaded", False)
            or getattr(card, "thumbnail_suspended", False)
        ):
            return

        # Comprueba otra vez la caché por si otra tarjeta terminó primero.
        if info["cache_enabled"]:
            cached = QPixmap()
            if QPixmapCache.find(info["cache_key"], cached):
                card.set_thumbnail_pixmap(cached)
                return

        self._thumbnail_request_serial += 1
        request_id = self._thumbnail_request_serial
        generation = self._thumbnail_generation
        card_ref = weakref.ref(card)

        self._thumbnail_pending.append((
            request_id, card_ref, info, generation
        ))
        self._dispatch_thumbnail_jobs()

    def _dispatch_thumbnail_jobs(self):
        """Mantiene como máximo dos decodificaciones en ejecución."""
        max_workers = max(1, self._thumbnail_pool.maxThreadCount())

        while self._thumbnail_pending and self._thumbnail_active < max_workers:
            request_id, card_ref, info, generation = (
                self._thumbnail_pending.popleft()
            )

            card = card_ref()
            if (
                card is None
                or generation != self._thumbnail_generation
                or getattr(card, "thumbnail_loaded", False)
            ):
                continue

            worker = _ThumbnailWorker(request_id, info)
            worker.signals.finished.connect(
                self._on_thumbnail_task_finished
            )
            self._thumbnail_jobs[request_id] = {
                "card_ref": card_ref,
                "cache_key": info["cache_key"],
                "generation": generation,
                "cache_enabled": info["cache_enabled"],
            }
            self._thumbnail_active += 1
            self._thumbnail_pool.start(worker)

    def _on_thumbnail_task_finished(
        self, request_id, cache_key, image, error
    ):
        """Recibe el QImage en el hilo GUI y lo convierte a QPixmap."""
        self._thumbnail_active = max(0, self._thumbnail_active - 1)
        job = self._thumbnail_jobs.pop(request_id, None)

        if job is not None:
            pixmap = QPixmap()
            if not image.isNull():
                pixmap = QPixmap.fromImage(image)
                cache_still_enabled = self.settings.value(
                    "performance/cache_enabled", True, type=bool
                )
                if (
                    job["cache_enabled"]
                    and cache_still_enabled
                    and not pixmap.isNull()
                ):
                    QPixmapCache.insert(cache_key, pixmap)

            # Una búsqueda, cambio de sección o cierre de ficha invalida los
            # resultados visuales anteriores, pero una imagen válida todavía
            # puede quedar en caché para la próxima visita.
            card = job["card_ref"]()
            if (
                job["generation"] == self._thumbnail_generation
                and card is not None
                and not getattr(card, "thumbnail_suspended", False)
                and (getattr(card, "thumbnail_info", None) or {}).get("cache_key") == cache_key
            ):
                if pixmap.isNull():
                    card.show_missing_thumbnail()
                    if error:
                        card.cover_label.setToolTip(error)
                else:
                    card.set_thumbnail_pixmap(pixmap)

        self._dispatch_thumbnail_jobs()

    def _invalidate_thumbnail_queue(self):
        """Descarta tareas pendientes y resultados visuales de otra página."""
        self._thumbnail_generation += 1
        self._thumbnail_pending.clear()

    def load_next_library_batch(self, initial=False):
        """Crea un bloque de tarjetas sin construir toda la biblioteca de golpe.

        En el primer inicio prepara tres filas antes de mostrar la ventana para
        evitar que el primer repintado ocurra con la biblioteca vacía o incompleta.
        Las siguientes llamadas mantienen el tamaño de lote habitual.
        """

        if self._library_grid is None:
            return

        total = len(self._library_records)

        if self._library_next_index >= total:
            self._library_grid = None
            return

        batch_size = (
            max(12, self._library_columns * 3)
            if initial
            else 12
        )
        start = self._library_next_index
        end = min(start + batch_size, total)

        try:
            for index in range(start, end):
                manga = self._library_records[index]

                card = MangaCard(
                    manga,
                    card_size=self._library_card_size,
                    settings=self.settings
                )

                card.clicked.connect(self.open_manga)
                card.delete_requested.connect(self.delete_manga)
                card.favorite_requested.connect(
                    self.toggle_manga_favorite
                )

                self._library_grid.addWidget(
                    card,
                    index // self._library_columns,
                    index % self._library_columns
                )
                self.queue_thumbnail_for_card(card)

        except Exception as exc:
            self._library_load_timer.stop()
            self._library_indicator_timer.stop()
            self._library_grid = None

            QMessageBox.critical(
                self,
                "Error al cargar la biblioteca",
                f"No se pudieron crear las tarjetas:\\n{exc}"
            )
            return

        self._library_next_index = end

        # Actualizar el texto solo si el indicador ya se hizo visible.
        if self._library_indicator_visible:
            if self._library_count_label is not None:
                self._library_count_label.setText(
                    f"Cargando {end} de {total} mangas..."
                )

        if end < total:
            self._library_load_timer.start(8)
        else:
            # Si terminó antes de 300 ms, no mostrar el indicador.
            self._library_indicator_timer.stop()

            if self._library_count_label is not None:
                self._library_count_label.setText(
                    f"{total} manga{'s' if total != 1 else ''}"
                )

            self._library_grid = None
            self._library_records = []

    def show_empty_state(self):
        panel = QFrame()
        panel.setObjectName("MangaCard")

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(30, 45, 30, 45)
        layout.setAlignment(Qt.AlignCenter)

        if self.current_section == "Favoritos":
            heading = "Aún no tienes mangas favoritos"
            description = (
                "Haz clic derecho sobre un manga y selecciona "
                "«Añadir a favoritos» para guardarlo aquí."
            )
            button_text = "Ir a mi biblioteca"
            action = lambda: self.change_section("Biblioteca")

        elif self.current_section == "Leyendo":
            heading = "No tienes mangas en lectura"
            description = (
                "Los mangas cuyo estado sea «Leyendo» "
                "aparecerán en esta sección."
            )
            button_text = "Ver mi biblioteca"
            action = lambda: self.change_section("Biblioteca")

        elif self.search.text().strip():
            heading = "No se encontraron mangas"
            description = (
                "No hay resultados que coincidan con tu búsqueda."
            )
            button_text = "Limpiar búsqueda"
            action = self.search.clear

        else:
            heading = "Tu biblioteca está vacía"
            description = (
                "Añade tu primer manga para comenzar "
                "a construir tu biblioteca."
            )
            button_text = "+ Añadir mi primer manga"
            action = self.add_manga

        colors = self.get_theme_surface_colors()

        heading_label = QLabel(heading)
        heading_label.setAlignment(Qt.AlignCenter)
        heading_label.setStyleSheet(f"""
            font-size: 18pt;
            font-weight: 700;
            color: {colors["text"]};
            background: transparent;
            border: none;
        """)

        description_label = QLabel(description)
        description_label.setObjectName("Muted")
        description_label.setAlignment(Qt.AlignCenter)
        description_label.setWordWrap(True)

        button = QPushButton(button_text)
        button.setObjectName("PrimaryButton")
        button.clicked.connect(action)

        layout.addWidget(heading_label)
        layout.addSpacing(10)
        layout.addWidget(description_label)
        layout.addSpacing(20)
        layout.addWidget(button, alignment=Qt.AlignCenter)

        self.page_layout.addWidget(panel, 1)

    # --------------------------------------------------
    # FICHA DEL MANGA
    # --------------------------------------------------

    def open_manga(self, manga_id):
        try:
            self.show_manga_detail(manga_id)
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error al abrir el manga",
                f"No se pudo construir la ficha:\n{exc}"
            )
            self.back_to_library()

    def show_manga_detail(self, manga_id):
        manga = self.db.get_manga(manga_id)

        if not manga:
            QMessageBox.warning(
                self,
                "Manga no encontrado",
                "No se pudo encontrar este manga en la biblioteca."
            )
            self.back_to_library()
            return

        self.update_sidebar_counts()
        self.selected_manga_id = manga_id
        self._stash_library_page()
        self.clear_page(preserve_library=True)

        # Acciones
        actions = QHBoxLayout()

        back_button = QPushButton("← Volver a la biblioteca")
        back_button.setObjectName("SecondaryButton")
        back_button.clicked.connect(self.back_to_library)

        import_button = QPushButton("＋ Importar tomos")
        import_button.clicked.connect(
            lambda checked=False, mid=manga_id, btn=import_button:
            self.show_import_menu(mid, btn)
        )

        edit_button = QPushButton("Editar manga")
        edit_button.setObjectName("PrimaryButton")
        edit_button.clicked.connect(
            lambda: self.edit_manga(manga_id)
        )

        actions.addWidget(back_button)
        actions.addStretch()
        actions.addWidget(import_button)
        actions.addWidget(edit_button)
        self.page_layout.addLayout(actions)

        # Área de contenido
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        colors = self.get_theme_surface_colors()
        scroll.setStyleSheet(
            f"QScrollArea {{ background-color: {colors['page']}; border: none; }}"
        )

        body = QWidget()
        body.setStyleSheet(
            f"background-color: {colors['page']};"
        )

        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(2, 4, 8, 8)
        body_layout.setSpacing(18)

        volume_count = int(manga.get("volume_count", 0) or 0)

        # Panel principal
        hero = RoundedHeroFrame()
        hero.setObjectName("MangaCard")
        hero.setMinimumHeight(350)

        hero_stack = QStackedLayout(hero)
        hero_stack.setContentsMargins(0, 0, 0, 0)
        hero_stack.setStackingMode(QStackedLayout.StackAll)

        cover_path = manga.get("cover_path") or ""

        # Fondo difuminado: resolución limitada para evitar cargar el original.
        background_pixmap = load_thumbnail(
            cover_path,
            QSize(900, 600),
            self.settings
        )

        # Portada visible: solo necesita el tamaño de presentación.
        cover_pixmap = load_thumbnail(
            cover_path,
            QSize(440, 620),
            self.settings
        )

        try:
            blur_radius = int(
                self.settings.value("appearance/cover_blur", 16)
            )
        except (TypeError, ValueError):
            blur_radius = 16

        blur_radius = max(0, min(blur_radius, 50))

        background = BlurredCoverLabel(
            background_pixmap,
            blur_radius
        )
        hero_stack.addWidget(background)

        overlay = QWidget()
        overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
        overlay.setStyleSheet(f"""
            background-color: {colors["overlay"]};
            border-radius: 7px;
        """)
        hero_stack.addWidget(overlay)

        if cover_pixmap.isNull():
            background.hide()
            overlay.hide()

        hero_content = QWidget()
        hero_content.setStyleSheet("background: transparent;")

        hero_layout = QHBoxLayout(hero_content)
        hero_layout.setContentsMargins(18, 18, 18, 18)
        hero_layout.setSpacing(18)

        cover = QLabel()
        cover.setObjectName("CoverPlaceholder")
        cover.setProperty("missing", cover_pixmap.isNull())
        cover.setFixedSize(220, 310)
        cover.setAlignment(Qt.AlignCenter)

        if cover_pixmap.isNull():
            cover.setText("NO COVER\n\n＋")
        else:
            cover.setPixmap(
                cover_pixmap.scaled(
                    cover.size(),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation
                )
            )

        hero_layout.addWidget(cover, alignment=Qt.AlignTop)

        info_panel = QFrame()
        info_panel.setObjectName("MangaInfoPanel")
        info_panel.setMinimumWidth(0)
        info_panel.setStyleSheet("""
            QFrame#MangaInfoPanel {
                background: transparent;
                border: none;
            }
        """)
        info_panel.setSizePolicy(
            QSizePolicy.Expanding,
            QSizePolicy.Preferred
        )

        info_layout = QVBoxLayout(info_panel)
        info_layout.setContentsMargins(4, 4, 4, 4)
        info_layout.setSpacing(9)

        # Cuadros de información
        def create_info_box(
            text,
            text_color,
            font_size="10pt",
            font_weight="400",
            font_family="Segoe UI"
        ):
            current_theme = str(
                self.settings.value("appearance/theme", "dark")
            ).lower()

            if current_theme == "light":
                light_colors = {
                    "#FFFFFF": "#202735",
                    "#A78BFA": "#7046A5",
                    "#C4CDD8": "#4B5563",
                    "#66C0F4": "#176B9A",
                    "#7EE0B8": "#187653",
                }
                text_color = light_colors.get(
                    str(text_color).upper(),
                    "#202735"
                )

            box = QFrame()
            box.setObjectName("MangaInfoBox")
            box_colors = self.get_theme_surface_colors()

            box.setStyleSheet(f"""
                QFrame#MangaInfoBox {{
                    background-color: {box_colors["info_box"]};
                    border: 1px solid {box_colors["info_border"]};
                    border-radius: 8px;
                }}
            """)

            box_layout = QHBoxLayout(box)
            box_layout.setContentsMargins(10, 6, 10, 6)
            box_layout.setSpacing(0)

            label = QLabel(str(text or ""))
            label.setObjectName("MangaInfoBoxText")
            label.setTextFormat(Qt.PlainText)
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)

            label.setStyleSheet(f"""
                QLabel#MangaInfoBoxText {{
                    color: {text_color};
                    font-family: "{font_family}";
                    font-size: {font_size};
                    font-weight: {font_weight};
                    background: transparent;
                    border: none;
                    padding: 0;
                    margin: 0;
                }}
            """)

            label.ensurePolished()

            text_width = label.fontMetrics().horizontalAdvance(
                label.text()
            )

            available_width = info_panel.width() or 600
            max_width = max(100, min(600, available_width - 24))
            content_width = min(max(text_width + 4, 1), max_width)

            label.setFixedWidth(content_width)
            label.setSizePolicy(
                QSizePolicy.Fixed,
                QSizePolicy.Preferred
            )

            box_layout.addWidget(label)
            box.setMaximumWidth(max_width + 22)
            box.setSizePolicy(
                QSizePolicy.Fixed,
                QSizePolicy.Preferred
            )

            return box

        def add_info(text, color, **kwargs):
            info_layout.addWidget(
                create_info_box(text, color, **kwargs),
                0,
                Qt.AlignLeft
            )

        add_info(
            manga.get("title", "Sin título"),
            "#FFFFFF",
            font_size="20pt",
            font_weight="750",
            font_family="Bahnschrift"
        )

        add_info(
            manga.get("original_title") or "Sin título original",
            "#A78BFA"
        )

        for label_text, value in (
            ("Autor", manga.get("author")),
            ("Ilustrador", manga.get("artist")),
            ("Editorial", manga.get("publisher")),
        ):
            add_info(
                f"{label_text}: {value or 'Sin especificar'}",
                "#C4CDD8"
            )

        status_text = STATUS_LABELS.get(
            manga.get("status"), "Pendiente"
        )

        add_info(
            f"Estado: {status_text}",
            "#66C0F4",
            font_size="9pt",
            font_weight="700",
            font_family="Bahnschrift"
        )

        volume_word = "tomo" if volume_count == 1 else "tomos"

        add_info(
            f"{volume_count} {volume_word} registrados",
            "#7EE0B8",
            font_size="9pt",
            font_weight="700",
            font_family="Bahnschrift"
        )

        info_layout.addStretch()
        hero_layout.addWidget(info_panel, 1)

        hero_stack.addWidget(hero_content)
        hero_stack.setCurrentWidget(hero_content)
        body_layout.addWidget(hero)

        # Descripción
        description_panel = QFrame()
        description_panel.setObjectName("MangaCard")

        description_layout = QVBoxLayout(description_panel)
        description_layout.setContentsMargins(20, 18, 20, 18)
        description_layout.setSpacing(10)

        description_heading = QLabel("Descripción")
        description_heading.setObjectName("StatusTag")

        description_text = QLabel(
            manga.get("description")
            or "No hay descripción registrada."
        )
        description_text.setObjectName("Muted")
        description_text.setWordWrap(True)
        description_text.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )

        description_layout.addWidget(description_heading)
        description_layout.addWidget(description_text)
        body_layout.addWidget(description_panel)

        # Tomos
        volumes_panel = QFrame()
        volumes_panel.setObjectName("MangaCard")

        volumes_layout = QVBoxLayout(volumes_panel)
        volumes_layout.setContentsMargins(20, 18, 20, 18)
        volumes_layout.setSpacing(12)

        volumes_heading = QLabel(f"Tomos ({volume_count})")
        volumes_heading.setObjectName("StatusTag")
        volumes_layout.addWidget(volumes_heading)

        if volume_count == 0:
            empty = QLabel(
                "Todavía no has agregado tomos a este manga.\n"
                "Importa tus archivos CBZ, CBR o PDF para comenzar a leer."
            )
            empty.setObjectName("Muted")
            empty.setWordWrap(True)
            volumes_layout.addWidget(empty)

        else:
            batch_size = int(
                self.settings.value("performance/batch_size", 15)
            )
            batch_size = max(1, min(batch_size, 100))
            next_offset = 0

            def create_volume_row(volume):
                row = ClickableVolumeRow()
                row.setObjectName("MangaCard")
                row.clicked.connect(
                    lambda item=volume: self.open_volume(item)
                )

                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(12, 10, 12, 10)
                row_layout.setSpacing(12)

                # Portada
                thumb = QLabel()
                thumb.setObjectName("CoverPlaceholder")
                thumb.setAttribute(
                    Qt.WA_TransparentForMouseEvents
                )
                thumb.setFixedSize(54, 76)
                thumb.setAlignment(Qt.AlignCenter)

                pixmap = load_thumbnail(
                    volume.get("cover_path") or "",
                    thumb.size(),
                    self.settings
                )

                thumb.setProperty("missing", pixmap.isNull())
                if pixmap.isNull():
                    thumb.setText("SIN\nPORTADA")
                else:
                    thumb.setPixmap(pixmap)

                row_layout.addWidget(thumb)

                # Datos
                details = QVBoxLayout()
                details.setSpacing(5)

                number = volume.get("volume_number") or "Sin número"
                name = volume.get("title") or f"Tomo {number}"

                name_label = QLabel(name)
                name_label.setObjectName("CardTitle")
                name_label.setAttribute(
                    Qt.WA_TransparentForMouseEvents
                )

                file_name = Path(
                    volume.get("cbz_path") or ""
                ).name or "Archivo CBZ no especificado"

                file_label = QLabel(file_name)
                file_label.setObjectName("Muted")
                file_label.setAttribute(
                    Qt.WA_TransparentForMouseEvents
                )

                details.addWidget(name_label)
                details.addWidget(file_label)

                # Progreso
                total_pages = int(volume.get("total_pages", 0) or 0)
                last_page = int(volume.get("last_page", 0) or 0)

                progress = 0

                if total_pages > 0:
                    pages_read = min(last_page + 1, total_pages)
                    progress = round(pages_read / total_pages * 100)

                    if pages_read >= total_pages:
                        progress_text = (
                            f"Completado · {total_pages}/{total_pages}"
                        )
                    else:
                        progress_text = (
                            f"Página {pages_read}/{total_pages} · {progress}%"
                        )
                else:
                    progress_text = "Sin comenzar"

                progress_layout = QHBoxLayout()
                progress_layout.setSpacing(9)

                progress_bar = QProgressBar()
                progress_bar.setRange(0, 100)
                progress_bar.setValue(progress)
                progress_bar.setTextVisible(False)
                progress_bar.setFixedHeight(7)
                progress_bar.setAttribute(
                    Qt.WA_TransparentForMouseEvents
                )

                theme = str(
                    self.settings.value("appearance/theme", "dark")
                ).lower()

                accent = str(
                    self.settings.value("appearance/accent", "blue")
                ).lower()

                backgrounds = {
                    "light": "#dce2e9",
                    "oled": "#202020",
                    "dark": "#303641",
                }

                accents = {
                    "blue": {
                        "light": "#247db5",
                        "dark": "#66c0f4",
                    },
                    "green": {
                        "light": "#16834b",
                        "dark": "#65ff9b",
                    },
                    "purple": {
                        "light": "#7650c7",
                        "dark": "#b69cff",
                    },
                }

                progress_background = backgrounds.get(
                    theme, backgrounds["dark"]
                )

                accent_theme = (
                    "light" if theme == "light" else "dark"
                )

                progress_accent = accents.get(
                    accent, accents["blue"]
                ).get(accent_theme)

                progress_bar.setStyleSheet(f"""
                    QProgressBar {{
                        background-color: {progress_background};
                        border: none;
                        border-radius: 3px;
                    }}
                    QProgressBar::chunk {{
                        background-color: {progress_accent};
                        border-radius: 3px;
                    }}
                """)

                progress_label = QLabel(progress_text)
                progress_label.setObjectName("Muted")
                progress_label.setStyleSheet("font-size: 8pt;")
                progress_label.setAttribute(
                    Qt.WA_TransparentForMouseEvents
                )

                progress_layout.addWidget(progress_bar, 1)
                progress_layout.addWidget(progress_label)
                details.addLayout(progress_layout)
                details.addStretch()

                row_layout.addLayout(details, 1)

                # Opciones
                options = QPushButton("⋮")
                options.setObjectName("VolumeOptionsButton")
                options.setFixedSize(44, 44)
                options.setCursor(Qt.PointingHandCursor)
                options.setToolTip("Opciones del tomo")
                options.clicked.connect(
                    lambda checked=False, item=volume, button=options:
                    self.show_volume_menu(manga_id, item, button)
                )

                row_layout.addWidget(options)
                return row

            load_more_button = QPushButton()
            load_more_button.setObjectName("SecondaryButton")
            load_more_button.setCursor(Qt.PointingHandCursor)

            def load_next_volume_batch():
                nonlocal next_offset

                volumes_layout.removeWidget(load_more_button)
                load_more_button.hide()

                try:
                    batch = self.db.list_volumes(
                        manga_id,
                        limit=batch_size,
                        offset=next_offset
                    )
                except Exception as exc:
                    QMessageBox.critical(
                        self,
                        "Error al cargar tomos",
                        f"No se pudieron cargar los tomos:\n{exc}"
                    )

                    load_more_button.setText("Reintentar carga")
                    volumes_layout.addWidget(
                        load_more_button,
                        alignment=Qt.AlignCenter
                    )
                    load_more_button.show()
                    return

                if not batch:
                    return

                for volume in batch:
                    volumes_layout.addWidget(
                        create_volume_row(volume)
                    )

                next_offset += len(batch)
                remaining = max(0, volume_count - next_offset)

                if remaining > 0:
                    next_count = min(batch_size, remaining)
                    load_more_button.setText(
                        f"＋ Cargar siguientes {next_count} tomos"
                        f"  ·  Quedan {remaining}"
                    )
                    volumes_layout.addWidget(
                        load_more_button,
                        alignment=Qt.AlignCenter
                    )
                    load_more_button.show()

            load_more_button.clicked.connect(load_next_volume_batch)
            load_next_volume_batch()

        body_layout.addWidget(volumes_panel)
        body_layout.addStretch()

        scroll.setWidget(body)
        self.page_layout.addWidget(scroll, 1)

    # --------------------------------------------------
    # IMPORTAR ARCHIVOS
    # --------------------------------------------------

    @staticmethod
    def parse_cbz_filename(file_path):
        stem = Path(file_path).stem

        patterns = (
            r"(?i)(?:vol(?:ume|umen)?|tomo)\s*\.?\s*#?\s*(\d+(?:[.,]\d+)?)",
            r"(?i)(?:^|[\s._-])v\s*\.?\s*(\d+(?:[.,]\d+)?)",
            r"(?:^|[\s._()-])(\d{1,4}(?:[.,]\d+)?)$",
        )

        for pattern in patterns:
            match = re.search(pattern, stem)
            if match:
                number = match.group(1)
                return number, f"Tomo {number}"

        return "", stem

    def show_import_menu(self, manga_id, anchor_button):
        menu = QMenu(self)
        single = menu.addAction("📄  Importar tomo")
        folder = menu.addAction("📁  Importar carpeta con tomos")

        selected = menu.exec(
            anchor_button.mapToGlobal(
                anchor_button.rect().bottomLeft()
            )
        )

        if selected == single:
            self.import_volume_files(manga_id, "file")
        elif selected == folder:
            self.import_volume_files(manga_id, "folder")

    def import_volume_files(self, manga_id, mode="file"):
        extensions = {".cbz", ".cbr", ".pdf"}
        filenames = []

        if mode == "file":
            filename, _ = QFileDialog.getOpenFileName(
                self,
                "Importar tomo",
                "",
                "Archivos de manga (*.cbz *.cbr *.pdf)"
            )

            if not filename:
                return

            filenames = [filename]

        elif mode == "folder":
            folder = QFileDialog.getExistingDirectory(
                self,
                "Seleccionar carpeta con tomos",
                ""
            )

            if not folder:
                return

            try:
                filenames = [
                    str(path)
                    for path in sorted(
                        Path(folder).iterdir(),
                        key=lambda item: item.name.casefold()
                    )
                    if path.is_file()
                    and path.suffix.lower() in extensions
                ]
            except OSError as exc:
                QMessageBox.critical(
                    self,
                    "Error al acceder a la carpeta",
                    f"No se pudo leer la carpeta:\n{exc}"
                )
                return

            if not filenames:
                QMessageBox.information(
                    self,
                    "Sin archivos compatibles",
                    "La carpeta no contiene archivos CBZ, CBR o PDF."
                )
                return
        else:
            return

        imported = 0
        duplicates = 0
        invalid_details = []

        for filename in filenames:
            file_path = Path(filename)

            if (
                not file_path.is_file()
                or file_path.suffix.lower() not in extensions
            ):
                invalid_details.append(
                    f"{file_path.name}: formato no válido."
                )
                continue

            try:
                if self.db.volume_path_exists(
                    manga_id, str(file_path)
                ):
                    duplicates += 1
                    continue
            except Exception as exc:
                invalid_details.append(
                    f"{file_path.name}: error de base de datos: {exc}"
                )
                continue

            cover_path = ""

            try:
                cover_path = extract_archive_cover(file_path)
                number, title = self.parse_cbz_filename(file_path)

                self.db.add_volume(
                    manga_id,
                    {
                        "volume_number": number,
                        "title": title,
                        "cbz_path": str(file_path),
                        "cover_path": cover_path,
                    }
                )

                imported += 1

            except Exception as exc:
                if cover_path:
                    try:
                        delete_managed_cover(cover_path)
                    except OSError:
                        pass

                invalid_details.append(
                    f"{file_path.name}: {exc}"
                )

        self.show_manga_detail(manga_id)

        summary = [
            f"Tomos importados: {imported}",
            f"Duplicados omitidos: {duplicates}",
            f"Archivos no importados: {len(invalid_details)}",
        ]

        if invalid_details:
            summary.extend(["", "Detalles:"])
            summary.extend(
                f"• {detail}"
                for detail in invalid_details[:8]
            )

            remaining = len(invalid_details) - 8
            if remaining > 0:
                summary.append(f"Y otros {remaining} archivos...")

        QMessageBox.information(
            self,
            "Importación finalizada",
            "\n".join(summary)
        )

    # --------------------------------------------------
    # LECTOR
    # --------------------------------------------------

    def open_volume(self, volume):
        try:
            manga_id = volume["manga_id"]

            # Construir el lector fuera del contenedor visible evita que Qt
            # llegue a mostrarlo brevemente con su geometría provisional
            # (el pequeño rectángulo que podía parpadear al abrir un tomo).
            # Se incorpora al área de lectura solo cuando toda la interfaz
            # principal ya está preparada.
            reader = MangaReaderWidget(
                volume,
                self.db,
                parent=None,
                settings=self.settings
            )
            reader.setAttribute(Qt.WA_DontShowOnScreen, True)

            # El estado pasa a Leyendo solo cuando el lector se construyó
            # correctamente. La base de datos respeta auto_status=0.
            if self.db.mark_manga_reading_if_automatic(manga_id):
                self.update_sidebar_counts()

            reader.back_requested.connect(
                lambda mid=manga_id: self.return_from_reader(mid)
            )

            self.clear_page(preserve_library=True)
            self.top_bar.hide()

            if self.full_window_reading:
                self.sidebar.hide()
                self.page_layout.setContentsMargins(0, 0, 0, 0)
                self.page_layout.setSpacing(0)
            else:
                self.sidebar.show()
                self.page_layout.setContentsMargins(28, 25, 28, 24)
                self.page_layout.setSpacing(16)

            self.active_reader = reader
            reader.setParent(self.page_area, Qt.Widget)
            self.page_layout.addWidget(reader, 1)
            reader.setAttribute(Qt.WA_DontShowOnScreen, False)
            reader.show()
            reader.setFocus(Qt.OtherFocusReason)

        except Exception as exc:
            failed_reader = locals().get("reader")
            if failed_reader is not None:
                try:
                    failed_reader.close_archive()
                    failed_reader.deleteLater()
                except Exception:
                    pass
            QMessageBox.critical(
                self,
                "Error al abrir el tomo",
                f"No se pudo abrir el archivo:\n\n{exc}"
            )

    def return_from_reader(self, manga_id):
        if self.active_reader is not None:
            self.active_reader.close_archive()
            self.active_reader = None

        self.cleanup_orphaned_covers()

        self.top_bar.show()
        self.sidebar.show()
        self.page_layout.setContentsMargins(28, 25, 28, 24)
        self.page_layout.setSpacing(16)

        self.show_manga_detail(manga_id)

    # --------------------------------------------------
    # OPCIONES DE TOMOS
    # --------------------------------------------------

    def show_volume_menu(self, manga_id, volume, anchor_button):
        menu = QMenu(self)
        cover_path = volume.get("cover_path") or ""

        cover_action = menu.addAction(
            "🔄  Cambiar portada"
            if cover_path
            else "🖼️  Agregar portada"
        )

        remove_cover_action = menu.addAction(
            "🗑️  Eliminar portada"
        )
        remove_cover_action.setEnabled(bool(cover_path))

        menu.addSeparator()

        rename_action = menu.addAction("✏️  Cambiar nombre del tomo")
        delete_action = menu.addAction("🗑️  Eliminar tomo")

        selected = menu.exec(
            anchor_button.mapToGlobal(
                anchor_button.rect().bottomLeft()
            )
        )

        if selected == cover_action:
            self.add_or_change_volume_cover(manga_id, volume)
        elif selected == remove_cover_action:
            self.remove_volume_cover(manga_id, volume)
        elif selected == rename_action:
            self.rename_volume(manga_id, volume)
        elif selected == delete_action:
            self.delete_volume(manga_id, volume)

    def rename_volume(self, manga_id, volume):
        number = volume.get("volume_number") or ""
        current_title = (
            volume.get("title")
            or (f"Tomo {number}" if number else "Nuevo tomo")
        )

        new_title, accepted = QInputDialog.getText(
            self,
            "Cambiar nombre del tomo",
            "Escribe el nuevo nombre:",
            QLineEdit.Normal,
            current_title
        )

        if not accepted:
            return

        new_title = new_title.strip()

        if not new_title:
            QMessageBox.warning(
                self,
                "Nombre no válido",
                "El nombre del tomo no puede estar vacío."
            )
            return

        try:
            self.db.update_volume_title(volume["id"], new_title)
            self.show_manga_detail(manga_id)
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error al cambiar nombre",
                f"No se pudo cambiar el nombre:\n{exc}"
            )

    def add_or_change_volume_cover(self, manga_id, volume):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar portada del tomo",
            "",
            "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp)"
        )

        if not filename:
            return

        old_cover = volume.get("cover_path") or ""

        if old_cover:
            answer = QMessageBox.question(
                self,
                "Cambiar portada",
                "¿Quieres reemplazar la portada actual?\n\n"
                "La copia anterior se eliminará si ya no está "
                "siendo utilizada por otro registro.\n\n"
                "El archivo CBZ original no será modificado.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )

            if answer != QMessageBox.Yes:
                return

        new_cover = None

        try:
            new_cover = store_cover(filename, "volume")

            try:
                self.db.update_volume_cover(volume["id"], new_cover)
            except Exception:
                delete_managed_cover(new_cover)
                raise

            if old_cover:
                self.cleanup_unused_cover(old_cover)

            self.show_manga_detail(manga_id)

        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error al cambiar portada",
                f"No se pudo actualizar la portada:\n{exc}"
            )

    def remove_volume_cover(self, manga_id, volume):
        cover_path = volume.get("cover_path") or ""

        if not cover_path:
            return

        answer = QMessageBox.question(
            self,
            "Eliminar portada del tomo",
            "¿Quieres eliminar esta portada?\n\n"
            "El tomo y su archivo CBZ original permanecerán intactos.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        try:
            self.db.update_volume_cover(volume["id"], "")
            self.cleanup_unused_cover(cover_path)
            self.cleanup_orphaned_covers()
            self.show_manga_detail(manga_id)
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error",
                f"No se pudo quitar la portada:\n{exc}"
            )

    def delete_volume(self, manga_id, volume):
        number = volume.get("volume_number") or ""
        name = volume.get("title") or f"Tomo {number}".strip()
        cbz_name = Path(volume.get("cbz_path") or "").name

        answer = QMessageBox.question(
            self,
            "Eliminar tomo",
            f"¿Quieres eliminar «{name}»?\n\n"
            "El tomo desaparecerá de la ficha del manga.\n"
            "El archivo CBZ original NO será eliminado.\n"
            f"Archivo: {cbz_name or 'No especificado'}",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        try:
            cover_path = self.db.delete_volume(volume["id"])

            if cover_path:
                self.cleanup_unused_cover(cover_path)

            self.cleanup_orphaned_covers()
            self.show_manga_detail(manga_id)

        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error al eliminar tomo",
                f"No se pudo eliminar el tomo:\n{exc}"
            )

    # --------------------------------------------------
    # PORTADAS
    # --------------------------------------------------

    def cleanup_orphaned_covers(self):
        """Limpia portadas administradas sin referencias, protegiendo el lector activo."""
        protected = []
        reader = getattr(self, "active_reader", None)
        if reader is not None:
            volume = getattr(reader, "volume", None)
            if isinstance(volume, dict):
                active_cover = volume.get("cover_path")
                if active_cover:
                    protected.append(active_cover)

        self._last_cover_cleanup = cleanup_orphaned_managed_covers(
            self.db,
            protected_paths=protected,
        )
        return self._last_cover_cleanup

    def cleanup_unused_cover(self, cover_path):
        if not cover_path:
            return

        if self.db.is_cover_referenced(cover_path):
            return

        try:
            delete_managed_cover(cover_path)
        except OSError as exc:
            QMessageBox.warning(
                self,
                "No se pudo eliminar la portada",
                f"La portada dejó de estar asignada, pero no se pudo "
                f"borrar su copia:\n{exc}"
            )

    def prepare_manga_values(self, dialog, existing_cover=""):
        values = dialog.values()

        cover_selected = values.pop("cover_selected", False)
        remove_requested = values.pop("remove_cover", False)

        new_cover = None

        if cover_selected:
            new_cover = store_cover(values["cover_path"], "manga")
            values["cover_path"] = new_cover
        elif remove_requested:
            values["cover_path"] = ""
        else:
            values["cover_path"] = existing_cover or ""

        return values, new_cover

    # --------------------------------------------------
    # AÑADIR Y EDITAR MANGA
    # --------------------------------------------------

    def edit_manga(self, manga_id):
        manga = self.db.get_manga(manga_id)

        if not manga:
            return

        old_cover = manga.get("cover_path") or ""
        dialog = AddMangaDialog(self, manga)

        if dialog.exec() != QDialog.Accepted:
            return

        if old_cover and (
            dialog.cover_selected or dialog.remove_cover_requested
        ):
            answer = QMessageBox.question(
                self,
                "Confirmar cambio de portada",
                "La portada anterior dejará de estar asignada. "
                "La imagen original de tu computadora no se eliminará.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )

            if answer != QMessageBox.Yes:
                return

        new_cover = None

        try:
            values, new_cover = self.prepare_manga_values(
                dialog, old_cover
            )

            try:
                self.db.update_manga(manga_id, values)
            except Exception:
                if new_cover:
                    delete_managed_cover(new_cover)
                raise

            if old_cover != values["cover_path"]:
                self.cleanup_unused_cover(old_cover)

            self.show_manga_detail(manga_id)

        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error",
                f"No se pudo modificar el manga:\n{exc}"
            )

    def add_manga(self):
        dialog = AddMangaDialog(self)

        if dialog.exec() != QDialog.Accepted:
            return

        new_cover = None

        try:
            values, new_cover = self.prepare_manga_values(dialog)

            try:
                self.db.add_manga(values)
            except Exception:
                if new_cover:
                    delete_managed_cover(new_cover)
                raise

            self.refresh_library()

        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error",
                f"No se pudo añadir el manga:\n{exc}"
            )

    def delete_manga(self, manga_id):
        manga = self.db.get_manga(manga_id)

        if not manga:
            return

        volumes = self.db.list_volumes(manga_id)
        volume_count = len(volumes)
        word = "tomo" if volume_count == 1 else "tomos"

        answer = QMessageBox.question(
            self,
            "Eliminar manga",
            f"¿Quieres eliminar «{manga['title']}» de tu biblioteca?\n\n"
            f"También se eliminarán sus {volume_count} {word} registrados.\n\n"
            "Los archivos CBZ originales y las imágenes originales "
            "de tu computadora NO serán eliminados.\n\n"
            "Esta operación no se puede deshacer.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        try:
            cover_paths = self.db.delete_manga(manga_id)

            for path in set(cover_paths or []):
                self.cleanup_unused_cover(path)

            self.cleanup_orphaned_covers()
            self.selected_manga_id = None
            self.refresh_library()

        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error al eliminar manga",
                f"No se pudo eliminar el manga:\n{exc}"
            )

    # --------------------------------------------------
    # BARRA DE TÍTULO DE WINDOWS
    # --------------------------------------------------

    def update_windows_titlebar(self, animate=False):
        """Aplica DWM directamente al HWND de la ventana principal."""
        theme = str(
            self.settings.value("appearance/theme", "dark")
        ).lower().strip()
        result = apply_native_titlebar_theme(
            self,
            theme,
            animate=bool(animate),
            duration_ms=480,
        )
        self._last_native_titlebar_result = result
        return result

    def showEvent(self, event):
        super().showEvent(event)
        # Espera a que Qt complete la creación/asignación del HWND de Windows.
        QTimer.singleShot(80, self.update_windows_titlebar)
        if self._brand_logo_intro_pending:
            QTimer.singleShot(40, self._animate_brand_logo_intro)

    # --------------------------------------------------
    # CERRAR
    # --------------------------------------------------

    def closeEvent(self, event):
        update_timer = getattr(self, "_auto_update_timer", None)
        if update_timer is not None:
            update_timer.stop()

        update_worker = getattr(self, "_update_worker", None)
        if update_worker is not None and update_worker.isRunning():
            update_worker.wait(7000)

        cleanup_timer = getattr(self, "_orphan_cover_cleanup_timer", None)
        if cleanup_timer is not None:
            cleanup_timer.stop()

        if self.active_reader is not None:
            self.active_reader.close_archive()
            self.active_reader = None

        self.cleanup_orphaned_covers()

        worker = self._auto_backup_worker
        if worker is not None and worker.isRunning():
            worker.wait()

        if self._auto_backup_worker is not None:
            self.on_automatic_backup_finished()

        self._discard_cached_library_page()
        for section in tuple(self._section_page_cache):
            self._discard_section_page_cache(section)
        self._invalidate_thumbnail_queue()
        self._thumbnail_pool.clear()
        self._thumbnail_pool.waitForDone(5000)

        super().closeEvent(event)
