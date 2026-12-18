"""Adaptador PDFium para la superficie de PDF usada por The Manga Reader.

Reemplaza PyMuPDF por pypdfium2 + PDFium. Todas las llamadas a PDFium se
serializan con un RLock porque la API nativa no es thread-safe entre hilos.
Los datos de imagen se copian a memoria Python antes de cerrar los bitmaps.
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from threading import RLock
from types import SimpleNamespace

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw


_PDFIUM_LOCK = RLock()
csRGB = "RGB"  # Compatibilidad con la interfaz usada anteriormente.


class Matrix:
    """Matriz mínima para la escala uniforme utilizada por el lector."""

    def __init__(self, sx: float, sy: float | None = None):
        self.a = float(sx)
        self.d = float(sx if sy is None else sy)


class PdfPixmap:
    """Pixmap RGB independiente del buffer nativo de PDFium."""

    def __init__(self, pil_image):
        self._image = pil_image.convert("RGB")
        self._image.load()
        self.width = int(self._image.width)
        self.height = int(self._image.height)
        self.stride = self.width * 3
        self.samples = self._image.tobytes()

    def tobytes(self, output: str = "png") -> bytes:
        if str(output).lower() != "png":
            raise ValueError("El adaptador PDF solo exporta PNG.")
        stream = BytesIO()
        self._image.save(stream, format="PNG")
        return stream.getvalue()


class PdfPage:
    """Vista de una página que carga y libera el handle en cada operación."""

    def __init__(self, document: "PdfDocument", index: int):
        self._document = document
        self._index = int(index)

    @property
    def rect(self):
        with _PDFIUM_LOCK:
            raw_page = self._document._get_raw_page(self._index)
            try:
                # PDFium devuelve dimensiones teniendo en cuenta la rotación.
                width, height = raw_page.get_size()
                return SimpleNamespace(width=float(width), height=float(height))
            finally:
                raw_page.close()

    def get_pixmap(
        self,
        dpi: float | None = None,
        matrix: Matrix | None = None,
        colorspace=None,
        alpha: bool = False,
    ) -> PdfPixmap:
        if dpi is not None:
            scale = float(dpi) / 72.0
        elif matrix is not None:
            # El lector únicamente solicita matrices de escala uniforme.
            scale = float(matrix.a)
        else:
            scale = 1.0

        scale = max(0.05, min(16.0, scale))

        with _PDFIUM_LOCK:
            raw_page = self._document._get_raw_page(self._index)
            bitmap = None
            try:
                bitmap = raw_page.render(
                    scale=scale,
                    fill_color=(255, 255, 255, 255),
                )
                # to_pil() puede referenciar la memoria del bitmap. convert()
                # fuerza una copia RGB antes de liberar el handle nativo.
                pil_image = bitmap.to_pil().convert("RGB")
                pil_image.load()
                return PdfPixmap(pil_image)
            finally:
                if bitmap is not None:
                    try:
                        bitmap.close()
                    except Exception:
                        pass
                try:
                    raw_page.close()
                except Exception:
                    pass


class PdfDocument:
    """Adaptador con page_count, needs_pass y load_page como en el lector."""

    def __init__(self, path):
        self.path = Path(path)
        if not self.path.is_file():
            raise FileNotFoundError(str(self.path))

        self._document = None
        try:
            with _PDFIUM_LOCK:
                self._document = pdfium.PdfDocument(str(self.path))
                self._page_count = len(self._document)
        except pdfium.PdfiumError as exc:
            if exc.err_code == getattr(pdfium_raw, "FPDF_ERR_PASSWORD", 4):
                raise ValueError("Este PDF está protegido con contraseña.") from exc
            message = str(exc).lower()
            if "password" in message or "encrypted" in message:
                raise ValueError("Este PDF está protegido con contraseña.") from exc
            if self._document is not None:
                try:
                    with _PDFIUM_LOCK:
                        self._document.close()
                except Exception:
                    pass
                self._document = None
            raise

    @property
    def needs_pass(self) -> bool:
        # PDFium rechaza en el constructor los documentos que necesitan clave.
        return False

    @property
    def page_count(self) -> int:
        return self._page_count

    def _get_raw_page(self, index: int):
        if self._document is None:
            raise RuntimeError("El documento PDF ya está cerrado.")
        if index < 0 or index >= self._page_count:
            raise IndexError(f"Página PDF fuera de rango: {index}")
        return self._document[int(index)]

    def load_page(self, index: int) -> PdfPage:
        index = int(index)
        if self._document is None:
            raise RuntimeError("El documento PDF ya está cerrado.")
        if index < 0 or index >= self._page_count:
            raise IndexError(f"Página PDF fuera de rango: {index}")
        return PdfPage(self, index)

    def close(self):
        with _PDFIUM_LOCK:
            if self._document is not None:
                self._document.close()
                self._document = None


def open(path) -> PdfDocument:
    """Abre un PDF usando PDFium y traduce errores de contraseña."""
    return PdfDocument(path)
