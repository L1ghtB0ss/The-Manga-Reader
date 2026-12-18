
import re
import shutil
import uuid
import zipfile
import rarfile
from . import pdf_backend

from pathlib import Path, PurePosixPath

from .paths import MANGA_COVERS_DIR, VOLUME_COVERS_DIR
from .archive_tools import ensure_rar_support


# --------------------------------------------------
# CONFIGURACIÓN
# --------------------------------------------------

SUPPORTED_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp"
}



# --------------------------------------------------
# ALMACENAMIENTO DE PORTADAS
# --------------------------------------------------

def get_cover_directory(cover_type):
    if cover_type == "manga":
        return MANGA_COVERS_DIR

    if cover_type == "volume":
        return VOLUME_COVERS_DIR

    raise ValueError("Tipo de portada no válido.")


def store_cover(source_path, cover_type="manga"):

    source = Path(source_path)

    if not source.is_file():
        raise FileNotFoundError(
            "No se encontró la imagen de portada seleccionada."
        )

    extension = source.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            "El formato de imagen no está permitido."
        )

    destination_dir = get_cover_directory(cover_type)
    destination_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{cover_type}_{uuid.uuid4().hex}{extension}"
    destination = destination_dir / filename

    shutil.copy2(source, destination)

    return str(destination)


def store_cover_from_bytes(
    image_data,
    extension,
    cover_type="volume"
):
    extension = str(extension).lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            "El formato de imagen extraído no está permitido."
        )

    if not image_data:
        raise ValueError(
            "La imagen extraída está vacía."
        )

    destination_dir = get_cover_directory(cover_type)
    destination_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{cover_type}_{uuid.uuid4().hex}{extension}"
    destination = destination_dir / filename

    try:
        destination.write_bytes(bytes(image_data))

    except Exception:
        if destination.exists():
            destination.unlink()
        raise

    return str(destination)



def store_cover_from_stream(
    image_stream,
    extension,
    cover_type="volume",
    chunk_size=1024 * 1024
):
    """Guarda una imagen desde un flujo sin cargarla completa en RAM."""
    extension = str(extension).lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            "El formato de imagen extraído no está permitido."
        )

    destination_dir = get_cover_directory(cover_type)
    destination_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{cover_type}_{uuid.uuid4().hex}{extension}"
    destination = destination_dir / filename

    try:
        with destination.open("wb") as output:
            while True:
                chunk = image_stream.read(max(64 * 1024, int(chunk_size)))
                if not chunk:
                    break
                output.write(chunk)

        if not destination.is_file() or destination.stat().st_size <= 0:
            raise ValueError("La imagen extraída está vacía.")

        return str(destination)

    except Exception:
        try:
            destination.unlink(missing_ok=True)
        except OSError:
            pass
        raise


# --------------------------------------------------
# ORDEN NATURAL DE PÁGINAS
# --------------------------------------------------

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
# LOCALIZAR IMÁGENES EN ARCHIVOS COMPRIMIDOS
# --------------------------------------------------

def get_first_image_member(archive):
    """Encuentra la primera página por orden natural sin ordenar una lista."""
    first_image = None
    first_key = None

    for member in archive.infolist():
        if member.is_dir():
            continue

        member_path = PurePosixPath(
            member.filename.replace("\\", "/")
        )

        if any(
            part.startswith(".") or part == "__MACOSX"
            for part in member_path.parts
        ):
            continue

        if member_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        candidate_key = natural_sort_key(member_path.as_posix())
        if first_image is None or candidate_key < first_key:
            first_image = member
            first_key = candidate_key

    if first_image is None:
        raise ValueError(
            "El archivo no contiene imágenes compatibles."
        )

    return first_image



# --------------------------------------------------
# EXTRAER PORTADA CBZ
# --------------------------------------------------

def extract_cbz_cover(cbz_path):
    cbz_path = Path(cbz_path)

    if not cbz_path.is_file():
        raise FileNotFoundError("No se encontró el archivo CBZ.")

    with zipfile.ZipFile(cbz_path, "r") as archive:
        first_image = get_first_image_member(archive)
        extension = PurePosixPath(
            first_image.filename.replace("\\", "/")
        ).suffix.lower()

        # Se copia por bloques desde el ZIP al disco: no se mantiene toda la
        # página descomprimida en memoria al importar tomos grandes.
        with archive.open(first_image, "r") as image_stream:
            return store_cover_from_stream(
                image_stream, extension, "volume"
            )



# --------------------------------------------------
# EXTRAER PORTADA CBR
# --------------------------------------------------

def extract_cbr_cover(cbr_path):
    cbr_path = Path(cbr_path)

    if not cbr_path.is_file():
        raise FileNotFoundError("No se encontró el archivo CBR.")

    ensure_rar_support()

    with rarfile.RarFile(cbr_path, "r") as archive:
        first_image = get_first_image_member(archive)
        extension = PurePosixPath(
            first_image.filename.replace("\\", "/")
        ).suffix.lower()

        # RarFile.open permite leer el miembro progresivamente.
        with archive.open(first_image) as image_stream:
            return store_cover_from_stream(
                image_stream, extension, "volume"
            )



# --------------------------------------------------
# EXTRAER PORTADA PDF
# --------------------------------------------------

def extract_pdf_cover(pdf_path):

    pdf_path = Path(pdf_path)

    if not pdf_path.is_file():
        raise FileNotFoundError(
            "No se encontró el archivo PDF."
        )

    document = None

    try:
        document = pdf_backend.open(str(pdf_path))

        if document.needs_pass:
            raise ValueError(
                "El PDF está protegido con contraseña."
            )

        if document.page_count == 0:
            raise ValueError(
                "El PDF no contiene páginas."
            )

        first_page = document.load_page(0)

        # Renderizar la primera página como imagen PNG.
        pixmap = first_page.get_pixmap(
            dpi=120,
            alpha=False
        )

        image_data = pixmap.tobytes("png")

    finally:
        if document is not None:
            document.close()

    return store_cover_from_bytes(
        image_data,
        ".png",
        "volume"
    )


# --------------------------------------------------
# EXTRACCIÓN MULTIFORMATO
# --------------------------------------------------

def extract_archive_cover(file_path):

    file_path = Path(file_path)

    extension = file_path.suffix.lower()

    if extension == ".cbz":
        return extract_cbz_cover(file_path)

    elif extension == ".cbr":
        return extract_cbr_cover(file_path)

    elif extension == ".pdf":
        return extract_pdf_cover(file_path)

    raise ValueError(
        f"Formato no compatible: {extension}"
    )


# --------------------------------------------------
# COMPROBAR PORTADAS ADMINISTRADAS
# --------------------------------------------------

def is_managed_cover(cover_path):

    if not cover_path:
        return False

    path = Path(cover_path).resolve()

    managed_directories = [
        MANGA_COVERS_DIR.resolve(),
        VOLUME_COVERS_DIR.resolve()
    ]

    for directory in managed_directories:
        try:
            path.relative_to(directory)

            return path.is_file()

        except ValueError:
            continue

    return False


# --------------------------------------------------
# ELIMINAR PORTADAS ADMINISTRADAS
# --------------------------------------------------

def delete_managed_cover(cover_path):

    if not is_managed_cover(cover_path):
        return False

    path = Path(cover_path).resolve()
    path.unlink()

    return True


# --------------------------------------------------
# LIMPIEZA AUTOMÁTICA DE PORTADAS HUÉRFANAS
# --------------------------------------------------

def _normalized_cover_path(value):
    """Normaliza rutas para comparar correctamente también en Windows."""
    import os

    try:
        return os.path.normcase(
            os.path.normpath(str(Path(value).expanduser().resolve(strict=False)))
        )
    except (OSError, RuntimeError, TypeError, ValueError):
        return ""


def cleanup_orphaned_managed_covers(db, protected_paths=None):
    """
    Elimina copias de portadas administradas que ya no están asignadas.

    Solo considera archivos directos de MANGA_COVERS_DIR y
    VOLUME_COVERS_DIR con el patrón exacto que genera store_cover:
    manga_<uuid32>.<ext> o volume_<uuid32>.<ext>.

    Nunca elimina imágenes originales, archivos fuera de esas carpetas,
    archivos con nombres ajenos al patrón ni portadas referenciadas por
    manga/volumes. Si no se puede consultar la base de datos, no borra nada.

    protected_paths permite proteger temporalmente archivos usados por un
    lector todavía abierto, aunque su registro haya sido eliminado externamente.

    Devuelve un resumen: deleted, bytes_freed, skipped, errors.
    """
    import re

    result = {
        "deleted": 0,
        "bytes_freed": 0,
        "skipped": False,
        "errors": [],
    }

    # Primero obtenemos todas las referencias en una única consulta.
    # Si falla la conexión o el esquema no es el esperado, se aborta de forma
    # segura y no se elimina ningún archivo.
    try:
        with db.connect() as conn:
            rows = conn.execute(
                """
                SELECT cover_path FROM manga
                WHERE COALESCE(cover_path, '') != ''
                UNION
                SELECT cover_path FROM volumes
                WHERE COALESCE(cover_path, '') != ''
                """
            ).fetchall()
    except Exception as exc:
        result["skipped"] = True
        result["errors"].append(f"No se pudo consultar la base de datos: {exc}")
        return result

    referenced = set()
    for row in rows:
        try:
            value = row[0]
        except (TypeError, IndexError, KeyError):
            value = None
        if value:
            normalized = _normalized_cover_path(value)
            if normalized:
                referenced.add(normalized)

    protected = set()
    for value in protected_paths or ():
        if value:
            normalized = _normalized_cover_path(value)
            if normalized:
                protected.add(normalized)

    managed_specs = (
        (MANGA_COVERS_DIR, "manga"),
        (VOLUME_COVERS_DIR, "volume"),
    )
    filename_patterns = {
        "manga": re.compile(r"^manga_[0-9a-f]{32}\.(png|jpe?g|webp|bmp)$", re.IGNORECASE),
        "volume": re.compile(r"^volume_[0-9a-f]{32}\.(png|jpe?g|webp|bmp)$", re.IGNORECASE),
    }

    for directory, cover_type in managed_specs:
        try:
            root = Path(directory)
            if not root.exists() or not root.is_dir():
                continue
            root_resolved = root.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            result["errors"].append(f"No se pudo revisar {directory}: {exc}")
            continue

        pattern = filename_patterns[cover_type]
        try:
            candidates = tuple(root.iterdir())
        except OSError as exc:
            result["errors"].append(f"No se pudo listar {root}: {exc}")
            continue

        for candidate in candidates:
            # Solo archivos con el esquema UUID exacto creado por la app.
            if not pattern.fullmatch(candidate.name):
                continue

            try:
                if candidate.is_symlink():
                    resolved = candidate.resolve(strict=True)
                    # No se siguen enlaces simbólicos a otras ubicaciones.
                    if resolved.parent != root_resolved:
                        continue
                else:
                    resolved = candidate.resolve(strict=True)
                    if resolved.parent != root_resolved:
                        continue

                if not resolved.is_file():
                    continue

                normalized = _normalized_cover_path(resolved)
                if not normalized or normalized in referenced or normalized in protected:
                    continue

                try:
                    file_size = resolved.stat().st_size
                except OSError:
                    file_size = 0

                # Desvincular mediante la entrada que está dentro del
                # directorio administrado; no se borra ningún destino externo.
                candidate.unlink()
                result["deleted"] += 1
                result["bytes_freed"] += max(0, int(file_size))

            except FileNotFoundError:
                continue
            except OSError as exc:
                result["errors"].append(f"No se pudo eliminar {candidate.name}: {exc}")

    return result
