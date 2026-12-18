
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile

from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from contextlib import closing

BACKUP_FORMAT = "the-manga-reader-backup"
BACKUP_VERSION = 1


# ==================================================
# UTILIDADES
# ==================================================

def cover_directories(data_dir):
    covers = Path(data_dir) / "covers"

    return {
        "manga": covers / "manga",
        "volumes": covers / "volumes",
    }


def relative_to(path, directory):
    try:
        return Path(path).resolve(
            strict=False
        ).relative_to(
            Path(directory).resolve(strict=False)
        )
    except (ValueError, OSError):
        return None


def remove_path(path):
    path = Path(path)

    if path.is_symlink() or path.is_file():
        path.unlink(missing_ok=True)
    elif path.exists():
        shutil.rmtree(path)


def get_backup_directories(data_dir):
    """Devuelve la carpeta unificada y sus categorías de respaldos."""
    root = Path(data_dir).expanduser().resolve() / "backups"
    return {
        "root": root,
        "automatic": root / "automatic",
        "manual": root / "manual",
        "pre_restore": root / "pre_restore",
    }


def _file_sha256(path):
    import hashlib
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.digest()


def migrate_legacy_backup_directory(data_dir):
    """
    Migra respaldos desde la antigua carpeta hermana a data_dir/backups.

    Copia, verifica SHA-256 y solo entonces elimina el original. Es idempotente:
    si el destino ya existe y coincide, elimina únicamente la copia antigua.
    Ante cualquier error conserva el original y devuelve el detalle.
    """
    import uuid

    data_path = Path(data_dir).expanduser().resolve()
    legacy = data_path.parent / "TheMangaReader_Backups"
    folders = get_backup_directories(data_path)
    result = {"migrated": 0, "already_present": 0, "skipped": 0, "errors": []}

    # Crear siempre la estructura unificada, incluso en instalaciones nuevas.
    for folder in folders.values():
        folder.mkdir(parents=True, exist_ok=True)

    if not legacy.exists() or not legacy.is_dir() or legacy.is_symlink():
        return result

    for source in sorted(legacy.rglob("*")):
        try:
            if source.is_symlink():
                result["skipped"] += 1
                continue
            if not source.is_file():
                continue

            try:
                relative = source.relative_to(legacy)
            except ValueError:
                result["skipped"] += 1
                continue

            parts = relative.parts
            lower_parts = tuple(part.casefold() for part in parts)
            filename = source.name
            lower_name = filename.casefold()

            if lower_parts and lower_parts[0] in {"prerestore", "pre_restore"}:
                category = "pre_restore"
                relative_target = Path(*parts[1:]) if len(parts) > 1 else Path(filename)
            elif lower_name.startswith("themangareader_auto_"):
                category = "automatic"
                relative_target = Path(filename)
            elif lower_name.startswith("themangareader_pre_restore_"):
                category = "pre_restore"
                relative_target = Path(filename)
            elif source.suffix.casefold() in {".tmrbackup", ".zip"}:
                category = "manual"
                relative_target = Path(*parts)
            else:
                # Preservar cualquier otro archivo antiguo sin mezclarlo con
                # los respaldos administrados ni descartarlo.
                category = "manual"
                relative_target = Path("legacy") / Path(*parts)

            destination_dir = folders[category]
            destination_dir.mkdir(parents=True, exist_ok=True)
            destination = (destination_dir / relative_target).resolve(strict=False)
            if destination_dir.resolve() not in destination.parents:
                result["skipped"] += 1
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)

            if destination.exists():
                if destination.is_file() and _file_sha256(source) == _file_sha256(destination):
                    source.unlink()
                    result["already_present"] += 1
                    continue
                stem, suffix = destination.stem, destination.suffix
                index = 2
                while destination.exists():
                    destination = destination.with_name(f"{stem}_{index}{suffix}")
                    index += 1

            temporary = destination.with_name(destination.name + f".{uuid.uuid4().hex}.migrating")
            try:
                shutil.copy2(source, temporary)
                if _file_sha256(source) != _file_sha256(temporary):
                    raise OSError("La verificación SHA-256 de la copia no coincidió.")
                os.replace(temporary, destination)
                source.unlink()
                result["migrated"] += 1
            finally:
                temporary.unlink(missing_ok=True)

        except Exception as exc:
            result["errors"].append(f"{source}: {exc}")

    # Eliminar únicamente directorios antiguos que hayan quedado vacíos.
    for directory in sorted(legacy.rglob("*"), key=lambda item: len(item.parts), reverse=True):
        if directory.is_dir() and not directory.is_symlink():
            try:
                directory.rmdir()
            except OSError:
                pass
    try:
        legacy.rmdir()
    except OSError:
        pass

    return result


# ==================================================
# VALIDAR BASE DE DATOS
# ==================================================

def validate_database(db_path):
    db_path = Path(db_path)

    if not db_path.is_file():
        raise FileNotFoundError(
            "No se encontró la base de datos."
        )

    with closing(sqlite3.connect(str(db_path))) as conn:

        result = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()

        if not result or result[0] != "ok":
            raise ValueError(
                "La base de datos está dañada."
            )

        tables = {
            row[0]
            for row in conn.execute("""
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
            """).fetchall()
        }

        if not {"manga", "volumes"}.issubset(tables):
            raise ValueError(
                "La base de datos no pertenece a The Manga Reader."
            )

        foreign_errors = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if foreign_errors:
            raise ValueError(
                "La base de datos contiene referencias inconsistentes."
            )

        return {
            "manga_count": conn.execute(
                "SELECT COUNT(*) FROM manga"
            ).fetchone()[0],

            "volume_count": conn.execute(
                "SELECT COUNT(*) FROM volumes"
            ).fetchone()[0],
        }


# ==================================================
# COPIAS DE SEGURIDAD
# ==================================================

def create_backup_archive(data_dir, db_path, destination):

    data_dir = Path(data_dir).resolve()
    db_path = Path(db_path).resolve()
    destination = Path(destination).expanduser().resolve(
        strict=False
    )

    if not db_path.is_file():
        raise FileNotFoundError(
            "No se encontró la base de datos."
        )

    directories = cover_directories(data_dir)

    # Evitar guardar el respaldo dentro de las
    # carpetas que contienen las portadas.
    for directory in directories.values():
        if relative_to(destination, directory) is not None:
            raise ValueError(
                "Guarda el respaldo fuera de las carpetas de portadas."
            )

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    # Recopilar portadas administradas.
    cover_files = []

    for directory in directories.values():

        if not directory.exists():
            continue

        if directory.is_symlink():
            raise ValueError(
                f"La carpeta de portadas es un enlace simbólico: {directory}"
            )

        for file in directory.rglob("*"):

            if not file.is_file() or file.is_symlink():
                continue

            if relative_to(file, directory) is None:
                continue

            cover_files.append(file)

    # Crear una instantánea consistente de SQLite.
    temporary_archive = destination.with_name(
        destination.name + ".tmp"
    )

    temporary_archive.unlink(missing_ok=True)

    try:
        with tempfile.TemporaryDirectory(
            prefix="tmr_backup_",
            dir=str(data_dir)
        ) as temporary_dir:

            snapshot = Path(temporary_dir) / "library.db"

            source = sqlite3.connect(
                str(db_path),
                timeout=30
            )

            target = sqlite3.connect(
                str(snapshot),
                timeout=30
            )

            try:
                source.backup(
                    target,
                    pages=256,
                    sleep=0.05
                )
            finally:
                target.close()
                source.close()

            stats = validate_database(snapshot)

            # Comprobar que las portadas referenciadas
            # estén disponibles antes de crear el respaldo.
            with closing(sqlite3.connect(str(snapshot))) as conn:

                for table, directory in (
                    ("manga", directories["manga"]),
                    ("volumes", directories["volumes"]),
                ):
                    rows = conn.execute(
                        f"SELECT cover_path FROM {table}"
                    ).fetchall()

                    for (cover_path,) in rows:

                        if not cover_path:
                            continue

                        relative = relative_to(
                            cover_path,
                            directory
                        )

                        if relative is not None:
                            if not (directory / relative).is_file():
                                raise FileNotFoundError(
                                    "Falta una portada utilizada por "
                                    f"la biblioteca: {cover_path}"
                                )

            manifest = {
                "format": BACKUP_FORMAT,
                "version": BACKUP_VERSION,
                "created_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "data_dir": str(data_dir),
                "cover_files": len(cover_files),
                "manga_count": stats["manga_count"],
                "volume_count": stats["volume_count"],
            }

            with zipfile.ZipFile(
                temporary_archive,
                "w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=6
            ) as archive:

                archive.writestr(
                    "manifest.json",
                    json.dumps(
                        manifest,
                        indent=2,
                        ensure_ascii=False
                    )
                )

                archive.write(
                    snapshot,
                    "database/library.db"
                )

                for file in cover_files:

                    archive.write(
                        file,
                        file.relative_to(data_dir).as_posix()
                    )

        os.replace(
            temporary_archive,
            destination
        )

    except Exception:
        temporary_archive.unlink(missing_ok=True)
        raise

    return {
        **stats,
        "cover_count": len(cover_files),
        "size_bytes": destination.stat().st_size,
    }


# ==================================================
# VALIDACIÓN DE ARCHIVOS ZIP
# ==================================================

def validate_archive_member(info):

    name = info.filename

    if (
        not name
        or "\\" in name
        or name.startswith("/")
        or info.is_dir()
    ):
        raise ValueError(
            "El respaldo contiene una ruta no permitida."
        )

    parts = name.split("/")

    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(
            "El respaldo contiene una ruta insegura."
        )

    if ":" in parts[0]:
        raise ValueError(
            "El respaldo contiene una ruta absoluta."
        )

    allowed = (
        name == "manifest.json"
        or name == "database/library.db"
        or name.startswith("covers/manga/")
        or name.startswith("covers/volumes/")
    )

    if not allowed:
        raise ValueError(
            f"Archivo no reconocido en el respaldo: {name}"
        )

    return PurePosixPath(name)


# ==================================================
# REUBICAR RUTAS DE PORTADAS
# ==================================================

def remap_cover_paths(
    db_path,
    old_data_dir,
    new_data_dir,
    staged_covers_dir
):
    old_directories = cover_directories(old_data_dir)
    new_directories = cover_directories(new_data_dir)
    staged_covers_dir = Path(staged_covers_dir)

    staged_directories = {
        "manga": staged_covers_dir / "manga",
        "volumes": staged_covers_dir / "volumes",
    }

    missing = []

    with closing(sqlite3.connect(str(db_path))) as conn:

        for table, category in (
            ("manga", "manga"),
            ("volumes", "volumes"),
        ):

            old_root = old_directories[category]
            new_root = new_directories[category]
            staged_root = staged_directories[category]

            rows = conn.execute(
                f"""
                SELECT id, cover_path
                FROM {table}
                WHERE cover_path IS NOT NULL
                  AND cover_path != ''
                """
            ).fetchall()

            for item_id, cover_path in rows:

                relative = relative_to(
                    cover_path,
                    old_root
                )

                # Las rutas externas se conservan.
                if relative is None:
                    continue

                staged_path = staged_root / relative
                final_path = new_root / relative

                # Comprobar la portada en la extracción temporal.
                if not staged_path.is_file():
                    missing.append(str(relative))
                    continue

                # Guardar la ruta definitiva en SQLite.
                conn.execute(
                    f"""
                    UPDATE {table}
                    SET cover_path = ?
                    WHERE id = ?
                    """,
                    (str(final_path), item_id)
                )

        if missing:
            raise FileNotFoundError(
                "El respaldo no contiene todas las portadas "
                "referenciadas:\n"
                + "\n".join(missing[:10])
            )

        conn.commit()

# ==================================================
# RESTAURAR COPIA DE SEGURIDAD
# ==================================================

def restore_backup_archive(archive_path, data_dir, db_path):

    archive_path = Path(archive_path)
    data_dir = Path(data_dir).resolve()
    db_path = Path(db_path).resolve()

    if not archive_path.is_file():
        raise FileNotFoundError(
            "No se encontró el archivo de respaldo."
        )

    data_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    db_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    # Evitar reemplazar una base de datos que todavía
    # tenga archivos auxiliares abiertos.
    for suffix in ("-wal", "-shm"):

        sidecar = Path(str(db_path) + suffix)

        if sidecar.exists():
            raise RuntimeError(
                "La base de datos tiene archivos auxiliares activos. "
                "Cierra otras instancias de The Manga Reader "
                "antes de restaurar."
            )

    staging = Path(tempfile.mkdtemp(
        prefix="tmr_restore_",
        dir=str(data_dir)
    ))

    try:
        staged_db = staging / "database" / "library.db"
        staged_covers = staging / "covers"

        # ------------------------------------------
        # LEER Y VALIDAR ZIP
        # ------------------------------------------

        with zipfile.ZipFile(archive_path, "r") as archive:

            members = {}
            names = set()

            for info in archive.infolist():

                path = validate_archive_member(info)
                name = path.as_posix()

                if name in names:
                    raise ValueError(
                        "El respaldo contiene archivos duplicados."
                    )

                names.add(name)
                members[name] = info

            required = {
                "manifest.json",
                "database/library.db",
            }

            if not required.issubset(names):
                raise ValueError(
                    "El archivo no contiene una copia válida "
                    "de The Manga Reader."
                )

            if members["manifest.json"].file_size > 1_000_000:
                raise ValueError(
                    "El manifiesto del respaldo es demasiado grande."
                )

            corrupted = archive.testzip()

            if corrupted:
                raise ValueError(
                    f"El respaldo contiene un archivo dañado: {corrupted}"
                )

            try:
                manifest = json.loads(
                    archive.read("manifest.json").decode("utf-8")
                )
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(
                    "El manifiesto del respaldo no es válido."
                ) from exc

            if (
                manifest.get("format") != BACKUP_FORMAT
                or manifest.get("version") != BACKUP_VERSION
            ):
                raise ValueError(
                    "El formato o la versión del respaldo no son compatibles."
                )

            original_data_dir = Path(
                manifest.get("data_dir", "")
            ).expanduser()

            if not original_data_dir.is_absolute():
                raise ValueError(
                    "El respaldo no contiene una ruta de origen válida."
                )

            # --------------------------------------
            # EXTRAER DE FORMA SEGURA
            # --------------------------------------

            (staging / "database").mkdir(
                parents=True,
                exist_ok=True
            )

            (staged_covers / "manga").mkdir(
                parents=True,
                exist_ok=True
            )

            (staged_covers / "volumes").mkdir(
                parents=True,
                exist_ok=True
            )

            cover_count = 0

            for name, info in members.items():

                if name == "manifest.json":
                    continue

                target = staging.joinpath(*name.split("/"))
                target.parent.mkdir(
                    parents=True,
                    exist_ok=True
                )

                with archive.open(info) as source:
                    with target.open("wb") as destination:
                        shutil.copyfileobj(source, destination)

                if name.startswith("covers/"):
                    cover_count += 1

        # ------------------------------------------
        # VALIDAR BASE DE DATOS EXTRAÍDA
        # ------------------------------------------

        validate_database(staged_db)

        # Actualizar rutas antiguas de portadas a
        # las carpetas actuales de esta instalación.
        remap_cover_paths(
            staged_db,
            original_data_dir,
            data_dir,
            staged_covers
        )

        stats = validate_database(staged_db)

        # ------------------------------------------
        # PREPARAR REEMPLAZO
        # ------------------------------------------

        current_covers = cover_directories(data_dir)
        staged_covers_paths = {
            "manga": staged_covers / "manga",
            "volumes": staged_covers / "volumes",
        }

        for directory in current_covers.values():
            directory.mkdir(
                parents=True,
                exist_ok=True
            )

        swaps = [
            (
                staged_covers_paths["manga"],
                current_covers["manga"],
                staging / "previous_manga",
            ),
            (
                staged_covers_paths["volumes"],
                current_covers["volumes"],
                staging / "previous_volumes",
            ),
            (
                staged_db,
                db_path,
                staging / "previous_library.db",
            ),
        ]

        moved = []
        installed = []

        # ------------------------------------------
        # REEMPLAZO CON POSIBILIDAD DE REVERSIÓN
        # ------------------------------------------

        try:

            # Apartar los datos actuales.
            for source, target, previous in swaps:

                if target.exists() or target.is_symlink():

                    os.replace(target, previous)
                    moved.append((previous, target))

            # Instalar los datos del respaldo.
            for source, target, previous in swaps:

                target.parent.mkdir(
                    parents=True,
                    exist_ok=True
                )

                os.replace(source, target)
                installed.append(target)

        except Exception as original_error:

            rollback_errors = []

            # Retirar los archivos nuevos.
            for target in reversed(installed):
                try:
                    remove_path(target)
                except OSError as exc:
                    rollback_errors.append(str(exc))

            # Recuperar los archivos anteriores.
            for previous, target in reversed(moved):
                try:
                    if previous.exists() or previous.is_symlink():
                        os.replace(previous, target)
                except OSError as exc:
                    rollback_errors.append(str(exc))

            if rollback_errors:
                raise RuntimeError(
                    "Falló la restauración y también hubo problemas "
                    "al recuperar los datos anteriores:\n"
                    + "\n".join(rollback_errors)
                ) from original_error

            raise

        return {
            **stats,
            "cover_count": cover_count,
        }

    finally:
        shutil.rmtree(
            staging,
            ignore_errors=True
        )
