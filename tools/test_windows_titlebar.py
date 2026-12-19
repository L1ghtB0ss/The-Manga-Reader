r"""Ventana de diagnóstico para comprobar los colores nativos de DWM en Windows.

Ejecutar desde la raíz del proyecto:
    .\.venv\Scripts\python.exe .\tools\test_windows_titlebar.py
"""
import json
import sys
from pathlib import Path

# Al ejecutar este archivo directamente, Python coloca ``tools/`` en
# sys.path[0], no la raíz del repositorio. Añadimos la raíz para que la
# importación de ``the_manga_reader`` funcione sin configurar PYTHONPATH.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QLabel, QPushButton

from the_manga_reader.native_window_theme import apply_native_titlebar_theme


class TitlebarProbe(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("The Manga Reader — DWM title bar test")
        self.resize(560, 250)
        root = QWidget(self)
        layout = QVBoxLayout(root)
        layout.addWidget(QLabel("Pulsa cada tema y observa la barra nativa de Windows."))
        for theme, label in (("light", "Tema claro"), ("dark", "Tema oscuro"), ("oled", "Tema OLED")):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, value=theme: self.apply_theme(value))
            layout.addWidget(button)
        self.status = QLabel("Esperando prueba...")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.setCentralWidget(root)

    def apply_theme(self, theme):
        result = apply_native_titlebar_theme(self, theme, animate=False)
        self.status.setText(json.dumps(result, ensure_ascii=False, indent=2))
        print(f"\nDWM {theme.upper()}:\n{json.dumps(result, ensure_ascii=False, indent=2)}", flush=True)


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("Esta prueba requiere Windows 11.")
    app = QApplication(sys.argv)
    window = TitlebarProbe()
    window.show()
    sys.exit(app.exec())
