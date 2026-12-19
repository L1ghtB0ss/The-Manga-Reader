"""Tema de la barra nativa de Windows mediante DWM.

Los HRESULT de DwmSetWindowAttribute se conservan para que los fallos no queden
silenciados. En Windows 11 (build 22000+) se pueden personalizar caption, texto y
borde; la animación se realiza desde Qt sin bloquear el hilo de interfaz.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QObject, QEvent, QTimer, QSettings, Qt, QVariantAnimation, QEasingCurve
from PySide6.QtWidgets import QApplication, QWidget

_DWMWA_USE_IMMERSIVE_DARK_MODE = 20
_DWMWA_USE_IMMERSIVE_DARK_MODE_FALLBACK = 19
_DWMWA_BORDER_COLOR = 34
_DWMWA_CAPTION_COLOR = 35
_DWMWA_TEXT_COLOR = 36

_TITLEBAR_PALETTES = {
    "light": {
        "caption": (237, 240, 245),
        "text": (32, 39, 53),
        "border": (211, 217, 226),
    },
    "dark": {
        "caption": (23, 26, 33),
        "text": (245, 247, 250),
        "border": (48, 55, 68),
    },
    "oled": {
        "caption": (0, 0, 0),
        "text": (255, 255, 255),
        "border": (30, 30, 30),
    },
}

_dwm_library = None
_dwm_function = None
_dwm_load_error = None


def get_titlebar_palette(theme: str | None = None) -> dict[str, tuple[int, int, int]]:
    normalized = str(theme or "dark").strip().lower()
    if normalized not in _TITLEBAR_PALETTES:
        normalized = "dark"
    return {key: tuple(value) for key, value in _TITLEBAR_PALETTES[normalized].items()}


def _colorref(rgb: tuple[int, int, int]) -> int:
    """COLORREF es 0x00BBGGRR, aunque la entrada pública sea RGB."""
    red, green, blue = rgb
    return (int(red) & 0xFF) | ((int(green) & 0xFF) << 8) | ((int(blue) & 0xFF) << 16)


def _interpolate_palette(start, end, progress):
    amount = max(0.0, min(1.0, float(progress)))
    return {
        key: tuple(round(a + (b - a) * amount) for a, b in zip(start[key], end[key]))
        for key in ("caption", "text", "border")
    }


def _get_dwm_function():
    global _dwm_library, _dwm_function, _dwm_load_error
    if _dwm_function is not None:
        return _dwm_function
    if _dwm_load_error is not None:
        return None
    try:
        if sys.platform != "win32":
            _dwm_load_error = "DWM solo está disponible en Windows."
            return None
        _dwm_library = ctypes.WinDLL("dwmapi", use_last_error=True)
        function = _dwm_library.DwmSetWindowAttribute
        function.argtypes = (
            wintypes.HWND,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
        )
        function.restype = ctypes.c_long  # HRESULT, 32 bits en Windows x64.
        _dwm_function = function
        return function
    except Exception as exc:
        _dwm_load_error = f"No se pudo cargar dwmapi: {exc}"
        return None


def _dwm_set_attribute(hwnd: int, attribute: int, value: int) -> int | None:
    """Devuelve el HRESULT real; 0 significa S_OK."""
    function = _get_dwm_function()
    if function is None:
        return None
    value_buffer = ctypes.c_uint32(int(value) & 0xFFFFFFFF)
    value_pointer = ctypes.cast(ctypes.byref(value_buffer), ctypes.c_void_p)
    try:
        result = function(
            wintypes.HWND(int(hwnd)),
            wintypes.DWORD(int(attribute)),
            value_pointer,
            wintypes.DWORD(ctypes.sizeof(value_buffer)),
        )
        return int(result)
    except Exception:
        return None


def _apply_palette(hwnd, palette):
    results = {}
    for attribute, key in (
        (_DWMWA_CAPTION_COLOR, "caption"),
        (_DWMWA_TEXT_COLOR, "text"),
        (_DWMWA_BORDER_COLOR, "border"),
    ):
        results[key] = _dwm_set_attribute(hwnd, attribute, _colorref(palette[key]))
    return results


def _apply_dark_mode_flag(hwnd, dark):
    value = 1 if dark else 0
    result = _dwm_set_attribute(hwnd, _DWMWA_USE_IMMERSIVE_DARK_MODE, value)
    if result not in (0,):
        fallback = _dwm_set_attribute(hwnd, _DWMWA_USE_IMMERSIVE_DARK_MODE_FALLBACK, value)
        return {"immersive_dark_mode": result, "immersive_dark_mode_fallback": fallback}
    return {"immersive_dark_mode": result, "immersive_dark_mode_fallback": None}


def _redraw_nonclient_area(hwnd):
    """Fuerza a Windows a repintar el marco sin mover ni redimensionar la ventana."""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        redraw = user32.RedrawWindow
        redraw.argtypes = (wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT)
        redraw.restype = wintypes.BOOL
        flags = 0x0001 | 0x0100 | 0x0400  # INVALIDATE | UPDATENOW | FRAME
        return bool(redraw(wintypes.HWND(int(hwnd)), None, None, flags))
    except Exception:
        return False


def get_last_titlebar_diagnostics(window: QWidget) -> dict:
    """Devuelve los HRESULT del último intento para diagnosticar DWM."""
    try:
        return dict(getattr(window, "_tmr_titlebar_diagnostics", {}) or {})
    except RuntimeError:
        return {}


def apply_native_titlebar_theme(
    window: QWidget,
    theme: str | None = None,
    *,
    animate: bool = False,
    duration_ms: int = 420,
) -> dict:
    """Aplica o anima los colores nativos; retorna diagnósticos DWM."""
    if sys.platform != "win32" or window is None:
        return {"supported": False, "reason": "not_windows"}

    try:
        if theme is None:
            settings = QSettings("TheMangaReader", "TheMangaReader")
            theme = str(settings.value("appearance/theme", "dark") or "dark")
        normalized = str(theme).strip().lower()
        if normalized not in _TITLEBAR_PALETTES:
            normalized = "dark"
        target = get_titlebar_palette(normalized)
        dark_mode = normalized in ("dark", "oled")
        hwnd = int(window.winId())
        dark_results = _apply_dark_mode_flag(hwnd, dark_mode)

        previous_animation = getattr(window, "_tmr_titlebar_animation", None)
        if previous_animation is not None:
            try:
                previous_animation.stop()
                previous_animation.deleteLater()
            except RuntimeError:
                pass
            window._tmr_titlebar_animation = None

        previous = getattr(window, "_tmr_titlebar_palette", None)
        if animate and previous and previous != target:
            animation = QVariantAnimation(window)
            animation.setDuration(max(180, min(int(duration_ms), 900)))
            animation.setStartValue(0.0)
            animation.setEndValue(1.0)
            animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
            last_results = {}

            def update_progress(value, handle=hwnd, start=previous, end=target, target_window=window):
                current_palette = _interpolate_palette(start, end, float(value))
                results = _apply_palette(handle, current_palette)
                last_results.update(results)
                try:
                    target_window._tmr_titlebar_diagnostics = {
                        "supported": results.get("caption") == 0,
                        "hwnd": handle,
                        "theme": normalized,
                        "dark_mode": dark_results,
                        "colors": results,
                        "caption_rgb": current_palette["caption"],
                    }
                    if results.get("caption") == 0:
                        target_window._tmr_titlebar_palette = current_palette
                except RuntimeError:
                    pass

            animation.valueChanged.connect(update_progress)

            def finish(target_palette=target, target_window=window, current=animation):
                results = _apply_palette(hwnd, target_palette)
                _redraw_nonclient_area(hwnd)
                try:
                    target_window._tmr_titlebar_diagnostics = {
                        "supported": results.get("caption") == 0,
                        "hwnd": hwnd,
                        "theme": normalized,
                        "dark_mode": dark_results,
                        "colors": results,
                        "caption_rgb": target_palette["caption"],
                        "frame_redrawn": True,
                    }
                    if results.get("caption") == 0:
                        target_window._tmr_titlebar_palette = target_palette
                    if getattr(target_window, "_tmr_titlebar_animation", None) is current:
                        target_window._tmr_titlebar_animation = None
                    current.deleteLater()
                except RuntimeError:
                    pass

            animation.finished.connect(finish)
            window._tmr_titlebar_animation = animation
            animation.start()
            return {
                "supported": True,
                "animated": True,
                "hwnd": hwnd,
                "dark_mode": dark_results,
                "previous_palette": previous,
                "target_palette": target,
            }

        results = _apply_palette(hwnd, target)
        redrawn = _redraw_nonclient_area(hwnd)
        diagnostics = {
            "supported": results.get("caption") == 0,
            "animated": False,
            "hwnd": hwnd,
            "theme": normalized,
            "dark_mode": dark_results,
            "colors": results,
            "caption_rgb": target["caption"],
            "frame_redrawn": redrawn,
            "dwm_load_error": _dwm_load_error,
        }
        window._tmr_titlebar_diagnostics = diagnostics
        if results.get("caption") == 0:
            window._tmr_titlebar_palette = target
        return diagnostics
    except Exception as exc:
        diagnostics = {"supported": False, "error": repr(exc)}
        try:
            window._tmr_titlebar_diagnostics = diagnostics
        except Exception:
            pass
        return diagnostics


def apply_native_titlebar_theme_to_all(
    theme: str | None = None,
    *,
    animate: bool = False,
    duration_ms: int = 420,
) -> list[dict]:
    if sys.platform != "win32":
        return []
    app = QApplication.instance()
    if app is None:
        return []
    results = []
    for window in app.topLevelWidgets():
        try:
            flags = window.windowFlags()
            if flags & Qt.WindowType.Popup or flags & Qt.WindowType.ToolTip:
                continue
            results.append(apply_native_titlebar_theme(
                window, theme, animate=animate, duration_ms=duration_ms
            ))
        except RuntimeError:
            continue
    return results


class NativeWindowThemeFilter(QObject):
    """Reaplica el tema nativo cuando Windows/Qt crea o activa una ventana."""

    _REAPPLY_EVENTS = {
        QEvent.Type.Show,
        QEvent.Type.WinIdChange,
        QEvent.Type.WindowActivate,
    }

    def eventFilter(self, watched, event):
        try:
            event_type = event.type()
        except (AttributeError, RuntimeError):
            return False
        if event_type in self._REAPPLY_EVENTS:
            try:
                if isinstance(watched, QWidget) and watched.isWindow():
                    flags = watched.windowFlags()
                    if flags & Qt.WindowType.Popup or flags & Qt.WindowType.ToolTip:
                        return False
                    # El HWND puede cambiar al mostrarse o al cambiar flags.
                    # El pequeño retraso evita aplicar DWM antes de que Qt termine
                    # de materializar el marco nativo.
                    QTimer.singleShot(80, lambda target=watched: self._apply_safely(target))
            except RuntimeError:
                pass
        return False

    @staticmethod
    def _apply_safely(window):
        try:
            if window is not None and window.isVisible() and window.isWindow():
                flags = window.windowFlags()
                if flags & Qt.WindowType.Popup or flags & Qt.WindowType.ToolTip:
                    return
                active_animation = getattr(window, "_tmr_titlebar_animation", None)
                if active_animation is not None and active_animation.state() == QVariantAnimation.State.Running:
                    return
                apply_native_titlebar_theme(window)
        except (RuntimeError, AttributeError):
            pass


def install_native_window_theme_filter(app: QApplication) -> NativeWindowThemeFilter:
    existing = getattr(app, "_native_window_theme_filter", None)
    if existing is not None:
        return existing
    event_filter = NativeWindowThemeFilter(app)
    app.installEventFilter(event_filter)
    app._native_window_theme_filter = event_filter
    return event_filter
