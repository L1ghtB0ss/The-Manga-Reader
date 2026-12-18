from __future__ import annotations

import argparse
import importlib.metadata as metadata
import importlib.util
import shutil
import sys
import sysconfig
from pathlib import Path, PurePosixPath


RUNTIME_DISTRIBUTIONS = (
    "PySide6-Essentials",
    "shiboken6",
    "pypdfium2",
    "Pillow",
    "rarfile",
)
BUILD_DISTRIBUTIONS = ("PyInstaller",)
LICENSE_KEYWORDS = (
    "license", "licence", "copying", "copyright", "notice", "patent"
)


def is_license_path(relative: PurePosixPath) -> bool:
    parts = [part.casefold() for part in relative.parts]
    name = relative.name.casefold()
    return (
        any("license" in part or "licence" in part for part in parts)
        or any(key in name for key in LICENSE_KEYWORDS)
    )


def copy_distribution_licenses(name: str, output_root: Path) -> tuple[str | None, int]:
    try:
        dist = metadata.distribution(name)
    except metadata.PackageNotFoundError:
        return None, 0

    version = dist.version
    target_root = output_root / name.replace("/", "_")
    copied = 0

    for item in dist.files or ():
        relative = PurePosixPath(str(item).replace("\\", "/"))
        if not is_license_path(relative):
            continue
        source = Path(dist.locate_file(item))
        if not source.is_file():
            continue

        # Conservar el árbol LICENSES/BUILD_LICENSES del paquete, sin copiar
        # el resto del entorno virtual ni archivos que no sean avisos legales.
        destination = target_root.joinpath(*relative.parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(source, destination)
            copied += 1
        except OSError as exc:
            print(f"[AVISO] No se pudo copiar {source}: {exc}")

    return version, copied


def copy_qt_runtime_licenses(output_root: Path) -> int:
    spec = importlib.util.find_spec("PySide6")
    if spec is None or not spec.submodule_search_locations:
        return 0

    package_root = Path(next(iter(spec.submodule_search_locations)))
    qt_root = package_root / "Qt"
    if not qt_root.exists():
        return 0

    count = 0
    target = output_root / "QtRuntime"
    for candidate in qt_root.rglob("*"):
        if not candidate.is_file():
            continue
        rel = candidate.relative_to(qt_root)
        if not is_license_path(PurePosixPath(rel.as_posix())):
            continue
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(candidate, dest)
            count += 1
        except OSError as exc:
            print(f"[AVISO] No se pudo copiar {candidate}: {exc}")
    return count


def copy_python_license(output_root: Path) -> bool:
    candidates = [
        Path(sys.base_prefix) / "LICENSE.txt",
        Path(sys.base_prefix) / "LICENSE",
        Path(sys.prefix) / "LICENSE.txt",
        Path(sys.prefix) / "LICENSE",
    ]
    for source in candidates:
        if source.is_file():
            target = output_root / "Python" / source.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Recopila los avisos de licencia de las dependencias instaladas."
    )
    parser.add_argument("--output", default="licenses", help="Carpeta raíz de licencias")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent
    output_root = (project_root / args.output).resolve()
    collected_root = output_root / "third_party"

    if collected_root.exists():
        shutil.rmtree(collected_root)
    collected_root.mkdir(parents=True, exist_ok=True)

    versions: dict[str, str] = {}
    counts: dict[str, int] = {}
    missing_runtime = []

    for package in RUNTIME_DISTRIBUTIONS:
        version, count = copy_distribution_licenses(package, collected_root)
        if version is None:
            missing_runtime.append(package)
            print(f"[FALTA] No está instalado: {package}")
        else:
            versions[package] = version
            counts[package] = count
            print(f"[OK] {package} {version}: {count} archivo(s) de licencia")

    for package in BUILD_DISTRIBUTIONS:
        version, count = copy_distribution_licenses(package, collected_root)
        if version is not None:
            versions[package] = version
            counts[package] = count
            print(f"[OK] {package} {version}: {count} archivo(s) de licencia")

    qt_count = copy_qt_runtime_licenses(collected_root)
    python_ok = copy_python_license(collected_root)

    try:
        from PySide6.QtCore import qVersion
        qt_version = qVersion()
    except Exception:
        qt_version = "desconocida"

    pyside_version = versions.get("PySide6-Essentials", "desconocida")
    shiboken_version = versions.get("shiboken6", "desconocida")
    pdfium_version = "desconocida"
    try:
        import pypdfium2
        info = getattr(pypdfium2, "PYPDFIUM_INFO", None)
        pdfium_version = getattr(info, "version", str(info))
    except Exception:
        pass

    notices = [
        "THIRD-PARTY NOTICES — THE MANGA READER",
        "=======================================",
        "",
        "Versiones detectadas en este entorno de compilación:",
    ]
    for package, version in versions.items():
        notices.append(f"- {package}: {version}")
    notices.extend([
        f"- Qt runtime: {qt_version}",
        f"- PDFium: {pdfium_version}",
        "",
        "Se incluyen los avisos encontrados en licenses/third_party.",
        "Conservar los avisos de cada dependencia junto con la aplicación.",
        "Consulte AVISO_LICENCIAS.txt y QT_SOURCE_CODE_INFORMATION.txt.",
        "",
        "La lista exacta de componentes puede variar según las ruedas y",
        "versiones instaladas. Revise los archivos copiados antes de publicar.",
    ])
    (output_root / "THIRD_PARTY_NOTICES.txt").write_text(
        "\n".join(notices) + "\n", encoding="utf-8"
    )

    qt_source = [
        "INFORMACIÓN DE CÓDIGO FUENTE CORRESPONDIENTE — QT / PYSIDE6",
        "============================================================",
        "",
        f"PySide6-Essentials detectado: {pyside_version}",
        f"Shiboken6 detectado: {shiboken_version}",
        f"Qt runtime detectado: {qt_version}",
        "",
        "Qt y Qt for Python se distribuyen bajo condiciones LGPLv3/GPLv3 y",
        "también existe una licencia comercial. Esta distribución pretende",
        "utilizar los componentes aplicables bajo LGPLv3; no se deben incluir",
        "módulos GPL-only sin una revisión de licencia independiente.",
        "",
        "Ubicaciones oficiales para obtener el código fuente correspondiente:",
        "Qt: https://download.qt.io/official_releases/qt/",
        "Qt for Python / PySide6 / Shiboken: https://download.qt.io/official_releases/QtForPython/",
        "Repositorio Qt for Python: https://code.qt.io/cgit/pyside/pyside-setup.git/",
        "",
        "IMPORTANTE:",
        "Este archivo es una guía de localización, no contiene por sí mismo el",
        "código fuente correspondiente. Antes de distribuir el binario, el",
        "responsable debe hacer disponible el código fuente exacto de las",
        "bibliotecas LGPL incluidas (incluyendo cambios aplicados), junto con",
        "las instrucciones y materiales necesarios para volver a enlazarlas,",
        "o cumplir otra opción permitida por LGPLv3. No imponer restricciones",
        "contractuales o técnicas que anulen los derechos LGPL del usuario.",
        "Conservar los archivos de licencia de Qt copiados en third_party/QtRuntime",
        "y revisar los avisos de cada DLL/plugin realmente incluido.",
    ]
    (output_root / "QT_SOURCE_CODE_INFORMATION.txt").write_text(
        "\n".join(qt_source) + "\n", encoding="utf-8"
    )

    print(f"[OK] Licencias Qt en el árbol runtime: {qt_count}")
    print(f"[OK] Licencia de Python copiada: {'sí' if python_ok else 'no localizada'}")

    if missing_runtime:
        print("\nFALTAN DEPENDENCIAS DE EJECUCIÓN. Instálelas desde requirements.txt.")
        return 2

    if counts.get("pypdfium2", 0) == 0:
        print("\n[AVISO CRÍTICO] No se encontraron archivos de licencia de pypdfium2.")
        print("Verifique el contenido de la rueda y los avisos PDFium antes de distribuir.")
        return 3

    if qt_count == 0 and counts.get("PySide6-Essentials", 0) == 0:
        print("\n[AVISO CRÍTICO] No se localizaron avisos de licencia de Qt/PySide6.")
        print("Revise el contenido de las ruedas PySide6-Essentials y shiboken6.")
        return 4

    print("\nRecopilación completada. Revise los avisos antes de la distribución pública.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
