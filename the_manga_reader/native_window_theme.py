"""Sincroniza el tema de la barra de título nativa de ventanas en Windows."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QObject, QEvent, QTimer, QSettings, Qt
from PySide6.QtWidgets import QApplication, QWidget


def apply_native_titlebar_theme(window: QWidget, theme: str | None = None) -> None:
    """Aplica el modo claro/oscuro de DWM a una ventana Qt individual."""
    if sys.platform != "win32" or window is None:
        return

    try:
        if theme is None:
            settings = QSettings("TheMangaReader", "TheMangaReader")
            theme = str(settings.value("appearance/theme", "dark"))

        theme = str(theme).strip().lower()
        use_dark_mode = 0 if theme == "light" else 1

        # winId() fuerza la creación del HWND si Qt aún no lo ha solicitado.
        hwnd = int(window.winId())
        value = ctypes.c_int(use_dark_mode)
        dwmapi = ctypes.windll.dwmapi

        # 20 es el identificador actual; 19 cubre versiones anteriores de Windows.
        result = dwmapi.DwmSetWindowAttribute(
            hwnd, 20, ctypes.byref(value), ctypes.sizeof(value)
        )
        if result != 0:
            dwmapi.DwmSetWindowAttribute(
                hwnd, 19, ctypes.byref(value), ctypes.sizeof(value)
            )
    except Exception:
        # El tema Qt sigue funcionando aunque DWM no esté disponible.
        pass


def apply_native_titlebar_theme_to_all(theme: str | None = None) -> None:
    """Actualiza la barra nativa de todas las ventanas superiores existentes."""
    if sys.platform != "win32":
        return

    app = QApplication.instance()
    if app is None:
        return

    for window in app.topLevelWidgets():
        try:
            flags = window.windowFlags()
            if flags & Qt.WindowType.Popup or flags & Qt.WindowType.ToolTip:
                continue
            apply_native_titlebar_theme(window, theme)
        except RuntimeError:
            continue


class NativeWindowThemeFilter(QObject):
    """Detecta ventanas Qt nuevas y sincroniza sus barras de título nativas."""

    def eventFilter(self, watched, event):
        # WinIdChange también puede generarse al llamar winId() desde DWM.
        # Reaccionar a ese evento crea una cadena redundante de eventos; Show
        # basta para aplicar el tema cada vez que aparece una ventana nueva.
        try:
            event_type = event.type()
        except (AttributeError, RuntimeError):
            return False

        if event_type == QEvent.Type.Show:
            try:
                if isinstance(watched, QWidget) and watched.isWindow():
                    flags = watched.windowFlags()
                    if flags & Qt.WindowType.Popup or flags & Qt.WindowType.ToolTip:
                        return False
                    QTimer.singleShot(
                        0,
                        lambda target=watched: self._apply_safely(target)
                    )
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
                apply_native_titlebar_theme(window)
        except RuntimeError:
            # La ventana pudo cerrarse antes de ejecutar el temporizador.
            pass


def install_native_window_theme_filter(app: QApplication) -> NativeWindowThemeFilter:
    """Instala una única vez el filtro global para ventanas y diálogos Qt."""
    existing = getattr(app, "_native_window_theme_filter", None)
    if existing is not None:
        return existing

    event_filter = NativeWindowThemeFilter(app)
    app.installEventFilter(event_filter)
    # Conserva una referencia Python mientras QApplication siga viva.
    app._native_window_theme_filter = event_filter
    return event_filter
