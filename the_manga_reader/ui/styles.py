
def get_app_style(theme="dark", accent="blue"):

    # ==========================================
    # PALETAS DE TEMAS
    # ==========================================

    themes = {
        "dark": {
            "background": "#171a21",
            "surface": "#202630",
            "surface_alt": "#252d37",
            "cover_placeholder": "#2b3542",
            "cover_placeholder_border": "#465365",
            "input": "#101319",
            "border": "#303946",
            "border_soft": "#2a2e37",
            "text": "#dcdedf",
            "text_primary": "#ffffff",
            "text_secondary": "#a3abb5",
            "hover": "#303945",
            "selected": "#3b424d",
            "selected_text": "#ffffff",
            "accent": "#aeb7c3",
            "accent_hover": "#c3cbd4",
            "progress_background": "#303945",
            "progress_chunk": "#929eac",
            "menu": "#202630",
            "menu_selected": "#3b424d",
            "scrollbar": "#3b4653",
            "scrollbar_hover": "#586a7d",
            "info_background": "rgba(8, 12, 20, 205)",
            "info_border": "rgba(255, 255, 255, 25)",
            "disabled": "#69717b",
            "info_hero_start": "#2a3543",
            "info_hero_end": "#202630",
            "info_beta_background": "#321d22",
            "info_beta_border": "#7d3039",
        },

        "oled": {
            "background": "#000000",
            "surface": "#090909",
            "surface_alt": "#111111",
            "cover_placeholder": "#151515",
            "cover_placeholder_border": "#303030",
            "input": "#050505",
            "border": "#242424",
            "border_soft": "#181818",
            "text": "#dddddd",
            "text_primary": "#ffffff",
            "text_secondary": "#999999",
            "hover": "#202020",
            "selected": "#303030",
            "selected_text": "#ffffff",
            "accent": "#b5b5b5",
            "accent_hover": "#d0d0d0",
            "progress_background": "#252525",
            "progress_chunk": "#999999",
            "menu": "#090909",
            "menu_selected": "#303030",
            "scrollbar": "#383838",
            "scrollbar_hover": "#606060",
            "info_background": "rgba(0, 0, 0, 205)",
            "info_border": "rgba(255, 255, 255, 25)",
            "disabled": "#666666",
            "info_hero_start": "#151515",
            "info_hero_end": "#090909",
            "info_beta_background": "#240d10",
            "info_beta_border": "#63252b",
        },

        "light": {
            "background": "#ffffff",
            "surface": "#ffffff",
            "surface_alt": "#ffffff",
            "cover_placeholder": "#eef1f5",
            "cover_placeholder_border": "#cbd2dc",
            "input": "#ffffff",
            "border": "#d9dde3",
            "border_soft": "#e7e9ed",
            "text": "#424954",
            "text_primary": "#252b34",
            "text_secondary": "#737d8a",
            "hover": "#f0f1f4",
            "selected": "#e1e4e9",
            "selected_text": "#303640",
            "accent": "#737d8a",
            "accent_hover": "#515b68",
            "progress_background": "#e2e5e9",
            "progress_chunk": "#929ba8",
            "menu": "#ffffff",
            "menu_selected": "#e1e4e9",
            "scrollbar": "#c8cdd5",
            "scrollbar_hover": "#a3abb6",
            "info_background": "rgba(255, 255, 255, 225)",
            "info_border": "rgba(45, 55, 70, 35)",
            "disabled": "#aeb4bd",
            "info_hero_start": "#f1f5fa",
            "info_hero_end": "#e7edf5",
            "info_beta_background": "#fff0f0",
            "info_beta_border": "#e5aaaa",
        },
    }

    # ==========================================
    # PALETAS DE ACENTO
    # ==========================================

    accent_palettes = {
        "blue": {
            "dark": ("#66c0f4", "#8bd3ff"),
            "oled": ("#66c0f4", "#8bd3ff"),
            "light": ("#247db5", "#195f8a"),
        },

        "green": {
            "dark": ("#65ff9b", "#91ffb6"),
            "oled": ("#65ff9b", "#91ffb6"),
            "light": ("#16834b", "#116b3d"),
        },

        "purple": {
            "dark": ("#b69cff", "#cebdff"),
            "oled": ("#b69cff", "#cebdff"),
            "light": ("#7650c7", "#5d3ba7"),
        },
    }

    # ==========================================
    # NORMALIZAR CONFIGURACIÓN
    # ==========================================

    theme = str(theme).lower().strip()
    accent = str(accent).lower().strip()

    if theme not in themes:
        theme = "dark"

    c = dict(themes[theme])

    # ==========================================
    # APLICAR COLOR DE ACENTO
    # ==========================================

    if accent.startswith("#"):
        selected_accent = accent
        selected_hover = accent

    else:
        selected_palette = accent_palettes.get(
            accent,
            accent_palettes["blue"]
        )

        selected_accent, selected_hover = selected_palette[theme]

    c["accent"] = selected_accent
    c["accent_hover"] = selected_hover
    c["progress_chunk"] = selected_accent
    c["danger"] = {
        "dark": "#ff6b6b",
        "oled": "#ff6262",
        "light": "#c62828",
    }[theme]

    # ==========================================
    # ESTILOS GENERALES
    # ==========================================

    return f"""

    * {{
        font-family: "Segoe UI";
        font-size: 10pt;
    }}

    QWidget {{
        color: {c["text"]};
    }}

    QMainWindow,
    QWidget#CentralWidget {{
        background-color: {c["background"]};
    }}

    QDialog {{
        background-color: {c["background"]};
        color: {c["text"]};
    }}

    /* ==========================================
       SIDEBAR
    ========================================== */

    QFrame#Sidebar {{
        background-color: {c["background"]};
        border-right: 1px solid {c["border_soft"]};
    }}

    QLabel#Brand {{
        color: {c["text_primary"]};
        font-size: 18pt;
        font-weight: 750;
        padding: 10px 4px 22px;
    }}

    QPushButton#NavButton {{
        text-align: left;
        padding: 14px 13px;
        border: none;
        border-radius: 6px;
        color: {c["text_secondary"]};
        background-color: transparent;
        font-size: 10pt;
        font-weight: 600;
    }}

    QPushButton#NavButton:hover {{
        background-color: {c["hover"]};
        color: {c["text_primary"]};
    }}

    QPushButton#NavButton[active="true"] {{
        background-color: {c["selected"]};
        color: {c["selected_text"]};
        font-weight: 700;
        border-left: 3px solid {c["accent"]};
        padding-left: 10px;
    }}

    /* ==========================================
       BARRA SUPERIOR
    ========================================== */

    QFrame#TopBar {{
        background-color: {c["surface"]};
        border-bottom: 1px solid {c["border_soft"]};
    }}

    /* ==========================================
       CAMPOS DE TEXTO
    ========================================== */

    QLineEdit,
    QTextEdit,
    QPlainTextEdit,
    QComboBox,
    QSpinBox,
    QDoubleSpinBox,
    QDateEdit,
    QTimeEdit {{
        background-color: {c["input"]};
        border: 1px solid {c["border"]};
        border-radius: 5px;
        padding: 9px 11px;
        color: {c["text_primary"]};
        selection-background-color: {c["selected"]};
        selection-color: {c["selected_text"]};
    }}

    QLineEdit:focus,
    QTextEdit:focus,
    QPlainTextEdit:focus,
    QComboBox:focus,
    QSpinBox:focus,
    QDoubleSpinBox:focus {{
        border: 1px solid {c["accent"]};
    }}

    QComboBox QAbstractItemView {{
        background-color: {c["surface"]};
        color: {c["text"]};
        selection-background-color: {c["selected"]};
        selection-color: {c["selected_text"]};
        border: 1px solid {c["border"]};
        outline: none;
    }}

    /* Selectores compactos del lector: sin flechas desplegables visibles. */
    QComboBox#ReaderViewButton::drop-down {{
        width: 0px;
        border: none;
    }}

    QComboBox#ReaderViewButton::down-arrow {{
        image: none;
        width: 0px;
        height: 0px;
    }}

    /* ==========================================
       BOTONES GENERALES
    ========================================== */

    QPushButton,
    QToolButton {{
        background-color: {c["surface_alt"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 5px;
        padding: 8px 12px;
    }}

    QPushButton:hover,
    QToolButton:hover {{
        background-color: {c["hover"]};
        color: {c["text_primary"]};
    }}

    QPushButton:pressed,
    QToolButton:pressed {{
        background-color: {c["selected"]};
    }}

    QPushButton:disabled,
    QToolButton:disabled {{
        background-color: {c["surface_alt"]};
        color: {c["disabled"]};
        border-color: {c["border_soft"]};
    }}

    QPushButton#PrimaryButton {{
        background-color: {c["selected"]};
        color: {c["selected_text"]};
        border: 1px solid {c["border"]};
        border-radius: 4px;
        padding: 10px 16px;
        font-weight: 650;
    }}

    QPushButton#PrimaryButton:hover {{
        background-color: {c["hover"]};
    }}

    QPushButton#SecondaryButton {{
        background-color: {c["surface_alt"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 4px;
        padding: 9px 14px;
    }}

    QPushButton#SecondaryButton:hover {{
        background-color: {c["hover"]};
    }}

    /* ==========================================
       TÍTULOS Y TEXTOS
    ========================================== */

    QLabel#PageTitle {{
        font-size: 22pt;
        font-weight: 700;
        color: {c["text_primary"]};
    }}

    QLabel#Muted {{
        color: {c["text_secondary"]};
    }}

    QLabel#BetaNotice {{
        color: {c["danger"]};
        background-color: {c["surface_alt"]};
        border: 1px solid {c["border"]};
        border-left: 4px solid {c["danger"]};
        border-radius: 6px;
        padding: 12px 14px;
        font-weight: 750;
    }}

    /* ==========================================
       PORTADA DESTACADA DE INFORMACIÓN
    ========================================== */

    QFrame#InfoHeroCard {{
        background: qlineargradient(
            x1:0, y1:0, x2:1, y2:1,
            stop:0 {c["info_hero_start"]},
            stop:1 {c["info_hero_end"]}
        );
        border: 1px solid {c["border"]};
        border-left: 4px solid {c["accent"]};
        border-radius: 13px;
    }}

    QLabel#InfoHeroKicker {{
        color: {c["accent"]};
        font-size: 8.5pt;
        font-weight: 800;
        letter-spacing: 1.2px;
        background: transparent;
    }}

    QLabel#InfoHeroTitle {{
        color: {c["text_primary"]};
        font-size: 24pt;
        font-weight: 850;
        background: transparent;
    }}

    QLabel#InfoHeroSubtitle {{
        color: {c["text_secondary"]};
        font-size: 11pt;
        font-weight: 550;
        background: transparent;
    }}

    QLabel#InfoHeroBadge {{
        color: {c["accent"]};
        background-color: {c["selected"]};
        border: 1px solid {c["accent"]};
        border-radius: 10px;
        padding: 8px 14px;
        font-size: 10pt;
        font-weight: 850;
    }}

    QFrame#InfoBetaCard {{
        background-color: {c["info_beta_background"]};
        border: 1px solid {c["info_beta_border"]};
        border-left: 5px solid {c["danger"]};
        border-radius: 11px;
    }}

    QLabel#InfoBetaHeading {{
        color: {c["danger"]};
        font-size: 11pt;
        font-weight: 900;
        letter-spacing: 0.7px;
        background: transparent;
    }}

    QLabel#InfoBetaText {{
        color: {c["danger"]};
        font-size: 10.5pt;
        font-weight: 750;
        background: transparent;
    }}

    QFrame#InfoAboutCard {{
        background-color: {c["surface"]};
        border: 1px solid {c["border"]};
        border-left: 4px solid {c["accent"]};
        border-radius: 11px;
    }}

    QLabel#InfoAboutHeading {{
        color: {c["accent"]};
        font-size: 12pt;
        font-weight: 850;
        background: transparent;
    }}

    QLabel#InfoAboutText {{
        color: {c["text_primary"]};
        font-size: 10.5pt;
        font-weight: 500;
        background: transparent;
    }}

    /* ==========================================
       TARJETAS DE MANGAS
    ========================================== */

    QFrame#MangaCard {{
        background-color: {c["surface"]};
        border: 1px solid {c["border"]};
        border-radius: 7px;
    }}

    QFrame#MangaCard:hover {{
        background-color: {c["hover"]};
        border: 1px solid {c["accent"]};
    }}

    QLabel#CoverPlaceholder {{
        background-color: {c["surface_alt"]};
        color: {c["text_secondary"]};
        border-radius: 4px;
        font-weight: 700;
    }}

    /* Fondo claramente diferenciado para mangas y tomos sin portada.
       Cada tema usa un tono propio para que el espacio no se funda con
       la tarjeta ni con el fondo general de la aplicación. */
    QLabel#CoverPlaceholder[missing="true"] {{
        background-color: {c["cover_placeholder"]};
        color: {c["text_secondary"]};
        border: 1px solid {c["cover_placeholder_border"]};
        border-radius: 5px;
        font-weight: 700;
        padding: 2px;
    }}

    QLabel#CardTitle {{
        color: {c["text_primary"]};
        font-size: 10pt;
        font-weight: 650;
    }}

    QLabel#StatusTag {{
        color: {c["accent"]};
        font-size: 9pt;
    }}

    /* ==========================================
       BARRAS DE PROGRESO
    ========================================== */

    QProgressBar {{
        background-color: {c["progress_background"]};
        color: {c["text_primary"]};
        border: none;
        border-radius: 4px;
        text-align: center;
        min-height: 7px;
        max-height: 7px;
    }}

    QProgressBar::chunk {{
        background-color: {c["progress_chunk"]};
        border-radius: 4px;
    }}

    /* ==========================================
       BARRAS DE DESPLAZAMIENTO
    ========================================== */

    QScrollArea {{
        border: none;
        background-color: transparent;
    }}

    QScrollBar:vertical {{
        background-color: {c["background"]};
        width: 10px;
        margin: 0;
    }}

    QScrollBar::handle:vertical {{
        background-color: {c["scrollbar"]};
        min-height: 25px;
        border-radius: 4px;
    }}

    QScrollBar::handle:vertical:hover {{
        background-color: {c["scrollbar_hover"]};
    }}

    QScrollBar::add-line:vertical,
    QScrollBar::sub-line:vertical {{
        height: 0;
    }}

    QScrollBar:horizontal {{
        background-color: {c["background"]};
        height: 10px;
    }}

    QScrollBar::handle:horizontal {{
        background-color: {c["scrollbar"]};
        min-width: 25px;
        border-radius: 4px;
    }}

    QScrollBar::add-line:horizontal,
    QScrollBar::sub-line:horizontal {{
        width: 0;
    }}

    /* ==========================================
       BOTÓN DE OPCIONES DE TOMOS
    ========================================== */

    QPushButton#VolumeOptionsButton {{
        background-color: {c["surface_alt"]};
        color: {c["text_primary"]};
        border: 1px solid {c["border"]};
        border-radius: 6px;
        font-family: "Segoe UI Symbol";
        font-size: 22pt;
        font-weight: bold;
        padding: 0px;
    }}

    QPushButton#VolumeOptionsButton:hover {{
        background-color: {c["hover"]};
        border: 1px solid {c["accent"]};
    }}

    QPushButton#VolumeOptionsButton:pressed {{
        background-color: {c["selected"]};
    }}

    /* ==========================================
       SECCIÓN DE PORTADAS
    ========================================== */

    QLabel#CoverSectionTitle {{
        color: {c["accent"]};
        font-size: 9pt;
        font-weight: 700;
        padding-top: 8px;
    }}

    QLabel#CoverFileLabel {{
        color: {c["text"]};
        background-color: {c["input"]};
        border: 1px solid {c["border"]};
        border-radius: 5px;
        padding: 9px 12px;
    }}

    QPushButton#CoverChooseButton {{
        background-color: {c["selected"]};
        color: {c["selected_text"]};
        border: 1px solid {c["border"]};
        border-radius: 6px;
        padding: 10px 12px;
        font-weight: 650;
    }}

    QPushButton#CoverChooseButton:hover {{
        background-color: {c["hover"]};
    }}

    QPushButton#CoverRemoveButton {{
        background-color: {c["surface_alt"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 6px;
        padding: 10px 12px;
        font-weight: 650;
    }}

    QPushButton#CoverRemoveButton:hover {{
        background-color: {c["hover"]};
    }}

    QPushButton#CoverRemoveButton:disabled {{
        background-color: {c["surface_alt"]};
        color: {c["disabled"]};
        border: 1px solid {c["border_soft"]};
    }}

    /* ==========================================
       MENÚS CONTEXTUALES
    ========================================== */

    QMenu {{
        background-color: {c["menu"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        padding: 5px;
    }}

    QMenu::item {{
        padding: 9px 24px 9px 12px;
        border-radius: 4px;
    }}

    QMenu::item:selected {{
        background-color: {c["menu_selected"]};
        color: {c["selected_text"]};
    }}

    QMenu::item:disabled {{
        color: {c["disabled"]};
    }}

    /* ==========================================
       CONTADORES DE NAVEGACIÓN
    ========================================== */

    QLabel#NavCount {{
        background-color: {c["surface_alt"]};
        color: {c["text_secondary"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
        font-size: 8pt;
        font-weight: 750;
        padding: 0px;
    }}

    QLabel#NavCount[active="true"] {{
        background-color: {c["selected"]};
        color: {c["selected_text"]};
        border: 1px solid {c["border"]};
    }}

    /* ==========================================
       FICHA DE INFORMACIÓN DEL MANGA
    ========================================== */

    QFrame#MangaInfoPanel {{
        background-color: transparent;
        border: none;
    }}

    QFrame#MangaInfoBox {{
        background-color: {c["info_background"]};
        border: 1px solid {c["info_border"]};
        border-radius: 8px;
    }}

    QLabel#MangaInfoTitle {{
        color: {c["text_primary"]};
        font-size: 20pt;
        font-weight: 750;
        background-color: {c["info_background"]};
        border-radius: 9px;
        padding: 8px 12px;
    }}

    QLabel#MangaInfoText {{
        color: {c["text_secondary"]};
        font-size: 10pt;
        background-color: {c["info_background"]};
        border-radius: 7px;
        padding: 6px 10px;
    }}

    QLabel#MangaInfoTag {{
        color: {c["accent"]};
        font-size: 9pt;
        font-weight: 700;
        background-color: {c["info_background"]};
        border-radius: 7px;
        padding: 6px 10px;
    }}

    /* ==========================================
       LISTAS Y ELEMENTOS SELECCIONABLES
    ========================================== */

    QListWidget,
    QTreeWidget,
    QTableWidget,
    QTableView,
    QTreeView,
    QListView {{
        background-color: {c["surface"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        selection-background-color: {c["selected"]};
        selection-color: {c["selected_text"]};
        alternate-background-color: {c["surface_alt"]};
    }}

    QListWidget::item:selected,
    QTreeWidget::item:selected,
    QTableWidget::item:selected,
    QTableView::item:selected,
    QTreeView::item:selected,
    QListView::item:selected {{
        background-color: {c["selected"]};
        color: {c["selected_text"]};
    }}

    /* ==========================================
       PESTAÑAS
    ========================================== */

    QTabWidget::pane {{
        background-color: {c["surface"]};
        border: 1px solid {c["border"]};
    }}

    QTabBar::tab {{
        background-color: {c["surface_alt"]};
        color: {c["text_secondary"]};
        padding: 9px 15px;
        border: 1px solid {c["border"]};
    }}

    QTabBar::tab:selected {{
        background-color: {c["selected"]};
        color: {c["selected_text"]};
    }}

    QTabBar::tab:hover {{
        background-color: {c["hover"]};
    }}

    /* ==========================================
       CASILLAS Y OPCIONES
    ========================================== */

    QCheckBox,
    QRadioButton {{
        color: {c["text"]};
        spacing: 7px;
    }}
    
    /* ==========================================
       LECTOR DE MANGAS
    ========================================== */

    QLabel#ReaderTitle {{
        color: {c["text_primary"]};
        font-size: 15pt;
        font-weight: bold;
        background-color: transparent;
    }}

    QLabel#ReaderFilename {{
        color: {c["text_secondary"]};
        font-size: 9pt;
        background-color: transparent;
    }}

    QLabel#ReaderPageLabel {{
        color: {c["text_primary"]};
        font-size: 11pt;
        font-weight: bold;
        background-color: transparent;
    }}

    QLabel#ReaderHint {{
        color: {c["text_secondary"]};
        font-size: 9pt;
        background-color: transparent;
    }}

    QPushButton#ReaderBackButton,
    QPushButton#ReaderDirectionButton,
    QPushButton#ReaderPreviousButton,
    QPushButton#ReaderNextButton {{
        background-color: {c["surface_alt"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 6px;
        padding: 9px 16px;
    }}

    QPushButton#ReaderBackButton:hover,
    QPushButton#ReaderDirectionButton:hover,
    QPushButton#ReaderPreviousButton:hover,
    QPushButton#ReaderNextButton:hover {{
        background-color: {c["hover"]};
        color: {c["text_primary"]};
    }}

    """


# ==========================================
# COMPATIBILIDAD CON APP_STYLE
# ==========================================

APP_STYLE = get_app_style("dark")
