
import sys

from pathlib import Path

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings
from PySide6.QtGui import QIcon

from .native_window_theme import install_native_window_theme_filter
from .i18n import install_language_support

from .database import Database
from .paths import DATA_DIR, DATABASE_PATH
from .version import APP_VERSION
from .ui.main_window import MainWindow
from .ui.backups import migrate_legacy_backup_directory


def _resource_path(relative_path):
    """Resuelve recursos desde el proyecto o desde el bundle de PyInstaller."""
    bundle_root = getattr(sys, "_MEIPASS", None)
    base_path = Path(bundle_root) if bundle_root else Path(__file__).resolve().parents[1]
    return base_path / relative_path


def run():
    app = QApplication(sys.argv)
    app.setApplicationName("The Manga Reader")
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("The Manga Reader")

    # Lee idioma y tema guardados antes de construir las ventanas.
    language_settings = QSettings("TheMangaReader", "TheMangaReader")
    saved_theme = str(
        language_settings.value("appearance/theme", "dark") or "dark"
    ).lower().strip()

    # El icono estático del EXE/Explorador es negro; el icono de la ventana
    # y la barra de tareas cambia a blanco en los temas oscuro y OLED.
    icon_name = (
        "TheMangaReader_Dark.ico"
        if saved_theme in ("dark", "oled")
        else "TheMangaReader.ico"
    )
    icon_path = _resource_path(Path("assets") / "branding" / icon_name)
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    # Carga el idioma guardado antes de construir los widgets.
    install_language_support(
        app,
        str(language_settings.value("language", "es") or "es")
    )

    # Aplica el tema nativo de Windows también a diálogos, advertencias,
    # selectores de archivos y demás ventanas auxiliares de Qt.
    install_native_window_theme_filter(app)

    # Migrar respaldos de la carpeta antigua hermana a DATA_DIR/backups.
    # La migración verifica cada archivo y conserva los originales ante errores.
    migration = migrate_legacy_backup_directory(DATA_DIR)
    for migration_error in migration.get("errors", []):
        print(f"[The Manga Reader] No se pudo migrar un respaldo: {migration_error}")

    database = Database(DATABASE_PATH)

    window = MainWindow(database, DATA_DIR)
    window.show()

    sys.exit(app.exec())
