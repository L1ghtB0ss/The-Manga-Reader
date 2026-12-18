
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QLineEdit,
    QTextEdit, QComboBox, QPushButton, QFileDialog,
    QHBoxLayout, QLabel, QCheckBox
)


class AddMangaDialog(QDialog):
    def __init__(self, parent=None, manga=None):
        super().__init__(parent)

        self.manga = manga

        self.original_cover_path = (
            manga.get("cover_path", "") or ""
            if manga else ""
        )

        self.cover_path = self.original_cover_path
        self.cover_selected = False
        self.remove_cover_requested = False

        self.setWindowTitle(
            "Editar manga" if manga else "Añadir manga"
        )
        self.setMinimumWidth(500)

        root = QVBoxLayout(self)
        form = QFormLayout()

        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Nombre del manga")

        self.original_input = QLineEdit()
        self.original_input.setPlaceholderText("Opcional")

        self.author_input = QLineEdit()
        self.artist_input = QLineEdit()
        self.publisher_input = QLineEdit()

        self.description_input = QTextEdit()
        self.description_input.setMaximumHeight(100)
        self.description_input.setPlaceholderText(
            "Descripción opcional..."
        )

        self.auto_status_checkbox = QCheckBox(
            "Automatizar el estado del manga"
        )
        self.auto_status_checkbox.setObjectName("AutoMangaStatusCheckBox")
        self.auto_status_checkbox.setToolTip(
            "Sin tomos: En pausa. Al agregar tomos: Pendiente. "
            "Al abrir un tomo para leer: Leyendo."
        )
        self.auto_status_checkbox.setChecked(
            bool(manga.get("auto_status", 1)) if manga else True
        )

        self.status_input = QComboBox()
        self.status_input.addItem("Pendiente", "planned")
        self.status_input.addItem("Leyendo", "reading")
        self.status_input.addItem("Completado", "completed")
        self.status_input.addItem("En pausa", "paused")
        self.status_label = QLabel("Estado manual")

        self.auto_status_hint = QLabel(
            "Sin tomos: En pausa · Al agregar tomos: Pendiente · "
            "Al comenzar a leer: Leyendo."
        )
        self.auto_status_hint.setObjectName("Muted")
        self.auto_status_hint.setWordWrap(True)

        form.addRow("Título *", self.title_input)
        form.addRow("Título original", self.original_input)
        form.addRow("Autor", self.author_input)
        form.addRow("Ilustrador", self.artist_input)
        form.addRow("Editorial", self.publisher_input)
        form.addRow("Descripción", self.description_input)
        form.addRow(self.auto_status_checkbox)
        form.addRow(self.auto_status_hint)
        form.addRow(self.status_label, self.status_input)

        self.auto_status_checkbox.toggled.connect(
            self.update_status_controls_visibility
        )
        self.update_status_controls_visibility(
            self.auto_status_checkbox.isChecked()
        )

        root.addLayout(form)

        # Gestión de portada
        cover_title = QLabel("PORTADA DEL MANGA")
        cover_title.setObjectName("CoverSectionTitle")
        root.addWidget(cover_title)

        self.cover_label = QLabel(
            "Sin portada seleccionada"
        )
        self.cover_label.setObjectName("CoverFileLabel")

        if self.cover_path:
            self.cover_label.setText(
                f"✓ {Path(self.cover_path).name}"
            )

        root.addWidget(self.cover_label)

        cover_row = QHBoxLayout()
        cover_row.setSpacing(10)

        self.cover_button = QPushButton(
            "🖼️  Elegir portada"
        )
        self.cover_button.setObjectName("CoverChooseButton")
        self.cover_button.setMinimumHeight(42)
        self.cover_button.setCursor(
            __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.PointingHandCursor
        )
        self.cover_button.setToolTip(
            "Seleccionar una imagen de tu computadora"
        )
        self.cover_button.clicked.connect(self.choose_cover)

        self.remove_cover_button = QPushButton(
            "🗑️  Quitar portada"
        )
        self.remove_cover_button.setObjectName("CoverRemoveButton")
        self.remove_cover_button.setMinimumHeight(42)
        self.remove_cover_button.setCursor(
            __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.PointingHandCursor
        )
        self.remove_cover_button.setToolTip(
            "Quitar la portada actual al guardar los cambios"
        )
        self.remove_cover_button.clicked.connect(
            self.remove_cover
        )
        self.remove_cover_button.setEnabled(
            bool(self.cover_path)
        )

        cover_row.addWidget(self.cover_button, 1)
        cover_row.addWidget(self.remove_cover_button, 1)

        root.addLayout(cover_row)

        # Botones inferiores
        buttons = QHBoxLayout()
        buttons.addStretch()

        cancel = QPushButton("Cancelar")
        cancel.setObjectName("SecondaryButton")
        cancel.clicked.connect(self.reject)

        save = QPushButton(
            "Guardar cambios" if manga else "Guardar manga"
        )
        save.setObjectName("PrimaryButton")
        save.clicked.connect(self.accept)

        buttons.addWidget(cancel)
        buttons.addWidget(save)

        root.addLayout(buttons)

        if manga:
            self.load_manga_data()

    def update_status_controls_visibility(self, automatic):
        """Oculta el estado manual mientras la automatización está activa."""
        manual_visible = not bool(automatic)
        self.status_label.setVisible(manual_visible)
        self.status_input.setVisible(manual_visible)
        self.auto_status_hint.setVisible(bool(automatic))

    def load_manga_data(self):
        self.title_input.setText(
            self.manga.get("title", "")
        )
        self.original_input.setText(
            self.manga.get("original_title", "")
        )
        self.author_input.setText(
            self.manga.get("author", "")
        )
        self.artist_input.setText(
            self.manga.get("artist", "")
        )
        self.publisher_input.setText(
            self.manga.get("publisher", "")
        )
        self.description_input.setPlainText(
            self.manga.get("description", "")
        )

        self.auto_status_checkbox.setChecked(
            bool(self.manga.get("auto_status", 1))
        )

        status = self.manga.get("status", "planned")
        index = self.status_input.findData(status)

        if index >= 0:
            self.status_input.setCurrentIndex(index)

        if self.cover_path:
            self.cover_label.setText(
                f"✓ {Path(self.cover_path).name}"
            )

    def choose_cover(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar portada",
            "",
            "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp)"
        )

        if filename:
            self.cover_path = filename
            self.cover_selected = True
            self.remove_cover_requested = False

            self.cover_label.setText(
                f"✓ {Path(filename).name}"
            )

            self.remove_cover_button.setEnabled(True)

    def remove_cover(self):
        if not self.cover_path:
            return

        self.cover_path = ""
        self.cover_selected = False

        self.remove_cover_requested = bool(
            self.original_cover_path
        )

        self.cover_label.setText(
            "Sin portada seleccionada"
        )

        self.remove_cover_button.setEnabled(False)

    def values(self):
        return {
            "title": self.title_input.text().strip(),
            "original_title": self.original_input.text().strip(),
            "author": self.author_input.text().strip(),
            "artist": self.artist_input.text().strip(),
            "publisher": self.publisher_input.text().strip(),
            "description": self.description_input.toPlainText().strip(),
            "status": self.status_input.currentData(),
            "auto_status": self.auto_status_checkbox.isChecked(),
            "cover_path": self.cover_path,
            "cover_selected": self.cover_selected,
            "remove_cover": self.remove_cover_requested,
        }

    def accept(self):
        if not self.title_input.text().strip():
            self.title_input.setFocus()
            return

        super().accept()
