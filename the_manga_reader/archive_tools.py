"""Detección del motor externo necesario para leer archivos CBR.

`rarfile` analiza la estructura RAR en Python, pero necesita un extractor
externo para descomprimir la mayoría de los archivos. Este módulo localiza
UnRAR, 7-Zip, unar o bsdtar tanto en instalaciones normales como en la
carpeta de una distribución creada con PyInstaller.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Optional

import rarfile


class RarSupportUnavailableError(RuntimeError):
    """Se lanza cuando no existe un extractor compatible para archivos CBR."""


# Rutas que pueden contener ejecutables incluidos con la aplicación.
def _resource_directories() -> list[Path]:
    directories: list[Path] = []

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        root = Path(meipass)
        directories.extend((root, root / "tools"))

    if getattr(sys, "frozen", False):
        executable_dir = Path(sys.executable).resolve().parent
        directories.extend((executable_dir, executable_dir / "tools"))

    # En modo fuente: raíz del proyecto y su carpeta tools/.
    project_root = Path(__file__).resolve().parent.parent
    directories.extend((project_root, project_root / "tools"))

    # Elimina duplicados preservando el orden.
    unique: list[Path] = []
    seen: set[str] = set()
    for directory in directories:
        key = os.path.normcase(str(directory))
        if key not in seen:
            seen.add(key)
            unique.append(directory)
    return unique


def _installation_directories() -> list[Path]:
    directories: list[Path] = []

    program_files = os.environ.get("ProgramFiles")
    program_files_x86 = os.environ.get("ProgramFiles(x86)")
    local_app_data = os.environ.get("LOCALAPPDATA")

    for base in (program_files, program_files_x86):
        if base:
            root = Path(base)
            directories.extend((root / "WinRAR", root / "7-Zip"))

    if local_app_data:
        local = Path(local_app_data)
        directories.extend((
            local / "Programs" / "WinRAR",
            local / "Programs" / "7-Zip",
        ))

    return directories


_TOOL_SPECS = (
    ("UNRAR_TOOL", ("UnRAR.exe", "unrar.exe", "unrar")),
    ("UNAR_TOOL", ("unar.exe", "unar")),
    ("SEVENZIP_TOOL", ("7z.exe", "7z")),
    ("SEVENZIP2_TOOL", ("7zz.exe", "7zz")),
    ("BSDTAR_TOOL", ("bsdtar.exe", "bsdtar")),
)


def _find_tool(attribute: str, names: tuple[str, ...]) -> Optional[str]:
    # Permite indicar explícitamente UnRAR sin editar el código fuente.
    if attribute == "UNRAR_TOOL":
        explicit = os.environ.get("TMR_UNRAR_PATH", "").strip().strip('"')
        if explicit:
            explicit_path = Path(os.path.expandvars(explicit)).expanduser()
            if explicit_path.is_file():
                return str(explicit_path.resolve())

    # Primero busca junto a la aplicación (incluye PyInstaller).
    directories = _resource_directories()

    extra_dir = os.environ.get("TMR_RAR_TOOL_DIR", "").strip().strip('"')
    if extra_dir:
        directories.insert(0, Path(os.path.expandvars(extra_dir)).expanduser())

    # Después busca en ubicaciones habituales de WinRAR y 7-Zip.
    directories.extend(_installation_directories())

    for directory in directories:
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return str(candidate.resolve())

    # Finalmente consulta PATH de Windows (o del sistema anfitrión).
    for name in names:
        found = shutil.which(name)
        if found:
            return str(Path(found).resolve())

    return None


_RAR_SETUP_CHECKED = False
_RAR_SETUP = None


def configure_rar_support(force: bool = False):
    """Detecta y configura el mejor extractor RAR disponible.

    `rarfile` prioriza UnRAR y después prueba unar, 7-Zip y bsdtar. La
    configuración explícita de sus rutas permite encontrar instalaciones
    fuera de PATH y ejecutables incluidos en la distribución.

    Devuelve el objeto ToolSetup de rarfile o None si no hay extractor.
    """
    global _RAR_SETUP_CHECKED, _RAR_SETUP

    # Si no se encontró backend, vuelve a buscar en el siguiente intento.
    # Esto permite que el usuario instale UnRAR/7-Zip sin reiniciar la app.
    if _RAR_SETUP_CHECKED and _RAR_SETUP is not None and not force:
        return _RAR_SETUP

    for attribute, names in _TOOL_SPECS:
        found = _find_tool(attribute, names)
        if found:
            setattr(rarfile, attribute, found)

    try:
        _RAR_SETUP = rarfile.tool_setup(force=True)
    except rarfile.RarCannotExec:
        _RAR_SETUP = None

    _RAR_SETUP_CHECKED = True
    return _RAR_SETUP


def ensure_rar_support():
    """Asegura que exista un extractor; muestra un error accionable si falta."""
    setup = configure_rar_support()
    if setup is None:
        raise RarSupportUnavailableError(
            "No se encontró un extractor compatible para abrir archivos CBR.\n\n"
            "Instala WinRAR (UnRAR) o 7-Zip, o coloca UnRAR.exe en la carpeta "
            "tools junto a la aplicación. También puedes indicar su ruta mediante "
            "la variable de entorno TMR_UNRAR_PATH.\n\n"
            "Los archivos CBZ y PDF no necesitan este componente externo."
        )
    return setup


def rar_backend_description() -> str:
    """Devuelve una descripción breve del backend detectado, si existe."""
    setup = configure_rar_support()
    if setup is None:
        return "No se encontró un extractor RAR compatible."

    command_token = setup.setup.get("open_cmd", (None,))[0]
    command = getattr(rarfile, command_token, None) if command_token else None
    if command:
        return f"Extractor RAR detectado: {command}"

    return "Extractor RAR compatible detectado."
