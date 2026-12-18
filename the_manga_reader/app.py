
import sys

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings

from .native_window_theme import install_native_window_theme_filter
from .i18n import install_language_support

from .database import Database
from .paths import DATA_DIR, DATABASE_PATH
from .version import APP_VERSION
from .ui.main_window import MainWindow
from .ui.backups import migrate_legacy_backup_directory


def run():
    app = QApplication(sys.argv)
    app.setApplicationName("The Manga Reader")
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName("The Manga Reader")

    # Carga el idioma guardado antes de construir los widgets.
    language_settings = QSettings("TheMangaReader", "TheMangaReader")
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
