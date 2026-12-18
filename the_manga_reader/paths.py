
import os
from pathlib import Path


def get_data_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")

    if local_app_data:
        base = Path(local_app_data)
    else:
        base = Path.home() / ".local" / "share"

    data_dir = base / "TheMangaReader"
    data_dir.mkdir(parents=True, exist_ok=True)

    return data_dir


DATA_DIR = get_data_dir()
DATABASE_PATH = DATA_DIR / "library.db"

COVERS_DIR = DATA_DIR / "covers"
MANGA_COVERS_DIR = COVERS_DIR / "manga"
VOLUME_COVERS_DIR = COVERS_DIR / "volumes"

MANGA_COVERS_DIR.mkdir(parents=True, exist_ok=True)
VOLUME_COVERS_DIR.mkdir(parents=True, exist_ok=True)


# Todas las copias de seguridad viven dentro de la carpeta de datos.
BACKUPS_DIR = DATA_DIR / "backups"
AUTO_BACKUPS_DIR = BACKUPS_DIR / "automatic"
MANUAL_BACKUPS_DIR = BACKUPS_DIR / "manual"
PRE_RESTORE_BACKUPS_DIR = BACKUPS_DIR / "pre_restore"
