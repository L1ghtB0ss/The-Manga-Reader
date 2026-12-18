"""Runtime translation support for The Manga Reader (Spanish / English).

The original Spanish strings remain the source language. This module translates
Qt widget text at creation time and can retranslate existing widgets when the
language preference changes. User-provided manga titles and descriptions are
not translated unless they exactly match a known application label.
"""

from __future__ import annotations

import re
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QPushButton,
    QCheckBox,
    QRadioButton,
    QGroupBox,
    QLineEdit,
    QTextEdit,
    QPlainTextEdit,
    QComboBox,
    QMenu,
    QTabWidget,
    QProgressDialog,
    QProgressBar,
    QToolButton,
    QMessageBox,
    QFileDialog,
    QInputDialog,
)

_LANGUAGE = "es"
_INSTALLED = False
_SOURCE_ROLE = int(Qt.ItemDataRole.UserRole) + 731
_ORIGINALS: dict[tuple[type, str], Any] = {}

# Exact phrases shown by the application. Spanish is kept in the source files;
# these entries provide their English equivalents.
_EN = {
    # Main navigation and library
    "Biblioteca": "Library",
    "📚  Mi biblioteca": "📚  My Library",
    "📖  Leyendo ahora": "📖  Currently Reading",
    "⭐  Mis favoritos": "⭐  My Favorites",
    "Favoritos": "Favorites",
    "Leyendo": "Reading",
    "Pendiente": "Planned",
    "Completado": "Completed",
    "En pausa": "On hold",
    "Configuración": "Settings",
    "⚙️  Ajustes": "⚙️  Settings",
    "PREFERENCIAS": "PREFERENCES",
    "Lectura": "Reading",
    "📖  Lectura": "📖  Reading",
    "📚  Biblioteca": "📚  Library",
    "Apariencia": "Appearance",
    "Rendimiento": "Performance",
    "Almacenamiento": "Storage",
    "Datos y almacenamiento": "Data & Storage",
    "Información": "About",
    "ℹ️  Información": "ℹ️  About",
    "Actualizaciones": "Updates",
    "Busca nuevas versiones de The Manga Reader publicadas en GitHub. La comprobación automática se realiza en segundo plano.": "Check for new versions of The Manga Reader published on GitHub. Automatic checks run in the background.",
    "La comprobación automática se ejecutará al iniciar la aplicación.": "The automatic check will run after the application starts.",
    "Buscar actualizaciones": "Check for updates",
    "Comprobando actualizaciones...": "Checking for updates...",
    "La comprobación de actualizaciones ya está en curso.": "An update check is already in progress.",
    "Ya tienes la versión más reciente.": "You are already using the latest version.",
    "Todavía no hay versiones publicadas en GitHub.": "There are no releases published on GitHub yet.",
    "Sin actualizaciones": "No Updates",
    "Sin versiones publicadas": "No Published Releases",
    "Actualización disponible": "Update Available",
    "Error al buscar actualizaciones": "Error Checking for Updates",
    "Versión no reconocida": "Unrecognized Version",
    "¿Quieres abrir la página de descarga en GitHub?": "Would you like to open the GitHub download page?",
    "Mi biblioteca": "My Library",
    "Buscar manga por título, autor o ilustrador...": "Search manga by title, author, or illustrator...",
    "+ Añadir manga": "+ Add Manga",
    "+ Añadir mi primer manga": "+ Add Your First Manga",
    "Añadir manga": "Add Manga",
    "Editar manga": "Edit Manga",
    "Aún no tienes mangas favoritos": "You don't have any favorite manga yet",
    "Haz clic derecho sobre un manga y selecciona «Añadir a favoritos» para guardarlo aquí.": "Right-click a manga and select “Add to Favorites” to save it here.",
    "Ir a mi biblioteca": "Go to My Library",
    "← Volver a la biblioteca": "← Back to Library",
    "Tu biblioteca está vacía": "Your library is empty",
    "Añade tu primer manga para comenzar a construir tu biblioteca.": "Add your first manga to start building your library.",
    "No se encontraron mangas": "No manga found",
    "No hay resultados que coincidan con tu búsqueda.": "No results match your search.",
    "Limpiar búsqueda": "Clear Search",
    "No tienes mangas en lectura": "You have no manga in progress",
    "Los mangas cuyo estado sea «Leyendo» aparecerán en esta sección.": "Manga marked as “Reading” will appear in this section.",
    "Ver mi biblioteca": "View My Library",
    "Manga no encontrado": "Manga Not Found",
    "No se pudo encontrar este manga en la biblioteca.": "This manga could not be found in the library.",
    "Sin título": "Untitled",
    "Sin título original": "No Original Title",
    "No hay descripción registrada.": "No description has been added.",
    "Todavía no has agregado tomos a este manga.\nImporta tus archivos CBZ, CBR o PDF para comenzar a leer.": "You haven't added any volumes to this manga yet.\nImport CBZ, CBR, or PDF files to start reading.",
    "Reintentar carga": "Retry Loading",
    "The Manga Reader": "The Manga Reader",
    "Descripción": "Description",
    "Título": "Title",
    "Autor": "Author",
    "Ilustrador": "Illustrator",
    "Fecha de incorporación": "Date Added",
    "Estado:": "Status:",
    "Estado": "Status",
    "Tomo": "Volume",
    "tomo": "volume",
    "tomos": "volumes",
    "Página": "Page",
    "página": "page",
    "Páginas": "Pages",
    "manga": "manga",
    "mangas...": "manga...",
    "Tomos": "Volumes",
    "Tomos:": "Volumes:",
    "Tomos importados:": "Imported volumes:",
    "Tomos recuperados:": "Recovered volumes:",
    "Portadas:": "Covers:",
    "Portadas recuperadas:": "Recovered covers:",
    # Manga form
    "Nombre del manga": "Manga Title",
    "Título *": "Title *",
    "Título original": "Original Title",
    "Descripción opcional...": "Optional description...",
    "Opcional": "Optional",
    "Automatizar el estado del manga": "Automatically manage manga status",
    "Estado manual": "Manual Status",
    "Oculta el estado manual mientras la automatización está activa.": "Manual status is hidden while automatic status management is enabled.",
    "Sin tomos: En pausa. Al agregar tomos: Pendiente. Al abrir un tomo para leer: Leyendo.": "No volumes: On hold. When volumes are added: Planned. When a volume is opened for reading: Reading.",
    "Sin tomos: En pausa · Al agregar tomos: Pendiente · Al comenzar a leer: Leyendo.": "No volumes: On hold · When volumes are added: Planned · When reading begins: Reading.",
    "PORTADA DEL MANGA": "MANGA COVER",
    "Sin portada seleccionada": "No cover selected",
    "🖼️  Elegir portada": "🖼️  Choose Cover",
    "🗑️  Quitar portada": "🗑️  Remove Cover",
    "Seleccionar portada": "Select Cover",
    "Seleccionar una imagen de tu computadora": "Select an image from your computer",
    "Quitar la portada actual al guardar los cambios": "Remove the current cover when saving changes",
    "Guardar cambios": "Save Changes",
    "Guardar manga": "Save Manga",
    "Cancelar": "Cancel",
    "Añadir": "Add",
    "Editar": "Edit",
    "Pendiente": "Planned",
    "Leyendo": "Reading",
    "Completado": "Completed",
    "En pausa": "On hold",
    # Manga details and volume actions
    "← Volver al tomo": "← Back to Volume",
    "＋ Importar tomos": "＋ Import Volumes",
    "📄  Importar tomo": "📄  Import Volume",
    "📁  Importar carpeta con tomos": "📁  Import Folder with Volumes",
    "Importar tomo": "Import Volume",
    "Importar carpeta con tomos": "Import Folder with Volumes",
    "Importación finalizada": "Import Complete",
    "Tomos (": "Volumes (",
    "Nuevo tomo": "New Volume",
    "Opciones del tomo": "Volume Options",
    "✏️  Cambiar nombre del tomo": "✏️  Rename Volume",
    "Cambiar nombre del tomo": "Rename Volume",
    "🔄  Cambiar portada": "🔄  Change Cover",
    "🖼️  Agregar portada": "🖼️  Add Cover",
    "🗑️  Eliminar portada": "🗑️  Delete Cover",
    "🗑️  Eliminar portada del tomo": "🗑️  Delete Volume Cover",
    "🗑️  Eliminar tomo": "🗑️  Delete Volume",
    "🗑️  Eliminar manga": "🗑️  Delete Manga",
    "Eliminar manga": "Delete Manga",
    "Eliminar tomo": "Delete Volume",
    "Eliminar portada del tomo": "Delete Volume Cover",
    "Cambiar portada": "Change Cover",
    "Cambiar nombre": "Rename",
    "Confirmar cambio de portada": "Confirm Cover Change",
    "La portada anterior dejará de estar asignada. La imagen original de tu computadora no se eliminará.": "The previous cover will be unassigned. The original image on your computer will not be deleted.",
    "Seleccionar portada del tomo": "Select Volume Cover",
    "Eliminar portada del tomo": "Delete Volume Cover",
    "Este manga está en favoritos": "This manga is in your favorites",
    "⭐  Añadir a favoritos": "⭐  Add to Favorites",
    "⭐  Quitar de favoritos": "⭐  Remove from Favorites",
    "⭐  Añadir a favoritos": "⭐  Add to Favorites",
    "Opciones del tomo": "Volume Options",
    "Archivos de manga (*.cbz *.cbr *.pdf)": "Manga files (*.cbz *.cbr *.pdf)",
    "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp)": "Images (*.png *.jpg *.jpeg *.webp *.bmp)",
    "Seleccionar carpeta con tomos": "Select Folder with Volumes",
    "Sin archivos compatibles": "No Supported Files",
    "La carpeta no contiene archivos CBZ, CBR o PDF.": "The folder does not contain any CBZ, CBR, or PDF files.",
    "Archivo CBZ no especificado": "No CBZ file specified",
    "Sin número": "No number",
    "Tomo importado": "Volume imported",
    "Archivos no importados:": "Files not imported:",
    "archivos...": "files...",
    "Nombre no válido": "Invalid Name",
    "El nombre del tomo no puede estar vacío.": "The volume name cannot be empty.",
    "No se pudo modificar el manga:": "Could not update manga:",
    "No se pudo añadir el manga:": "Could not add manga:",
    "No se pudo eliminar el manga:": "Could not delete manga:",
    "No se pudo eliminar el tomo:": "Could not delete volume:",
    "No se pudo cambiar el nombre:": "Could not rename:",
    "No se pudo abrir el manga": "Could not open manga",
    "No se pudo abrir el tomo": "Could not open volume",
    # Reader controls
    "Lectura: RTL": "Reading: RTL",
    "Dirección: RTL": "Direction: RTL",
    "Dirección: LTR": "Direction: LTR",
    "Dirección japonesa: derecha a izquierda. Pulsa para cambiar a LTR.": "Japanese reading direction: right to left. Click to switch to LTR.",
    "Dirección occidental: izquierda a derecha. Pulsa para cambiar a RTL.": "Western reading direction: left to right. Click to switch to RTL.",
    "Página siguiente · dirección japonesa": "Next page · Japanese reading direction",
    "Página anterior · dirección japonesa": "Previous page · Japanese reading direction",
    "Una página": "Single Page",
    "Dos páginas": "Two Pages",
    "Por páginas": "Page by Page",
    "Continuo": "Continuous",
    "Cambiar presentación del manga": "Change Manga Layout",
    "Cambia entre navegación por páginas y desplazamiento vertical continuo.": "Switch between page-by-page navigation and continuous vertical scrolling.",
    "Portada aparte": "Separate Cover",
    "Mostrar la primera página sola al usar doble página": "Show the first page by itself in double-page mode",
    "Nivel actual de ampliación": "Current zoom level",
    "Alejar (Ctrl + rueda hacia abajo)": "Zoom out (Ctrl + mouse wheel down)",
    "Acercar (Ctrl + rueda hacia arriba)": "Zoom in (Ctrl + mouse wheel up)",
    "Restablecer": "Reset",
    "Restablecer el zoom al 100% (Ctrl + 0)": "Reset zoom to 100% (Ctrl + 0)",
    "Página anterior": "Previous Page",
    "Página siguiente": "Next Page",
    "Página actual. Escribe un número y pulsa Intro para ir directamente.": "Current page. Enter a number and press Enter to jump directly to it.",
    "% completado. Puedes escribir otro número y pulsar Intro para ir directamente. En doble página, el salto se alinea al inicio del par.": "% complete. Enter another number and press Enter to jump directly to it. In double-page mode, the jump aligns to the beginning of the spread.",
    "☆ Marcadores": "☆ Bookmarks",
    "Marcadores de lectura": "Reading Bookmarks",
    "Guarda páginas importantes de este tomo y vuelve a ellas cuando lo necesites. Los marcadores se conservan aunque cierres el lector o cambies el modo de lectura.": "Save important pages in this volume and return to them whenever you need. Bookmarks remain available even after you close the reader or change reading modes.",
    "Consultar, crear, renombrar o eliminar marcadores de este tomo.": "View, create, rename, or delete bookmarks for this volume.",
    "Todavía no hay marcadores. Pulsa «Añadir» para guardar la página actual.": "There are no bookmarks yet. Click “Add” to save the current page.",
    "＋ Añadir": "＋ Add",
    "Renombrar": "Rename",
    "Eliminar": "Delete",
    "Ir a la página": "Go to Page",
    "Cerrar": "Close",
    "Añadir marcador": "Add Bookmark",
    "Eliminar marcador": "Delete Bookmark",
    "Nombre del marcador para la página": "Bookmark name for this page",
    "El nombre del marcador no puede estar vacío.": "The bookmark name cannot be empty.",
    "¿Quieres eliminar el marcador «": "Do you want to delete the bookmark “",
    "ADVERTENCIA. Una vez que seleccione el modo continuo no se guardara el proceso si sale del lector, si quiere mantener su proceso regrese a Por Paginas": "WARNING. Progress is not saved when you exit the reader in continuous mode. To keep your progress, switch back to Page by Page mode.",
    "← Volver al tomo": "← Back to Volume",
    "tamaño original": "Original size",
    "Tamaño original": "Original size",
    "Ajuste de página": "Page Fit",
    "Ajustar a pantalla": "Fit to Screen",
    "Ajustar al ancho": "Fit to Width",
    "Fondo del lector": "Reader Background",
    "Selecciona el color que rodea las páginas.": "Choose the background color around the pages.",
    # Settings: categories and descriptions
    "Personaliza la forma en la que se muestran las páginas de tus mangas.": "Customize how manga pages are displayed.",
    "Personaliza la organización y presentación de tus mangas.": "Customize how your manga library is organized and displayed.",
    "Personaliza los colores y la presentación visual de The Manga Reader.": "Customize the colors and visual appearance of The Manga Reader.",
    "Controla la cantidad de elementos que se cargan y la calidad de las imágenes.": "Control how many items are loaded and the image quality.",
    "Consulta dónde se guardan tus datos y protégelos mediante copias de seguridad.": "See where your data is stored and protect it with backups.",
    "Conoce las funciones principales de The Manga Reader, los formatos compatibles y dónde se guardan tus datos.": "Learn about The Manga Reader's main features, supported formats, and where your data is stored.",
    "Ajuste de página": "Page Fit",
    "Controla el tamaño de las páginas en el lector.": "Control the page size in the reader.",
    "Selecciona el aspecto general de la aplicación.": "Choose the application's overall appearance.",
    "Tema": "Theme",
    "Oscuro": "Dark",
    "Negro OLED": "OLED Black",
    "Claro": "Light",
    "Color de acento": "Accent Color",
    "Color utilizado en botones y elementos destacados.": "Color used for buttons and highlighted elements.",
    "Azul": "Blue",
    "Verde": "Green",
    "Morado": "Purple",
    "Fuente de la interfaz": "Interface Font",
    "Elige la tipografía general de la aplicación.": "Choose the application's interface font.",
    "Desenfoque de portadas": "Cover Blur",
    "Intensidad del fondo difuminado en las fichas.": "Blur intensity used behind detail panels.",
    "Desactivado": "Off",
    "Suave": "Low",
    "Normal": "Normal",
    "Intenso": "High",
    "Ordenar mangas por": "Sort Manga By",
    "Elige el criterio utilizado en la biblioteca.": "Choose the sorting criteria for the library.",
    "Autor": "Author",
    "Fecha de incorporación": "Date Added",
    "Progreso de lectura": "Reading Progress",
    "Orden": "Order",
    "Orden ascendente o descendente.": "Ascending or descending order.",
    "Ascendente": "Ascending",
    "Descendente": "Descending",
    "Tamaño de tarjetas": "Card Size",
    "Modifica el tamaño de las tarjetas de manga.": "Change the size of manga cards.",
    "Compacto": "Compact",
    "Grande": "Large",
    "Columnas de la biblioteca": "Library Columns",
    "Cantidad de tarjetas que se muestran por fila.": "Number of cards displayed per row.",
    "3 columnas": "3 columns",
    "4 columnas": "4 columns",
    "5 columnas": "5 columns",
    "6 columnas": "6 columns",
    "Idioma": "Language",
    "Selecciona el idioma de la interfaz.": "Choose the application interface language.",
    "Español": "Spanish",
    "English": "English",
    "Lectura": "Reading",
    "Fondo del lector": "Reader Background",
    "Personaliza la organización y presentación de tus mangas.": "Customize the organization and appearance of your manga.",
    "Utilizar toda la ventana": "Use Full Window",
    "Oculta la barra superior y la barra lateral al abrir un tomo.": "Hide the top bar and sidebar when opening a volume.",
    "Siguiente página": "Next Page",
    "Avanza una página o un par de páginas.": "Advance one page or a two-page spread.",
    "Retrocede una página o un par de páginas.": "Go back one page or a two-page spread.",
    "Acercar zoom": "Zoom In",
    "Aumenta la ampliación del contenido.": "Increase the content magnification.",
    "Alejar zoom": "Zoom Out",
    "Reduce la ampliación del contenido.": "Decrease the content magnification.",
    "Restablecer zoom": "Reset Zoom",
    "Regresa al zoom del 100 %.": "Return to 100% zoom.",
    "Personalizar atajos": "Customize Shortcuts",
    "›  Personalizar atajos": "›  Customize Shortcuts",
    "Mostrar u ocultar la personalización de atajos.": "Show or hide shortcut customization.",
    "Selecciona un campo y pulsa la combinación deseada. Usa ↺ para recuperar el atajo predeterminado.": "Select a field and press the desired key combination. Use ↺ to restore the default shortcut.",
    "Haz clic y pulsa la combinación deseada.": "Click and press the desired key combination.",
    "Restaurar atajo predeterminado": "Restore Default Shortcut",
    "Atajo no disponible": "Shortcut Unavailable",
    "Esa combinación ya está reservada para otra acción o está asignada a otro atajo. Elige una combinación diferente.": "That combination is reserved for another action or assigned to another shortcut. Choose a different combination.",
    "Atajos configurados: ": "Configured shortcuts: ",
    "Caché de portadas": "Cover Cache",
    "Conserva miniaturas procesadas en memoria para acelerar su visualización.": "Keep processed thumbnails in memory to speed up display.",
    "Calidad de miniaturas": "Thumbnail Quality",
    "La calidad alta suaviza las imágenes; la rápida reduce el trabajo de escalado.": "High quality smooths images; fast mode reduces scaling work.",
    "Alta calidad": "High Quality",
    "Mayor rendimiento": "Higher Performance",
    "Calidad de renderizado PDF": "PDF Rendering Quality",
    "Elige entre mayor detalle o menor tiempo de carga. Solo afecta archivos PDF.": "Choose between greater detail and shorter loading times. This only affects PDF files.",
    "Alta calidad (más lento)": "High Quality (Slower)",
    "Mayor velocidad (menos detalle)": "Faster (Less Detail)",
    "Tomos por carga": "Volumes Per Batch",
    "Cantidad de tomos que se muestran inicialmente y en cada carga adicional.": "Number of volumes shown initially and in each additional batch.",
    "10 tomos": "10 volumes",
    "15 tomos": "15 volumes",
    "25 tomos": "25 volumes",
    "50 tomos": "50 volumes",
    "Crear respaldos automáticamente": "Create Backups Automatically",
    "Realiza una copia de seguridad en segundo plano al iniciar la aplicación cuando haya vencido el intervalo elegido. La primera copia se realizará después de activar esta opción.": "Create a backup in the background when the application starts and the selected interval has elapsed. The first backup will be created after this option is enabled.",
    "Frecuencia de respaldo": "Backup Frequency",
    "Indica cada cuánto tiempo se debe crear una nueva copia.": "Choose how often a new backup should be created.",
    "Cada día": "Every day",
    "Cada 3 días": "Every 3 days",
    "Cada semana": "Every week",
    "Cada 2 semanas": "Every 2 weeks",
    "Versiones automáticas a conservar": "Automatic Backups to Keep",
    "Las copias antiguas solo se eliminarán después de crear una copia nueva correctamente.": "Older backups are deleted only after a new backup has been created successfully.",
    "3 copias": "3 copies",
    "5 copias": "5 copies",
    "10 copias": "10 copies",
    "20 copias": "20 copies",
    "Abrir carpeta de datos": "Open Data Folder",
    "Abrir ubicación de la base de datos": "Open Database Location",
    "Abrir carpeta de respaldos": "Open Backup Folder",
    "Carpeta de datos:": "Data folder:",
    "Carpeta general de respaldos:": "Main backup folder:",
    "Ubicaciones": "Locations",
    "Copias de seguridad": "Backups",
    "Guarda o restaura tu biblioteca, los registros de lectura y las portadas administradas por la aplicación.": "Back up or restore your library, reading records, and covers managed by the application.",
    "＋ Crear respaldo": "＋ Create Backup",
    "↻ Restaurar respaldo": "↻ Restore Backup",
    "Los archivos originales CBZ, CBR y PDF no se incluyen en el respaldo. Sus rutas se conservan, por lo que deben permanecer en su ubicación original.": "Original CBZ, CBR, and PDF files are not included in backups. Their paths are preserved, so the files must remain in their original locations.",
    "Respaldos automáticos:": "Automatic backups:",
    "Previos a restauración:": "Pre-restore backups:",
    "Estado de los respaldos automáticos": "Automatic Backup Status",
    "Último respaldo automático correcto:": "Last successful automatic backup:",
    "Último error:": "Last error:",
    "Todavía no se ha creado ningún respaldo automático.": "No automatic backup has been created yet.",
    "Ubicación de tus datos": "Your Data Location",
    "Respaldos y archivos originales": "Backups and Original Files",
    "Puedes crear respaldos manuales o automáticos desde Ajustes > Almacenamiento. Los respaldos incluyen la información de la biblioteca y las portadas administradas por la aplicación, pero no copian los archivos originales CBZ, CBR ni PDF. Mantén esos archivos en una ubicación estable.": "You can create manual or automatic backups from Settings > Storage. Backups include library information and covers managed by the application, but they do not copy original CBZ, CBR, or PDF files. Keep those files in a stable location.",
    # Information page
    "Estado del proyecto": "Project Status",
    "BIBLIOTECA  •  LECTOR  •  PERSONALIZACIÓN": "LIBRARY  •  READER  •  CUSTOMIZATION",
    "Tu biblioteca, tu ritmo, tu forma de leer.": "Your library, your pace, your way to read.",
    "AVISO DE VERSIÓN BETA": "BETA VERSION NOTICE",
    "Sobre el proyecto": "About the Project",
    "The Manga Reader es una aplicación de biblioteca y lectura diseñada para ofrecerte una experiencia de lectura más fluida, minimalista y personalizable. Es un proyecto independiente desarrollado por una sola persona. Agradecería mucho tu apoyo para que esta aplicación alcance su objetivo. Con el tiempo llegarán nuevas opciones, temas, pestañas, ajustes y muchas otras mejoras. ¡Mantente al tanto de las próximas actualizaciones!": "The Manga Reader is a library and reading application designed to offer a smoother, minimalist, and customizable reading experience. It is an independent project developed by one person. I would greatly appreciate your support as I work to help this application achieve its goal. New features, themes, tabs, settings, and many other improvements will be added over time. Stay tuned for future updates!",
    "ESTA ES UNA BETA. La aplicación está en constante mejora. Si encuentran algún problema, me encargaré de resolverlo y de agregar más opciones a The Manga Reader. ¡AGRADEZCO SU PACIENCIA!": "THIS IS A BETA. The application is constantly improving. If you encounter any problems, I will fix them and add more options to The Manga Reader. I APPRECIATE YOUR PATIENCE!",
    "ESTA ES UNA BETA. La aplicación seguirá mejorando con el tiempo. Si encuentras algún error, te agradeceremos que nos lo informes.": "THIS IS A BETA. The application is constantly improving. If you encounter any problems, I will fix them and add more options to The Manga Reader. I APPRECIATE YOUR PATIENCE!",
    "Formatos compatibles": "Supported Formats",
    "CBZ: cómics y mangas comprimidos en ZIP.\nCBR: archivos RAR; requieren tener instalado un extractor compatible, como WinRAR o 7-Zip.\nPDF: documentos PDF con navegación y renderizado de páginas.": "CBZ: comics and manga archives compressed as ZIP files.\nCBR: RAR archives; a compatible extractor such as WinRAR or 7-Zip is required.\nPDF: PDF documents with page navigation and rendering.",
    "Herramientas de lectura": "Reading Features",
    "El lector ofrece dirección de lectura de derecha a izquierda (RTL) o de izquierda a derecha (LTR), vista de una o dos páginas, desplazamiento continuo, ajuste de página, zoom, marcadores y guardado del progreso por tomo.": "The reader supports right-to-left (RTL) and left-to-right (LTR) reading, single- or double-page view, continuous scrolling, page fitting, zoom, bookmarks, and per-volume progress saving.",
    "Organización de la biblioteca": "Library Organization",
    "Puedes organizar tus mangas por estado, añadirlos a Favoritos, consultar la sección Leyendo y administrar las portadas de mangas y tomos. El estado automático se puede activar o desactivar desde la ventana para añadir o editar un manga.": "Organize manga by status, add titles to Favorites, view the Reading section, and manage manga and volume covers. Automatic status management can be enabled or disabled when adding or editing a manga.",
    "Ubicación de tus datos": "Your Data Location",
    "La base de datos, las portadas administradas por la aplicación y los respaldos se guardan por separado del código del programa, en esta carpeta:\n": "The database, covers managed by the application, and backups are stored separately from the program files in this folder:\n",
    # Common dialogs / errors
    "Error": "Error",
    "Advertencia": "Warning",
    "Confirmar restauración": "Confirm Restore",
    "Error al abrir el manga": "Error Opening Manga",
    "Error al abrir el tomo": "Error Opening Volume",
    "Error al acceder a la carpeta": "Error Accessing Folder",
    "Error al actualizar favoritos": "Error Updating Favorites",
    "Error al cambiar nombre": "Error Renaming",
    "Error al cambiar portada": "Error Changing Cover",
    "Error al cargar la biblioteca": "Error Loading Library",
    "Error al cargar tomos": "Error Loading Volumes",
    "Error al eliminar manga": "Error Deleting Manga",
    "Error al eliminar tomo": "Error Deleting Volume",
    "Error al añadir marcador": "Error Adding Bookmark",
    "Error al eliminar": "Error Deleting",
    "Error al renombrar": "Error Renaming",
    "Error al crear respaldo": "Error Creating Backup",
    "Error al restaurar": "Error Restoring Backup",
    "No se pudo eliminar la portada": "Could not delete the cover",
    "No se pudo leer la carpeta:": "Could not read folder:",
    "No se pudo abrir el archivo:": "Could not open file:",
    "No se pudo actualizar la portada:": "Could not update cover:",
    "No se pudo quitar la portada:": "Could not remove cover:",
    "No se pudo eliminar la portada:": "Could not delete cover:",
    "No se pudieron cargar los tomos:": "Could not load volumes:",
    "No se pudo modificar el favorito:": "Could not update favorite:",
    "No se pudo eliminar la portada:": "Could not delete cover:",
    "No se pudo restaurar el respaldo:": "Could not restore backup:",
    "No se pudo crear la copia de seguridad previa a la restauración.": "Could not create a safety backup before restoring.",
    "Este archivo ya existe. ¿Quieres reemplazarlo?": "This file already exists. Do you want to replace it?",
    "Reemplazar archivo": "Replace File",
    "Seleccionar copia de seguridad": "Select Backup",
    "Respaldos (*.tmrbackup *.zip)": "Backups (*.tmrbackup *.zip)",
    "Respaldos de The Manga Reader (*.tmrbackup);;Archivos ZIP (*.zip)": "The Manga Reader backups (*.tmrbackup);;ZIP files (*.zip)",
    "Respaldo creado": "Backup Created",
    "Restauración completada": "Restore Completed",
    "La biblioteca se actualizará ahora.": "The library will now be refreshed.",
    "También se guardó una copia del estado anterior por seguridad en:": "A safety copy of the previous state was also saved to:",
    "Error al crear respaldo": "Error Creating Backup",
    "Error al restaurar": "Error Restoring Backup",
    "Nombre no válido": "Invalid Name",
    "No se encontró el archivo:": "File not found:",
    "El archivo parece estar dañado.": "The file appears to be damaged.",
    "El archivo no contiene páginas compatibles.": "The file does not contain supported pages.",
    "El PDF no contiene páginas.": "The PDF contains no pages.",
    "Este PDF está protegido con contraseña.": "This PDF is password-protected.",
    "Esta página no pudo leerse. Puedes continuar con la siguiente.": "This page could not be read. You can continue to the next page.",
    "Hay páginas con errores de lectura; puedes continuar y volver a intentarlo.": "Some pages could not be read. You can continue and try again later.",
    "No se pudo guardar el marcador:": "Could not save bookmark:",
    "No se pudo eliminar el marcador:": "Could not delete bookmark:",
    "No se pudo guardar en la base de datos:": "Could not save to the database:",
    "No se pudo interpretar la página": "Could not decode the page",
    "No se pudo convertir la página": "Could not convert the page",
    "No se pudo convertir la página PDF": "Could not render the PDF page",
    "No se pudo abrir el contenido de la página": "Could not open the page content",
    "El nombre del marcador no puede estar vacío.": "The bookmark name cannot be empty.",
    "Atajo no disponible": "Shortcut Unavailable",
    "Sin archivos compatibles": "No Supported Files",
    "Los archivos originales CBZ, CBR y PDF no se incluyen en el respaldo. Sus rutas se conservan, por lo que deben permanecer en su ubicación original.": "Original CBZ, CBR, and PDF files are not included in backups. Their paths are preserved, so the files must remain in their original locations.",
    # General controls and labels
    "Abrir": "Open",
    "Guardar": "Save",
    "Cancelar": "Cancel",
    "Eliminar": "Delete",
    "Cerrar": "Close",
    "Seleccionar": "Select",
    "Reintentar": "Retry",
    "Continuar": "Continue",
    "Buscar": "Search",
    "Descripción opcional...": "Optional description...",
    "Título original": "Original Title",
    "Página anterior": "Previous Page",
    "Página siguiente": "Next Page",
    "Lectura: RTL": "Reading: RTL",
    "Error al añadir marcador": "Error Adding Bookmark",
    "¿Quieres eliminar «": "Do you want to delete “",
    "Completado ·": "Completed ·",
    "Consejo útil": "Useful Tip",
    "Importar tomos": "Import Volumes",
    "＋ Importar tomos": "＋ Import Volumes",
    "Agregar portada": "Add Cover",
    "Quitar portada": "Remove Cover",
    "Eliminar portada": "Delete Cover",
    "Seleccionar imagen": "Select Image",
    "Sin portada": "No Cover",
    "SIN\nPORTADA": "NO\nCOVER",
    "NO COVER\n＋": "NO COVER\n＋",
    "CARGANDO...": "LOADING...",
    "Estado:": "Status:",
    "manga(s)": "manga",
    "Tomos importados:": "Imported volumes:",
    "Archivos no importados:": "Files not imported:",
    "La dirección de lectura (RTL/LTR) se cambia desde el botón de dirección dentro del lector.": "The reading direction (RTL/LTR) can be changed using the direction button in the reader.",
    "Ajuste de página": "Page Fit",
    "Desplazamiento continuo": "Continuous Scrolling",
    "Alta calidad renderiza las páginas a una resolución mínima de 150 DPI cuando se ajustan a pantalla o al ancho. Esto mejora la definición de textos y trazos, pero puede aumentar el tiempo de carga y el uso de memoria.": "High Quality renders pages at a minimum of 150 DPI when fitting to screen or width. This improves text and line definition but may increase loading time and memory usage.",
    "⚠️ Advertencia sobre la calidad PDF": "⚠️ PDF Quality Notice",
    "Ubicaciones": "Locations",
    "Carpeta general de respaldos:": "Main backup folder:",
    "Abrir carpeta de respaldos": "Open Backup Folder",
    "Abrir carpeta de datos": "Open Data Folder",
    "Abrir ubicación de la base de datos": "Open Database Location",
    "No se encontraron mangas": "No Manga Found",
    "No hay resultados que coincidan con tu búsqueda.": "No results match your search.",
    "Nombre del marcador para la página": "Bookmark name for this page",
    "Nombre del marcador": "Bookmark Name",
    "Página actual": "Current Page",
    "Tamaño:": "Size:",
    "manga(s) encontrado(s)": "manga found",
    "Tomos recuperados:": "Recovered volumes:",
    "Portadas recuperadas:": "Recovered covers:",
    "Mangas recuperados:": "Recovered manga:",
    "Progreso de lectura": "Reading Progress",
    "Los respaldos incluyen la información de la biblioteca y las portadas administradas por la aplicación, pero no copian los archivos originales CBZ, CBR ni PDF.": "Backups include library information and covers managed by the application, but do not copy original CBZ, CBR, or PDF files.",
    "Archivos de manga (*.cbz *.cbr *.pdf)": "Manga files (*.cbz *.cbr *.pdf)",
    "Respaldos de The Manga Reader (*.tmrbackup);;Archivos ZIP (*.zip)": "The Manga Reader backups (*.tmrbackup);;ZIP files (*.zip)",
    "Respaldos (*.tmrbackup *.zip)": "Backups (*.tmrbackup *.zip)",
    "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp)": "Images (*.png *.jpg *.jpeg *.webp *.bmp)",
    "La base de datos está dañada.": "The database is corrupted.",
    "La base de datos no pertenece a The Manga Reader.": "The database does not belong to The Manga Reader.",
    "La base de datos tiene archivos auxiliares activos. Cierra otras instancias de The Manga Reader antes de restaurar.": "The database has active auxiliary files. Close other instances of The Manga Reader before restoring.",
    "El respaldo contiene una ruta no permitida.": "The backup contains a disallowed path.",
    "El respaldo contiene una ruta insegura.": "The backup contains an unsafe path.",
    "El respaldo contiene una ruta absoluta.": "The backup contains an absolute path.",
    "El respaldo contiene archivos duplicados.": "The backup contains duplicate files.",
    "El respaldo contiene un archivo dañado:": "The backup contains a damaged file:",
    "El respaldo no contiene una ruta de origen válida.": "The backup does not contain a valid source path.",
    "El respaldo no contiene todas las portadas referenciadas:": "The backup does not contain all referenced covers:",
    "No se encontró el archivo de respaldo.": "The backup file was not found.",
    "No se encontró la base de datos.": "The database was not found.",
    "La carpeta de portadas es un enlace simbólico:": "The covers folder is a symbolic link:",
    "La verificación SHA-256 de la copia no coincidió.": "The copy's SHA-256 verification did not match.",
    "El formato o la versión del respaldo no son compatibles.": "The backup format or version is not supported.",
    "El manifiesto del respaldo es demasiado grande.": "The backup manifest is too large.",
    "El manifiesto del respaldo no es válido.": "The backup manifest is invalid.",
    "El archivo no contiene una copia válida de The Manga Reader.": "The file does not contain a valid The Manga Reader backup.",
    "El módulo de respaldos no generó un archivo válido.": "The backup module did not create a valid file.",
    "Falló la restauración y también hubo problemas al recuperar los datos anteriores:": "The restore failed, and there were also problems recovering the previous data:",
    "Falta una portada utilizada por la biblioteca:": "A cover used by the library is missing:",
    "Archivo no reconocido en el respaldo:": "Unrecognized file in backup:",
    "Guarda el respaldo fuera de las carpetas de portadas.": "Save the backup outside the covers folders.",
    "La aplicación seguirá mejorando con el tiempo.": "The application will continue to improve over time.",
    "THIS IS A BETA. The application is constantly improving. If you encounter any problems, I will fix them and add more options to The Manga Reader. I APPRECIATE YOUR PATIENCE!": "THIS IS A BETA. The application is constantly improving. If you encounter any problems, I will fix them and add more options to The Manga Reader. I APPRECIATE YOUR PATIENCE!",
    "Abre el administrador de marcadores del tomo actual.": "Open the bookmark manager for the current volume.",
    "Aún no has agregado tomos a este manga.\nImporta tus archivos CBZ, CBR o PDF para comenzar a leer.": "You haven't added any volumes to this manga yet.\nImport CBZ, CBR, or PDF files to start reading.",
    "La dirección de lectura (RTL/LTR) se cambia desde el botón de dirección dentro del lector.": "The reading direction (RTL/LTR) can be changed using the direction button in the reader.",
    "ADVERTENCIA. Una vez que seleccione el modo continuo no se guardara el proceso si sale del lector, si quiere mantener su proceso regrese a Por Paginas": "WARNING. Progress is not saved when you exit the reader in continuous mode. To keep your progress, switch back to Page by Page mode.",
    "No se pudo identificar el tomo actual.": "Could not identify the current volume.",
    "No se pudo encontrar este manga en la biblioteca.": "This manga could not be found in the library.",
    "No se pudieron cargar los tomos:": "Could not load volumes:",
    "La portada dejó de estar asignada, pero no se pudo borrar su copia:": "The cover has been unassigned, but its managed copy could not be deleted:",
    "La aplicación va en constante mejora, si encuentran algún problema me encargaré de resolverlo y agregar mas opciones en The Manga Reader, AGRADEZCO SU PACIENCIA!!": "The application is constantly improving. If you encounter any issues, I will work to fix them and add more features to The Manga Reader. THANK YOU FOR YOUR PATIENCE!",
    "El archivo no contiene una copia válida de The Manga Reader.": "The file does not contain a valid The Manga Reader backup.",
    "El archivo no contiene páginas compatibles.": "The file does not contain supported pages.",
    "El decodificador devolvió una imagen vacía.": "The decoder returned an empty image.",
    "No se encontró el archivo de respaldo.": "The backup file was not found.",
    "No se encontró la base de datos.": "The database was not found.",
    "Atajos configurados: ": "Configured shortcuts: ",
    "No se encontró el archivo:": "File not found:",
    "Sin archivos compatibles": "No compatible files",
    "No se pudo abrir el contenido de la página": "Could not open page content",
    "No se pudo interpretar la página": "Could not decode the page",
    "No se pudo convertir la página": "Could not convert the page",
    "No se pudo convertir la página PDF": "Could not render the PDF page",
    "Porcentaje de lectura": "Reading Percentage",
    "Progreso guardado: página": "Progress saved: page",
    "Página 0 /": "Page 0 /",
    "Último error:": "Last error:",
    "Seleccionar copia de seguridad": "Select Backup",
    "No se pudo crear la copia de seguridad previa a la restauración.": "Could not create a safety backup before restoring.",
    "No se pudo restaurar el respaldo:": "Could not restore backup:",
    "Error al eliminar tomo": "Error Deleting Volume",
    "Error al actualizar favoritos": "Error Updating Favorites",
    "Error al cambiar nombre": "Error Renaming",
    "Error al cambiar portada": "Error Changing Cover",
    "Error al cargar la biblioteca": "Error Loading Library",
    "Error al cargar tomos": "Error Loading Volumes",
    "Error al eliminar manga": "Error Deleting Manga",
    "Error al eliminar tomo": "Error Deleting Volume",
    "Error al crear respaldo": "Error Creating Backup",
    "Error al restaurar": "Error Restoring Backup",
    "No se pudo acceder a la carpeta:": "Could not access folder:",
    "El módulo de respaldos no generó un archivo válido.": "The backup module did not create a valid file.",
    "La base de datos está dañada.": "The database is corrupted.",
    "La base de datos no pertenece a The Manga Reader.": "The database does not belong to The Manga Reader.",
    "La base de datos tiene archivos auxiliares activos. Cierra otras instancias de The Manga Reader antes de restaurar.": "The database has active auxiliary files. Close other instances of The Manga Reader before restoring.",
    "El respaldo contiene una ruta absoluta.": "The backup contains an absolute path.",
    "El respaldo contiene una ruta insegura.": "The backup contains an unsafe path.",
    "El respaldo contiene una ruta no permitida.": "The backup contains a disallowed path.",
    "El respaldo contiene archivos duplicados.": "The backup contains duplicate files.",
    "El respaldo contiene un archivo dañado:": "The backup contains a damaged file:",
    "El respaldo no contiene todas las portadas referenciadas:": "The backup does not contain all referenced covers:",
    "El respaldo no contiene una ruta de origen válida.": "The backup does not contain a valid source path.",
    "La carpeta de portadas es un enlace simbólico:": "The covers folder is a symbolic link:",
    "La verificación SHA-256 de la copia no coincidió.": "The copy's SHA-256 verification did not match.",
    "El manifiesto del respaldo no es válido.": "The backup manifest is invalid.",
    "El manifiesto del respaldo es demasiado grande.": "The backup manifest is too large.",
    "El formato o la versión del respaldo no son compatibles.": "The backup format or version is not supported.",
    "Falló la restauración y también hubo problemas al recuperar los datos anteriores:": "The restore failed, and there were also problems recovering the previous data:",
    "Falta una portada utilizada por la biblioteca:": "A cover used by the library is missing:",
    "Archivo no reconocido en el respaldo:": "Unrecognized file in backup:",
    "Guarda el respaldo fuera de las carpetas de portadas.": "Save the backup outside the covers folders.",
    "Reemplazar archivo": "Replace File",
    "Confirmar restauración": "Confirm Restore",
    "Seleccionar copia de seguridad": "Select Backup",
    "Ubicaciones": "Locations",
    "Estado de los respaldos automáticos": "Automatic Backup Status",
    "Frecuencia de respaldo": "Backup Frequency",
    "Versión de The Manga Reader": "The Manga Reader Version",
    "Automatizar el estado del manga": "Automatically manage manga status",
    "No se pudo eliminar la portada": "Could not delete the cover",
    "No se pudo actualizar el favorito:": "Could not update favorite:",
    "🎨  Apariencia": "🎨  Appearance",
    "⚡  Rendimiento": "⚡  Performance",
    "💾  Almacenamiento": "💾  Storage",
    "📖  Lectura": "📖  Reading",
    "📚  Biblioteca": "📚  Library",
    "ℹ️  Información": "ℹ️  About",
    "Español": "Spanish",
    "NO COVER\n\n＋": "NO COVER\n\n＋",
    "Alta calidad renderiza las páginas a una resolución mínima de 150 DPI cuando se ajustan a pantalla o al ancho. Esto mejora la definición de textos y trazos, pero puede aumentar el tiempo de carga y el uso de memoria.\n\nMayor velocidad renderiza solo la resolución necesaria para el tamaño visible. Las páginas pueden verse menos nítidas, especialmente al ampliar con zoom.\n\nEsta opción no modifica archivos CBZ o CBR. En el modo «Tamaño original» ambas opciones conservan el mismo tamaño aparente, pero el modo rápido puede verse menos definido.": "High Quality renders pages at a minimum of 150 DPI when fitting to screen or width. This improves text and line definition, but may increase loading time and memory usage.\n\nFaster mode renders only at the resolution needed for the visible size. Pages may look less sharp, especially when zoomed in.\n\nThis option does not affect CBZ or CBR files. In Original Size mode, both options keep the same apparent dimensions, but Fast mode may look less detailed.",
    "NO COVER\n＋": "NO COVER\n＋",
    "NO COVER\n\n＋": "NO COVER\n\n＋",
    "THE MANGA\nREADER": "THE MANGA\nREADER",
    "Sin portada seleccionada": "No cover selected",
    "PREFERENCIAS": "PREFERENCES",
    "Estado manual": "Manual Status",
    "PORTADA DEL MANGA": "MANGA COVER",
    "Seleccionar portada": "Select Cover",
    "Quitar la portada actual al guardar los cambios": "Remove the current cover when saving changes",
    "🖼️  Elegir portada": "🖼️  Choose Cover",
    "🗑️  Quitar portada": "🗑️  Remove Cover",
    "← Volver al tomo": "← Back to Volume",
    "☆ Marcadores": "☆ Bookmarks",
    "Restablecer": "Reset",
    "Cerrar": "Close",
    "Añadir marcador": "Add Bookmark",
    "Renombrar marcador": "Rename Bookmark",
    "Error al renombrar": "Error Renaming",
    "Error al eliminar": "Error Deleting",
    "Página actual. Escribe un número y pulsa Intro para ir directamente.": "Current page. Enter a number and press Enter to jump directly to it.",
    "Selecciona el idioma de la interfaz.": "Choose the application interface language.",
    "No se pudo eliminar la portada": "Could not delete the cover",
    "Marcadores de lectura": "Reading Bookmarks",
    "Dirección: RTL": "Direction: RTL",
    "Dirección: LTR": "Direction: LTR",
    "Por páginas": "Page by Page",
    "Dos páginas": "Two Pages",
    "Una página": "Single Page",
    "Continuo": "Continuous",
    "Portada aparte": "Separate Cover",
    "Siguiente página": "Next Page",
    "Página anterior": "Previous Page",
    "Página siguiente": "Next Page",
    "No se pudo abrir el tomo": "Could not open volume",
    "No se pudo eliminar el favorito:": "Could not remove favorite:",
    "Importación finalizada": "Import Complete",
    "Escribe el nuevo nombre:": "Enter the new name:",
    "¿Quieres eliminar esta portada?\n\nEl tomo y su archivo CBZ original permanecerán intactos.": "Do you want to delete this cover?\n\nThe volume and its original CBZ file will remain intact.",
    "¿Quieres reemplazar la portada actual?\n\nLa copia anterior se eliminará si ya no está siendo utilizada por otro registro.\n\nEl archivo CBZ original no será modificado.": "Do you want to replace the current cover?\n\nThe previous managed copy will be deleted if it is no longer used by another entry.\n\nThe original CBZ file will not be modified.",
    "¿Quieres continuar?": "Do you want to continue?",
    "Escribe un nombre para el marcador.": "Enter a name for the bookmark.",
    "Nuevo nombre:": "New name:",
    "Crear copia de seguridad": "Create Backup",
    "ATENCIÓN:\n\nLa restauración reemplazará tu biblioteca actual, incluyendo sus registros de mangas, tomos, progreso de lectura y portadas administradas.\n\nEsta operación no se puede deshacer desde la aplicación.\n\nLos archivos CBZ, CBR y PDF originales no se modificarán.\n\n¿Quieres continuar?": "WARNING:\n\nRestoring will replace your current library, including manga and volume records, reading progress, and covers managed by the application.\n\nThis action cannot be undone from within the application.\n\nOriginal CBZ, CBR, and PDF files will not be modified.\n\nDo you want to continue?",
    "Eliminar portada del tomo": "Delete Volume Cover",
    "Eliminar tomo": "Delete Volume",
    "Eliminar manga": "Delete Manga",
    "Marcadores": "Bookmarks",
    "Renombrar marcador": "Rename Bookmark",
    "El nombre del marcador no puede estar vacío.": "The bookmark name cannot be empty.",
    "Error al actualizar favoritos": "Error Updating Favorites",
    "Error al cargar la biblioteca": "Error Loading Library",
    "Error al abrir el manga": "Error Opening Manga",
    "Error al abrir el tomo": "Error Opening Volume",
    "Error al cambiar nombre": "Error Renaming",
    "Error al cambiar portada": "Error Changing Cover",
    "Error al eliminar tomo": "Error Deleting Volume",
    "Error al eliminar manga": "Error Deleting Manga",
    "Error al cargar tomos": "Error Loading Volumes",
    "Error al acceder a la carpeta": "Error Accessing Folder",
    "Error al crear respaldo": "Error Creating Backup",
    "Error al restaurar": "Error Restoring Backup",
    "No se pudo identificar el tomo actual.": "Could not identify the current volume.",
    "No se pudo eliminar la portada": "Could not delete the cover",
    "La carpeta no contiene archivos CBZ, CBR o PDF.": "The folder does not contain any CBZ, CBR, or PDF files.",
    "El nombre del tomo no puede estar vacío.": "The volume name cannot be empty.",
    "No se pudo modificar el favorito:": "Could not update favorite:",
    "No se pudo cambiar el nombre:": "Could not rename:",
    "No se pudo abrir el archivo:": "Could not open file:",
    "No se pudo leer la carpeta:": "Could not read folder:",
    "No se pudo actualizar la portada:": "Could not update cover:",
    "No se pudo quitar la portada:": "Could not remove cover:",
    "No se pudo eliminar el tomo:": "Could not delete volume:",
    "No se pudo eliminar el manga:": "Could not delete manga:",
    "No se pudo abrir el manga:": "Could not open manga:",
    "No se pudo abrir el tomo:": "Could not open volume:",
    "No se pudo modificar el manga:": "Could not update manga:",
    "No se pudo añadir el manga:": "Could not add manga:",
    "No se pudo encontrar este manga en la biblioteca.": "This manga could not be found in the library.",
    "No se pudo guardar el marcador:": "Could not save bookmark:",
    "No se pudo eliminar el marcador:": "Could not delete bookmark:",
    "No se pudo guardar en la base de datos:": "Could not save to the database:",
    "La portada anterior dejará de estar asignada. La imagen original de tu computadora no se eliminará.": "The previous cover will be unassigned. The original image on your computer will not be deleted.",
    "Este archivo ya existe. ¿Quieres reemplazarlo?": "This file already exists. Do you want to replace it?",
    "ATENCIÓN:": "WARNING:",
    "Marcadores": "Bookmarks",
    "Nombre del marcador para la página": "Bookmark name for this page",
    "Ir a la página": "Go to Page",
    "Página actual. Escribe un número y pulsa Intro para ir directamente.": "Current page. Enter a number and press Enter to jump directly to it.",
    "Progreso guardado: página": "Progress saved: page",
    "No se encontró el archivo:": "File not found:",
    "No hay resultados que coincidan con tu búsqueda.": "No results match your search.",
    "No se encontraron mangas": "No manga found",
    "Aún no tienes mangas favoritos": "You don't have any favorite manga yet",
}

# Additional labels, multi-line dialogs and explanatory text. These entries
# complement the original dictionary and keep the Spanish source strings intact.
_EN.update({
    "Idioma": "Language",
    "Selecciona el idioma de la interfaz.": "Choose the application interface language.",
    "Español": "Spanish",
    "English": "English",
    "Base de datos:\n": "Database:\n",
    "Carpeta de datos:\n": "Data folder:\n",
    "Carpeta general de respaldos:\n\n\nRespaldos automáticos:\n\nManuales:\n\nPrevios a restauración:\n": "Main backup folder:\n\n\nAutomatic backups:\n\nManual backups:\n\nPre-restore backups:\n",
    "Esta operación no se puede deshacer desde la aplicación.": "This action cannot be undone from within the application.",
    "Los archivos CBZ, CBR y PDF originales no se modificarán.": "The original CBZ, CBR, and PDF files will not be modified.",
    "¿Quieres continuar?": "Do you want to continue?",
    "La biblioteca se restauró correctamente.": "The library was restored successfully.",
    "También se guardó una copia del estado anterior por seguridad en:": "A copy of the previous state was also saved for safety at:",
    "La biblioteca se actualizará ahora.": "The library will now be refreshed.",
    "La copia de seguridad se creó correctamente.": "The backup was created successfully.",
    "Ubicación:": "Location:",
    "Archivo:": "File:",
    "El tomo desaparecerá de la ficha del manga.": "The volume will be removed from the manga details.",
    "El archivo CBZ original NO será eliminado.": "The original CBZ file will NOT be deleted.",
    "Los archivos CBZ originales y las imágenes originales de tu computadora NO serán eliminados.": "The original CBZ files and images on your computer will NOT be deleted.",
    "También se eliminarán sus": "Its registered volumes will also be deleted:",
    "Esta operación no se puede deshacer.": "This action cannot be undone.",
    "Duplicados omitidos:": "Duplicates skipped:",
    "Detalles:": "Details:",
    "Tamaño:": "Size:",
    "Manuales:": "Manual backups:",
    "Previos a restauración:": "Pre-restore backups:",
    "Estado del proyecto": "Project Status",
    "ESTA ES UNA BETA. La aplicación está en constante mejora. Si encuentran algún problema, me encargaré de resolverlo y de agregar más opciones a The Manga Reader. ¡AGRADEZCO SU PACIENCIA!": "THIS IS A BETA. The application is constantly improving. If you encounter any problems, I will fix them and add more options to The Manga Reader. I APPRECIATE YOUR PATIENCE!",
})

# Exact replacements used in composed labels, progress summaries and errors.
_PARTS = {
    "Tomos importados:": "Imported volumes:",
    "Archivos no importados:": "Files not imported:",
    "Mangas recuperados:": "Recovered manga:",
    "Tomos recuperados:": "Recovered volumes:",
    "Portadas recuperadas:": "Recovered covers:",
    "Completado ·": "Completed ·",
    "Pendiente": "Planned",
    "Leyendo": "Reading",
    "Completado": "Completed",
    "En pausa": "On hold",
    "tomos  ·  Quedan": "volumes · Remaining",
    "Tomos (": "Volumes (",
    "Carpeta de datos:": "Data folder:",
    "Carpeta general de respaldos:": "Main backup folder:",
    "Último error:": "Last error:",
    "Último respaldo automático correcto:": "Last successful automatic backup:",
    "Error al abrir el tomo": "Error Opening Volume",
    "Error al abrir el manga": "Error Opening Manga",
    "No se pudo modificar el manga:": "Could not update manga:",
    "No se pudo añadir el manga:": "Could not add manga:",
    "No se pudo eliminar el manga:": "Could not delete manga:",
    "No se pudo eliminar el tomo:": "Could not delete volume:",
    "No se pudo cambiar el nombre:": "Could not rename:",
    "No se pudo abrir el archivo:": "Could not open file:",
    "No se pudo leer la carpeta:": "Could not read folder:",
    "No se pudo actualizar la portada:": "Could not update cover:",
    "No se pudo quitar la portada:": "Could not remove cover:",
    "No se pudieron cargar los tomos:": "Could not load volumes:",
    "No se pudo modificar el favorito:": "Could not update favorite:",
    "marcador(es) guardado(s) en este tomo.": "bookmark(s) saved in this volume.",
    "página anterior": "previous page",
    "siguiente página": "next page",
    "tomos": "volumes",
    "tomo": "volume",
    "Página": "Page",
}

_PARTS.update({
    "Base de datos:\n": "Database:\n",
    "Carpeta de datos:\n": "Data folder:\n",
    "Carpeta general de respaldos:": "Main backup folder:",
    "Respaldos automáticos:": "Automatic backups:",
    "Manuales:": "Manual backups:",
    "Previos a restauración:": "Pre-restore backups:",
    "Cargando ": "Loading ",
    " mangas...": " manga...",
    "Estado:": "Status:",
    "Tomo ": "Volume ",
    "Página ": "Page ",
    "Páginas ": "Pages ",
    "Nombre del marcador para la página ": "Bookmark name for page ",
    "Progreso guardado: página ": "Progress saved: page ",
    "marcador(es) guardado(s) en este tomo.": "bookmark(s) saved in this volume.",
    "Duplicados omitidos:": "Duplicates skipped:",
    "Detalles:": "Details:",
    "Tomos: ": "Volumes: ",
    "Mangas: ": "Manga: ",
    "Portadas: ": "Covers: ",
    "Tamaño: ": "Size: ",
    "Ubicación:\n": "Location:\n",
    "Archivo: ": "File: ",
    "También se guardó una copia del estado anterior por seguridad en:": "A copy of the previous state was also saved for safety at:",
    "La biblioteca se restauró correctamente.": "The library was restored successfully.",
    "La biblioteca se actualizará ahora.": "The library will now be refreshed.",
    "La copia de seguridad se creó correctamente.": "The backup was created successfully.",
    "El tomo desaparecerá de la ficha del manga.": "The volume will be removed from the manga details.",
    "El archivo CBZ original NO será eliminado.": "The original CBZ file will NOT be deleted.",
    "Los archivos CBZ originales y las imágenes originales de tu computadora NO serán eliminados.": "The original CBZ files and images on your computer will NOT be deleted.",
    "Esta operación no se puede deshacer.": "This action cannot be undone.",
    "No se pudieron cargar los marcadores:": "Could not load bookmarks:",
    "No se pudieron cargar los tomos:": "Could not load volumes:",
    "No se pudieron crear las tarjetas:": "Could not create the cards:",
    "No se pudo construir la ficha:": "Could not build the details page:",
    "No se pudo crear la copia de seguridad:": "Could not create the backup:",
    "No se pudo actualizar el marcador:": "Could not update the bookmark:",
    "No se pudo guardar el marcador:": "Could not save the bookmark:",
    "No se pudo eliminar el marcador:": "Could not delete the bookmark:",
    "No se pudo eliminar la portada": "Could not delete the cover",
    "No se pudo guardar en la base de datos:": "Could not save to the database:",
    "No se pudo restaurar el respaldo:": "Could not restore the backup:",
    "Error al acceder a la carpeta": "Error Accessing Folder",
    "Error al actualizar favoritos": "Error Updating Favorites",
    "Error al añadir marcador": "Error Adding Bookmark",
    "Error al cambiar nombre": "Error Renaming",
    "Error al cambiar portada": "Error Changing Cover",
    "Error al cargar la biblioteca": "Error Loading Library",
    "Error al cargar tomos": "Error Loading Volumes",
    "Error al crear respaldo": "Error Creating Backup",
    "Error al eliminar": "Error Deleting",
    "Error al renombrar": "Error Renaming",
    "No se pudo abrir el archivo:\n\n": "Could not open the file:\n\n",
    "No se pudo eliminar la portada\n": "Could not delete the cover\n",
    "No se pudo guardar en la base de datos: . Se conservó una copia local en la configuración.": "Could not save to the database. A local copy was preserved in the configuration.",
    "Haz clic y pulsa la combinación deseada.": "Click and press the desired key combination.",
    " Haz clic y pulsa la combinación deseada.": " Click and press the desired key combination.",
    "La portada dejó de estar asignada, pero no se pudo borrar su copia:": "The cover was unassigned, but its stored copy could not be deleted:",
    "Y otros ": "And ",
    " archivos...": " files...",
    "＋ Cargar siguientes  tomos  ·  Quedan ": "＋ Load next volumes  ·  Remaining ",
    "manga(s)": "manga",
    "Atajos configurados: ": "Configured shortcuts: ",
    "siguiente página": "next page",
    "página anterior": "previous page",
    "Falló la restauración y también hubo problemas ":
        "The restore failed, and additional errors occurred ",
    "al recuperar los datos anteriores:\n":
        "while recovering the previous data:\n",
    "acercar zoom": "zoom in",
    "alejar zoom": "zoom out",
    "restablecer zoom": "reset zoom",
    "Sin asignar": "Unassigned",
    "También funcionan:": "Also supported:",
    "para navegar según RTL o LTR": "to navigate according to RTL or LTR",
    "RePág / AvPág para anterior / siguiente": "Page Up / Page Down for previous / next",
    "Inicio / Fin para primera / última página": "Home / End for first / last page",
    "Esc para volver al tomo": "Esc to return to the volume",
    "Ctrl + rueda del ratón para acercar o alejar.": "Ctrl + mouse wheel to zoom in or out.",
    " Haz clic y pulsa la combinación deseada.": " Click and press the desired key combination.",
    "—": "—",
    " de tu biblioteca?": " from your library?",
    "\n\nEl tomo desaparecerá de la ficha del manga.": "\n\nThe volume will be removed from the manga details.",
    "El tomo desaparecerá de la ficha del manga.": "The volume will be removed from the manga details.",
    "El archivo CBZ original NO será eliminado.": "The original CBZ file will NOT be deleted.",
    "Los archivos CBZ originales y las imágenes originales de tu computadora NO serán eliminados.": "The original CBZ files and images on your computer will NOT be deleted.",
    "Esta operación no se puede deshacer.": "This action cannot be undone.",
    "\nArchivo: ": "\nFile: ",
    "No se pudo cargar": "Could not load",
    "registrados.": "registered.",
})


# Final language polish and general settings labels. These overrides keep the
# English interface concise and natural, while making the General page the
# single home for application-wide preferences.
_EN.update({
    "🌐  General": "🌐  General",
    "General": "General",
    "Configura las preferencias generales de The Manga Reader.":
        "Manage your general preferences for The Manga Reader.",
    "Controla las preferencias generales de la aplicación, incluido el idioma de la interfaz.":
        "Manage app-wide preferences, including the interface language.",
    "Idioma de la aplicación": "App Language",
    "Selecciona el idioma en el que se mostrarán los textos de la interfaz.":
        "Choose the language used throughout the app.",
    "Conoce The Manga Reader, sus funciones principales y la información útil para utilizar la aplicación.":
        "Explore The Manga Reader, its key features, and practical information to help you get started.",
    "Conserva una copia de tus archivos originales y crea respaldos periódicos. Si reinstalas la aplicación, tus datos se mantienen en la carpeta de usuario siempre que no la elimines manualmente.":
        "Keep a copy of your original files and make regular backups. If you reinstall the app, your data will remain in your user folder unless you delete it manually.",
    "Tu biblioteca, tu ritmo, tu forma de leer.":
        "Your library, your pace, your way of reading.",
    "The Manga Reader es una aplicación de biblioteca y lectura diseñada para ofrecerte una experiencia de lectura más fluida, minimalista y personalizable. Es un proyecto independiente desarrollado por una sola persona. Agradecería mucho tu apoyo para que esta aplicación alcance su objetivo. Con el tiempo llegarán nuevas opciones, temas, pestañas, ajustes y muchas otras mejoras. ¡Mantente al tanto de las próximas actualizaciones!":
        "The Manga Reader is a manga library and reader designed to provide a smooth, minimalist, and customizable reading experience. It is an independent project developed by one person. Your support would mean a lot and help this project reach its goal. More features, themes, tabs, settings, and other improvements will be added over time. Stay tuned for future updates!",
    "Autor sin especificar": "Unknown author",
    "Sin especificar": "Not specified",
    "Sin comenzar": "Not started",
    "Mayor rendimiento": "Performance Mode",
    "Mayor velocidad (menos detalle)": "Faster Rendering (Lower Detail)",
    "Alta calidad (más lento)": "Higher Quality (Slower)",
    "Desenfoque de portadas": "Cover Background Blur",
    "Intensidad del fondo difuminado en las fichas.":
        "Controls the blurred background effect on manga detail pages.",
    "La calidad alta suaviza las imágenes; la rápida reduce el trabajo de escalado.":
        "High quality produces smoother thumbnails, while fast mode reduces scaling work.",
    "No se encontraron mangas": "No manga found",
    "Aún no tienes mangas favoritos": "You haven't added any manga to your favorites yet.",
    "No tienes mangas en lectura": "You don't have any manga in progress.",
    "Los mangas cuyo estado sea «Leyendo» aparecerán en esta sección.":
        "Manga marked as “Reading” will appear in this section.",
    "Por páginas": "Page by Page",
    "Restablecer el zoom al 100% (Ctrl + 0)": "Reset zoom to 100% (Ctrl + 0)",
    "Regresa al zoom del 100 %.": "Return to 100% zoom.",
    "Selecciona el aspecto general de la aplicación.":
        "Choose the overall appearance of the app.",
    "Color utilizado en botones y elementos destacados.":
        "Accent color used for buttons and highlighted elements.",
})

# Additional messages surfaced by validation, file handling, and PDF/archive
# backends. Exact entries translate standalone errors; the matching _PARTS
# entries also translate them when embedded in a larger diagnostic message.
_EN.update({
    "Tipo de portada no válido.": "Invalid cover type.",
    "No se encontró la imagen de portada seleccionada.": "The selected cover image could not be found.",
    "El formato de imagen no está permitido.": "This image format is not supported.",
    "El formato de imagen extraído no está permitido.": "The extracted image format is not supported.",
    "La imagen extraída está vacía.": "The extracted image is empty.",
    "El archivo no contiene imágenes compatibles.": "The file contains no supported images.",
    "No se encontró el archivo CBZ.": "The CBZ file could not be found.",
    "No se encontró el archivo CBR.": "The CBR file could not be found.",
    "No se encontró el archivo PDF.": "The PDF file could not be found.",
    "El PDF no contiene páginas.": "The PDF contains no pages.",
    "Formato no compatible: {value}": "Unsupported format: {value}",
    "El adaptador PDF solo exporta PNG.": "The PDF adapter only exports PNG.",
    "El documento PDF ya está cerrado.": "The PDF document is already closed.",
    "Página PDF fuera de rango: {value}": "PDF page index out of range: {value}",
    "El título del manga es obligatorio.": "A manga title is required.",
    "No se encontró el manga que intentas modificar.": "The manga you are trying to update could not be found.",
    "No se encontró el manga para modificar sus favoritos.": "The manga whose favorites you are trying to update could not be found.",
    "No se encontró el manga al que quieres añadir el tomo.": "The manga you are trying to add a volume to could not be found.",
    "Este archivo ya está importado en este manga.": "This file has already been imported into this manga.",
    "El límite o desplazamiento de tomos no es válido.": "The volume limit or offset is invalid.",
    "No se encontró el tomo que intentas modificar.": "The volume you are trying to update could not be found.",
    "No se encontró el tomo que intentas eliminar.": "The volume you are trying to delete could not be found.",
    "El nombre del tomo no puede estar vacío.": "The volume name cannot be empty.",
    "No se encontró el tomo que intentas renombrar.": "The volume you are trying to rename could not be found.",
    "El progreso de lectura no es válido.": "The reading progress is invalid.",
    "No se encontró el tomo para guardar su progreso.": "The volume for this reading progress could not be found.",
    "La página del marcador no es válida.": "The bookmark page is invalid.",
    "La página del marcador no puede ser negativa.": "The bookmark page cannot be negative.",
    "El nombre del marcador no puede estar vacío.": "The bookmark name cannot be empty.",
    "El nombre del marcador no puede superar 120 caracteres.": "The bookmark name cannot exceed 120 characters.",
    "No se encontró el tomo al que pertenece el marcador.": "The volume associated with this bookmark could not be found.",
    "No se encontró el marcador que intentas modificar.": "The bookmark you are trying to update could not be found.",
    "No se encontró el marcador que intentas eliminar.": "The bookmark you are trying to delete could not be found.",
    "No se encontró el manga que intentas eliminar.": "The manga you are trying to delete could not be found.",
    "El identificador del manga no es válido.": "The manga ID is invalid.",
    "El identificador del tomo no es válido.": "The volume ID is invalid.",
    "El identificador del marcador no es válido.": "The bookmark ID is invalid.",
    "La verificación SHA-256 de la copia no coincidió.": "The backup copy failed SHA-256 verification.",
    "La base de datos está dañada.": "The database is corrupted.",
    "La base de datos no pertenece a The Manga Reader.": "This database does not belong to The Manga Reader.",
    "La base de datos contiene referencias inconsistentes.": "The database contains inconsistent references.",
    "Guarda el respaldo fuera de las carpetas de portadas.": "Save the backup outside the covers folders.",
    "La carpeta de portadas es un enlace simbólico: {value}": "The covers folder is a symbolic link: {value}",
    "Falta una portada utilizada por la biblioteca: {value}": "A cover used by the library is missing: {value}",
    "El respaldo contiene una ruta no permitida.": "The backup contains a disallowed path.",
    "El respaldo contiene una ruta insegura.": "The backup contains an unsafe path.",
    "El respaldo contiene una ruta absoluta.": "The backup contains an absolute path.",
    "Archivo no reconocido en el respaldo: {value}": "Unrecognized file in backup: {value}",
    "El archivo no contiene una copia válida de The Manga Reader.": "The file does not contain a valid The Manga Reader backup.",
    "El manifiesto del respaldo es demasiado grande.": "The backup manifest is too large.",
    "El respaldo contiene un archivo dañado: {value}": "The backup contains a damaged file: {value}",
    "El manifiesto del respaldo no es válido.": "The backup manifest is invalid.",
    "El formato o la versión del respaldo no son compatibles.": "The backup format or version is not supported.",
    "El respaldo no contiene una ruta de origen válida.": "The backup does not contain a valid source path.",
    "La base de datos tiene archivos auxiliares activos. Cierra otras instancias de The Manga Reader antes de restaurar.": "The database has active auxiliary files. Close other instances of The Manga Reader before restoring.",
    "El decodificador devolvió una imagen vacía.": "The decoder returned an empty image.",
    "No se pudo convertir la página PDF {value}.": "Could not render PDF page {value}.",
    "No se pudo abrir el contenido de la página {value}.": "Could not open page content {value}.",
    "No se pudo interpretar la página {value}: {value}": "Could not decode page {value}: {value}",
    "No se pudo convertir la página {value}.": "Could not convert page {value}.",
    "El módulo de respaldos no generó un archivo válido.": "The backup module did not create a valid file.",
    "No se encontró un extractor RAR compatible.": "No compatible RAR extractor was found.",
    "Extractor RAR detectado: {value}": "RAR extractor detected: {value}",
    "Extractor RAR compatible detectado.": "A compatible RAR extractor was detected.",
    "Error de memoria": "Out of memory",
    "Archivo corrupto": "Corrupt file",
    "formato no válido.": "unsupported format.",
    "error de base de datos:": "database error:",
})

_EN.update({
    "No se encontró un extractor compatible para abrir archivos CBR.\n\nInstala WinRAR (UnRAR) o 7-Zip, o coloca UnRAR.exe en la carpeta tools junto a la aplicación. También puedes indicar su ruta mediante la variable de entorno TMR_UNRAR_PATH.\n\nLos archivos CBZ y PDF no necesitan este componente externo.":
        "No compatible extractor was found for opening CBR files.\n\nInstall WinRAR (UnRAR) or 7-Zip, place UnRAR.exe in the tools folder next to the application, or set its location with the TMR_UNRAR_PATH environment variable.\n\nCBZ and PDF files do not require this external component.",
})

_PARTS.update({
    "No se encontró el archivo CBZ.": "The CBZ file could not be found.",
    "No se encontró el archivo CBR.": "The CBR file could not be found.",
    "No se encontró el archivo PDF.": "The PDF file could not be found.",
    "Tipo de portada no válido.": "Invalid cover type.",
    "No se encontró la imagen de portada seleccionada.": "The selected cover image could not be found.",
    "El formato de imagen no está permitido.": "This image format is not supported.",
    "El formato de imagen extraído no está permitido.": "The extracted image format is not supported.",
    "La imagen extraída está vacía.": "The extracted image is empty.",
    "El archivo no contiene imágenes compatibles.": "The file contains no supported images.",
    "El PDF no contiene páginas.": "The PDF contains no pages.",
    "El documento PDF ya está cerrado.": "The PDF document is already closed.",
    "Página PDF fuera de rango:": "PDF page index out of range:",
    "El título del manga es obligatorio.": "A manga title is required.",
    "No se encontró el manga que intentas modificar.": "The manga you are trying to update could not be found.",
    "No se encontró el manga para modificar sus favoritos.": "The manga whose favorites you are trying to update could not be found.",
    "No se encontró el manga al que quieres añadir el tomo.": "The manga you are trying to add a volume to could not be found.",
    "Este archivo ya está importado en este manga.": "This file has already been imported into this manga.",
    "El límite o desplazamiento de tomos no es válido.": "The volume limit or offset is invalid.",
    "No se encontró el tomo que intentas modificar.": "The volume you are trying to update could not be found.",
    "No se encontró el tomo que intentas eliminar.": "The volume you are trying to delete could not be found.",
    "El nombre del tomo no puede estar vacío.": "The volume name cannot be empty.",
    "No se encontró el tomo que intentas renombrar.": "The volume you are trying to rename could not be found.",
    "El progreso de lectura no es válido.": "The reading progress is invalid.",
    "No se encontró el tomo para guardar su progreso.": "The volume for this reading progress could not be found.",
    "La página del marcador no es válida.": "The bookmark page is invalid.",
    "La página del marcador no puede ser negativa.": "The bookmark page cannot be negative.",
    "El nombre del marcador no puede estar vacío.": "The bookmark name cannot be empty.",
    "El nombre del marcador no puede superar 120 caracteres.": "The bookmark name cannot exceed 120 characters.",
    "No se encontró el tomo al que pertenece el marcador.": "The volume associated with this bookmark could not be found.",
    "No se encontró el marcador que intentas modificar.": "The bookmark you are trying to update could not be found.",
    "No se encontró el marcador que intentas eliminar.": "The bookmark you are trying to delete could not be found.",
    "No se encontró el manga que intentas eliminar.": "The manga you are trying to delete could not be found.",
    "No se pudo convertir la página PDF ": "Could not render PDF page ",
    "No se pudo abrir el contenido de la página ": "Could not open page content ",
    "No se pudo interpretar la página ": "Could not decode page ",
    "No se pudo convertir la página ": "Could not convert page ",
    "No se pudo cargar": "Could not load",
    "Archivo corrupto": "Corrupt file",
    "Error de memoria": "Out of memory",
    "formato no válido.": "unsupported format.",
    "error de base de datos:": "database error:",
})


_EN.update({
    "El PDF está protegido con contraseña.": "The PDF is password-protected.",
    "Este PDF está protegido con contraseña.": "This PDF is password-protected.",
    "Formato no compatible.\n\nFormatos admitidos: CBZ, CBR y PDF.":
        "Unsupported format.\n\nSupported formats: CBZ, CBR, and PDF.",
    "Formato de imagen no compatible.": "Unsupported image format.",
    "El archivo no contiene páginas compatibles.": "The file contains no supported pages.",
    "El archivo parece estar dañado.": "The file appears to be corrupted.",
    "El identificador del manga no es válido.": "The manga ID is invalid.",
    "El identificador del tomo no es válido.": "The volume ID is invalid.",
    "El identificador del marcador no es válido.": "The bookmark ID is invalid.",
})

_PARTS.update({
    "No se encontró el archivo:\n": "File not found:\n",
    "No se encontró el archivo: ": "File not found: ",
    "Página PDF fuera de rango: ": "PDF page index out of range: ",
    "Formato no compatible: ": "Unsupported format: ",
    "Archivo no reconocido en el respaldo: ": "Unrecognized file in backup: ",
    "La carpeta de portadas es un enlace simbólico: ": "The covers folder is a symbolic link: ",
    "Falta una portada utilizada por la biblioteca: ": "A cover used by the library is missing: ",
    "El respaldo contiene un archivo dañado: ": "The backup contains a damaged file: ",
    "No se pudo interpretar la página ": "Could not decode page ",
    "No se pudo convertir la página PDF ": "Could not render PDF page ",
    "No se pudo abrir el contenido de la página ": "Could not open page content ",
    "No se pudo convertir la página ": "Could not convert page ",
    "Este PDF está protegido con contraseña.": "This PDF is password-protected.",
    "El PDF está protegido con contraseña.": "The PDF is password-protected.",
    "Formato de imagen no compatible.": "Unsupported image format.",
})


# Final language polish and coverage fixes (v12).
# Keep these overrides at the end so they take precedence over older entries.
_EN.update({
    # Language preference (kept in the General settings category).
    "Idioma de la interfaz": "Interface Language",
    "Selecciona el idioma de los menús, botones y mensajes de la aplicación.":
        "Choose the language used for the app's menus, buttons, and messages.",
    # Language names are intentionally displayed in their native form.
    "Español": "Spanish",
    "English": "English",

    # Clearer, more natural English labels and descriptions.
    "Tu biblioteca, tu ritmo, tu forma de leer.":
        "Your library. Your pace. Your way to read.",
    "Ajuste de página": "Page Scaling",
    "Controla el tamaño de las páginas en el lector.":
        "Choose how pages are scaled in the reader.",
    "Ajustar a pantalla": "Fit to Window",
    "Ajustar al ancho": "Fit to Width",
    "Tamaño original": "Original Size",
    "Utilizar toda la ventana": "Hide Reader Panels",
    "Oculta la barra superior y la barra lateral al abrir un tomo.":
        "Hide the top and side panels while reading a volume.",
    "Mayor rendimiento": "Performance Mode",
    "Mayor velocidad (menos detalle)": "Fast (Lower Quality)",
    "Alta calidad (más lento)": "Higher Quality (Slower)",
    "NO COVER  ＋": "NO COVER  ＋",

    # Dynamic and previously untranslated interface messages.
    "Hay páginas con errores de lectura; puedes continuar y volver a intentarlo.":
        "Some pages could not be read. You can continue reading and try again later.",
    "No se pudo decodificar la imagen.": "Could not decode the image.",
    "No volver a mostrar esta ventana": "Don't show this window again",
    "Sin asignar": "Not set",
    "No especificado": "Not specified",
    "Sin asignar": "Not set",
    "El respaldo no contiene todas las portadas referenciadas:":
        "The backup is missing one or more referenced covers:",
    "Falló la restauración y también hubo problemas al recuperar los datos anteriores:":
        "The restore failed, and additional errors occurred while recovering the previous data:",
    "ESTA ES UNA BETA. La aplicación está en constante mejora. Si encuentran algún problema, me encargaré de resolverlo y de agregar más opciones a The Manga Reader. ¡AGRADEZCO SU PACIENCIA!":
        "THIS IS A BETA. The application is under continuous development. If you encounter any issues, I will work to resolve them and add more features to The Manga Reader. THANK YOU FOR YOUR PATIENCE!",
    "THIS IS A BETA. The application is constantly improving. If you encounter any problems, I will fix them and add more options to The Manga Reader. I APPRECIATE YOUR PATIENCE!":
        "THIS IS A BETA. The application is under continuous development. If you encounter any issues, I will work to resolve them and add more features to The Manga Reader. THANK YOU FOR YOUR PATIENCE!",
    "The Manga Reader es una aplicación de biblioteca y lectura diseñada para ofrecerte una experiencia de lectura más fluida, minimalista y personalizable. Es un proyecto independiente desarrollado por una sola persona. Agradecería mucho tu apoyo para que esta aplicación alcance su objetivo. Con el tiempo llegarán nuevas opciones, temas, pestañas, ajustes y muchas otras mejoras. ¡Mantente al tanto de las próximas actualizaciones!":
        "The Manga Reader is a manga library and reading app designed to provide a smooth, minimalist, and customizable reading experience. It is an independent project developed by one person. Your support means a lot and helps this project grow. More features, themes, tabs, settings, and other improvements will be added over time. Stay tuned for future updates!",
})

_PARTS.update({
    ": formato no válido.": ": unsupported format.",
    ": error de base de datos:": ": database error:",
    ". Se conservó una copia local en la configuración.":
        ". A local copy was saved in the app settings.",
    "siguiente página": "next page",
    "página anterior": "previous page",
    "Falló la restauración y también hubo problemas ":
        "The restore failed, and additional errors occurred ",
    "al recuperar los datos anteriores:\n":
        "while recovering the previous data:\n",
    "% completado. Puedes escribir otro número y pulsar Intro para ir directamente. En doble página, el salto se alinea al inicio del par.":
        "% complete. Enter another number and press Enter to jump directly to it. In double-page mode, jumps are aligned to the start of the spread.",
    "Sin asignar": "Not set",
    "Hay páginas con errores de lectura; puedes continuar y volver a intentarlo.":
        "Some pages could not be read. You can continue reading and try again later.",
    " completado. Puedes escribir otro número y pulsar Intro para ir directamente. En doble página, el salto se alinea al inicio del par.":
        " complete. You can enter another number and press Enter to jump directly to it. In double-page mode, jumps are aligned to the start of the spread.",
    " completado. Puedes escribir otro número y pulsar Intro para ir directamente.":
        " complete. You can enter another number and press Enter to jump directly to it.",
})


def current_language() -> str:
    return _LANGUAGE


def translate_text(value: Any, language: str | None = None) -> Any:
    """Translate application-owned text while leaving user content untouched."""
    if not isinstance(value, str):
        return value
    language = (language or _LANGUAGE).lower()
    if language not in ("en", "english"):
        return value

    exact = _EN.get(value)
    if exact is not None:
        return exact

    text = value

    # The update prompt includes a release tag between two fixed phrases.
    update_prompt = re.fullmatch(
        r"Hay una nueva versión disponible: ([^\r\n]+)\n\n"
        r"¿Quieres abrir la página de descarga en GitHub\?",
        text
    )
    if update_prompt:
        return (
            f"A new version is available: {update_prompt.group(1)}\n\n"
            "Would you like to open the GitHub download page?"
        )

    # Dynamic error prefixes retain the path, file name, or backend detail
    # exactly as supplied; only the application's Spanish wording is changed.
    dynamic_prefixes = (
        ("No se encontró el archivo:\n", "File not found:\n"),
        ("No se encontró el archivo: ", "File not found: "),
        ("Página PDF fuera de rango: ", "PDF page index out of range: "),
        ("Formato no compatible: ", "Unsupported format: "),
        ("Archivo no reconocido en el respaldo: ", "Unrecognized file in backup: "),
        ("La carpeta de portadas es un enlace simbólico: ", "The covers folder is a symbolic link: "),
        ("Falta una portada utilizada por la biblioteca: ", "A cover used by the library is missing: "),
        ("El respaldo contiene un archivo dañado: ", "The backup contains a damaged file: "),
        ("Hay una nueva versión disponible: ", "A new version is available: "),
        ("Versión instalada: ", "Installed version: "),
        ("Versión disponible: ", "Available version: "),
        ("La etiqueta de versión publicada no es compatible: ", "The published version tag is not supported: "),
        ("No se pudo comprobar si hay actualizaciones: ", "Could not check for updates: "),
        ("El respaldo no contiene todas las portadas referenciadas: ", "The backup is missing one or more referenced covers: "),
    )
    for source_prefix, target_prefix in dynamic_prefixes:
        if text.startswith(source_prefix):
            return target_prefix + text[len(source_prefix):]

    # Import diagnostics often append a file name and error category without
    # a surrounding dialog heading. Translate only the known suffixes.
    if text.endswith(": formato no válido."):
        return text[:-len(": formato no válido.")] + ": unsupported format."
    if ": error de base de datos:" in text:
        return text.replace(": error de base de datos:", ": database error:", 1)

    invalid_id = re.fullmatch(
        r"El (identificador del manga|identificador del tomo|identificador del marcador) no es válido\.",
        text
    )
    if invalid_id:
        translated_id = {
            "identificador del manga": "manga ID",
            "identificador del tomo": "volume ID",
            "identificador del marcador": "bookmark ID",
        }[invalid_id.group(1)]
        return f"The {translated_id} is invalid."

    # Dynamic labels with predictable structure. Translate only the
    # application-owned wording and preserve user-provided names and paths.
    if text.startswith("Nombre del marcador para la página "):
        return "Bookmark name for page " + text[len("Nombre del marcador para la página "):]
    if text.startswith("Progreso guardado: página "):
        return "Progress saved: page " + text[len("Progreso guardado: página "):]

    page_spread = re.match(
        r"^Páginas\s+(\d+)\s*([–-])\s*(\d+)\s+de\s+(\d+)(.*)$",
        text
    )
    if page_spread:
        first, separator, last, total, suffix = page_spread.groups()
        # Keep translating the suffix below (completion text and tooltips may
        # contain additional interface-owned Spanish wording).
        text = f"Pages {first}{separator}{last} of {total}{suffix}"

    single_page = re.match(r"^Página\s+(\d+)\s+de\s+(\d+)(.*)$", text)
    if single_page:
        page_number, total, suffix = single_page.groups()
        text = f"Page {page_number} of {total}{suffix}"

    # The volume summary is generated by the application and has a stable
    # numeric-only shape; do not change arbitrary manga titles or filenames.
    volume_summary = re.fullmatch(r"(\d+)\s+tomos?\s+registrados", text, re.IGNORECASE)
    if volume_summary:
        count = int(volume_summary.group(1))
        noun = "volume" if count == 1 else "volumes"
        return f"{count} registered {noun}"

    manga_count = re.fullmatch(r"(\d+)\s+mangas?", text, re.IGNORECASE)
    if manga_count:
        return f"{manga_count.group(1)} manga"

    # Metadata labels may include user-entered author/artist/publisher names.
    # Translate the label and a known fallback only; leave custom values intact.
    metadata_prefixes = {
        "Autor: ": "Author: ",
        "Ilustrador: ": "Illustrator: ",
        "Editorial: ": "Publisher: ",
    }
    for source_prefix, target_prefix in metadata_prefixes.items():
        if text.startswith(source_prefix):
            source_value = text[len(source_prefix):]
            return target_prefix + _EN.get(source_value, source_value)

    if text.startswith("Cargando "):
        text = text.replace("Cargando ", "Loading ", 1)
        text = re.sub(r"\bde\b", "of", text)
        text = re.sub(r"\bmangas\b", "manga", text)
        return text
    if text.startswith("Páginas "):
        text = "Pages " + text[len("Páginas "):]
    elif text.startswith("Página "):
        text = "Page " + text[len("Página "):]
    if text.startswith("Tomo "):
        text = "Volume " + text[len("Tomo "):]
    if text.startswith("¿Quieres eliminar el marcador «"):
        text = "Do you want to delete the bookmark “" + text[len("¿Quieres eliminar el marcador «"):]
        text = text.replace("»", "”")
    elif text.startswith("¿Quieres eliminar «"):
        text = "Do you want to delete “" + text[len("¿Quieres eliminar «"):]
        text = text.replace("»", "”")

    delete_volumes_match = re.search(
        r"También se eliminarán sus (\d+) tomos registrados\.", text
    )
    if delete_volumes_match:
        replacement = (
            f"Its {delete_volumes_match.group(1)} registered volumes "
            "will also be deleted."
        )
        text = text[:delete_volumes_match.start()] + replacement + text[delete_volumes_match.end():]

    # Protect the user-provided name inside delete confirmations. The rest of
    # the message can be translated without changing a manga/bookmark title.
    protected_head = ""
    if text.startswith("Do you want to delete ") and "“" in text:
        quote_start = text.find("“")
        quote_end = text.find("”", quote_start + 1)
        if quote_end >= 0:
            protected_head = text[:quote_end + 1]
            text = text[quote_end + 1:]

    # Only run substring replacements on composed interface messages. This
    # prevents words such as "tomo" or "manga" from changing user titles.
    structured = (
        "\n" in text
        or text.startswith((
            "Do you want to delete ", "¿Quieres", "No se pudo ",
            "No se pudieron ", "Error al ", "Estado:", "Tomos (",
            "＋ Cargar siguientes", "Atajos configurados:",
            "Carpeta de datos:", "Base de datos:",
            "Carpeta general de respaldos:", "Atajos configurados:",
        ))
        or "Haz clic y pulsa la combinación deseada." in text
        or "marcador(es)" in text
        or "manga(s)" in text
        or "tomos  ·  Quedan" in text
        or " · " in text
    )
    if structured:
        for source, target in sorted(_PARTS.items(), key=lambda item: len(item[0]), reverse=True):
            if source in text:
                text = text.replace(source, target)

    # Normalize plural counters without touching arbitrary titles/descriptions.
    if structured:
        text = re.sub(r"\b(\d+)\s+mangas\b", r"\1 manga", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(\d+)\s+tomos\b", r"\1 volumes", text, flags=re.IGNORECASE)
        text = re.sub(r"\b(\d+)\s+tomo\b", r"\1 volume", text, flags=re.IGNORECASE)
    return protected_head + text


def _remember(widget, property_name: str, source: str) -> None:
    try:
        widget.setProperty(property_name, source)
    except (RuntimeError, TypeError):
        pass


def _patch_text_method(cls, method_name: str, property_name: str) -> None:
    key = (cls, method_name)
    if key in _ORIGINALS:
        return
    original = getattr(cls, method_name)
    _ORIGINALS[key] = original

    def wrapped(self, text, *args, **kwargs):
        source = text if isinstance(text, str) else None
        if source is not None:
            _remember(self, property_name, source)
            text = translate_text(source)
        return original(self, text, *args, **kwargs)

    setattr(cls, method_name, wrapped)


def _patch_constructor(cls, property_name: str) -> None:
    key = (cls, "__init__")
    if key in _ORIGINALS:
        return
    original = cls.__init__
    _ORIGINALS[key] = original

    def wrapped(self, *args, **kwargs):
        source = args[0] if args and isinstance(args[0], str) else None
        if source is not None:
            args = (translate_text(source),) + args[1:]
        original(self, *args, **kwargs)
        if source is not None:
            _remember(self, property_name, source)

    cls.__init__ = wrapped


def _patch_combo_box() -> None:
    for method_name in ("addItem", "insertItem"):
        key = (QComboBox, method_name)
        if key in _ORIGINALS:
            continue
        original = getattr(QComboBox, method_name)
        _ORIGINALS[key] = original

        def make_wrapper(original_method, method):
            def wrapped(self, *args, **kwargs):
                if method == "addItem":
                    if args and isinstance(args[0], str):
                        source = args[0]
                        result = original_method(self, translate_text(source), *args[1:], **kwargs)
                        self.setItemData(self.count() - 1, source, _SOURCE_ROLE)
                        return result
                else:
                    if len(args) >= 2 and isinstance(args[1], str):
                        index, source = args[0], args[1]
                        result = original_method(self, index, translate_text(source), *args[2:], **kwargs)
                        self.setItemData(index, source, _SOURCE_ROLE)
                        return result
                return original_method(self, *args, **kwargs)
            return wrapped

        setattr(QComboBox, method_name, make_wrapper(original, method_name))

    key = (QComboBox, "addItems")
    if key not in _ORIGINALS:
        original = QComboBox.addItems
        _ORIGINALS[key] = original

        def add_items(self, texts):
            sources = list(texts)
            result = original(self, [translate_text(text) for text in sources])
            start = self.count() - len(sources)
            for offset, source in enumerate(sources):
                if isinstance(source, str):
                    self.setItemData(start + offset, source, _SOURCE_ROLE)
            return result
        QComboBox.addItems = add_items

    key = (QComboBox, "setItemText")
    if key not in _ORIGINALS:
        original = QComboBox.setItemText
        _ORIGINALS[key] = original

        def set_item_text(self, index, text):
            if isinstance(text, str):
                self.setItemData(index, text, _SOURCE_ROLE)
                text = translate_text(text)
            return original(self, index, text)
        QComboBox.setItemText = set_item_text


def _patch_action_and_menu() -> None:
    _patch_text_method(QMenu, "setTitle", "_tmr_i18n_title")
    _patch_text_method(QAction, "setText", "_tmr_i18n_text")
    _patch_text_method(QAction, "setToolTip", "_tmr_i18n_tooltip")

    key = (QMenu, "addAction")
    if key not in _ORIGINALS:
        original_add_action = QMenu.addAction
        _ORIGINALS[key] = original_add_action

        def add_action(self, *args, **kwargs):
            if args and isinstance(args[0], str):
                source = args[0]
                action = original_add_action(
                    self, translate_text(source), *args[1:], **kwargs
                )
                _remember(action, "_tmr_i18n_text", source)
                return action
            return original_add_action(self, *args, **kwargs)
        QMenu.addAction = add_action

    key = (QMenu, "addMenu")
    if key not in _ORIGINALS:
        original_add_menu = QMenu.addMenu
        _ORIGINALS[key] = original_add_menu

        def add_menu(self, *args, **kwargs):
            if args and isinstance(args[0], str):
                source = args[0]
                menu = original_add_menu(
                    self, translate_text(source), *args[1:], **kwargs
                )
                _remember(menu, "_tmr_i18n_title", source)
                return menu
            return original_add_menu(self, *args, **kwargs)
        QMenu.addMenu = add_menu


def _patch_tab_widget() -> None:
    key = (QTabWidget, "setTabText")
    if key not in _ORIGINALS:
        original = QTabWidget.setTabText
        _ORIGINALS[key] = original

        def set_tab_text(self, index, text):
            if isinstance(text, str):
                sources = dict(self.property("_tmr_i18n_tabs") or {})
                sources[int(index)] = text
                self.setProperty("_tmr_i18n_tabs", sources)
                text = translate_text(text)
            return original(self, index, text)

        QTabWidget.setTabText = set_tab_text

    for method_name in ("addTab", "insertTab"):
        key = (QTabWidget, method_name)
        if key in _ORIGINALS:
            continue
        original = getattr(QTabWidget, method_name)
        _ORIGINALS[key] = original

        def make_tab_adder(original_method, method):
            def wrapped(self, *args, **kwargs):
                args = list(args)
                text_index = 1 if method == "addTab" else 2
                if len(args) > text_index and isinstance(args[text_index], str):
                    source = args[text_index]
                    args[text_index] = translate_text(source)
                    result = original_method(self, *args, **kwargs)
                    index = result if method == "addTab" else args[0]
                    sources = dict(self.property("_tmr_i18n_tabs") or {})
                    sources[int(index)] = source
                    self.setProperty("_tmr_i18n_tabs", sources)
                    return result
                return original_method(self, *args, **kwargs)
            return wrapped

        setattr(QTabWidget, method_name, make_tab_adder(original, method_name))


def _patch_static_dialogs() -> None:
    for name in ("information", "warning", "critical", "question"):
        key = (QMessageBox, name)
        if key in _ORIGINALS:
            continue
        original = getattr(QMessageBox, name)
        _ORIGINALS[key] = original

        def make_message_wrapper(original_method):
            def wrapped(parent, title, text, *args, **kwargs):
                translated_args = [
                    translate_text(item) if isinstance(item, str) else item
                    for item in args
                ]
                translated_kwargs = {
                    key: (translate_text(item) if isinstance(item, str) else item)
                    for key, item in kwargs.items()
                }
                return original_method(
                    parent,
                    translate_text(title),
                    translate_text(text),
                    *translated_args,
                    **translated_kwargs
                )
            return staticmethod(wrapped)

        setattr(QMessageBox, name, make_message_wrapper(original))

    for name in ("getOpenFileName", "getOpenFileNames", "getSaveFileName", "getExistingDirectory"):
        key = (QFileDialog, name)
        if key in _ORIGINALS:
            continue
        original = getattr(QFileDialog, name)
        _ORIGINALS[key] = original

        def make_file_dialog_wrapper(original_method, method_name):
            def wrapped(*args, **kwargs):
                args = list(args)
                # QFileDialog static signatures: parent, caption, directory, filter.
                if len(args) > 1:
                    args[1] = translate_text(args[1])
                if len(args) > 3 and isinstance(args[3], str):
                    args[3] = translate_text(args[3])
                return original_method(*args, **kwargs)
            return staticmethod(wrapped)

        setattr(QFileDialog, name, make_file_dialog_wrapper(original, name))

    for name in ("getText", "getItem", "getInt", "getDouble"):
        key = (QInputDialog, name)
        if key in _ORIGINALS:
            continue
        original = getattr(QInputDialog, name)

        def make_input_wrapper(original_method, method_name):
            def wrapped(*args, **kwargs):
                args = list(args)
                if len(args) > 1:
                    args[1] = translate_text(args[1])
                if len(args) > 2 and isinstance(args[2], str):
                    args[2] = translate_text(args[2])
                if method_name == "getItem" and len(args) > 3 and isinstance(args[3], (list, tuple)):
                    args[3] = [translate_text(item) for item in args[3]]
                return original_method(*args, **kwargs)
            return staticmethod(wrapped)

        setattr(QInputDialog, name, make_input_wrapper(original, name))


def install_language_support(app: QApplication, language: str = "es") -> None:
    """Install text translation hooks once, before building the main window."""
    global _INSTALLED
    if not _INSTALLED:
        _patch_constructor(QLabel, "_tmr_i18n_text")
        _patch_constructor(QPushButton, "_tmr_i18n_text")
        _patch_constructor(QCheckBox, "_tmr_i18n_text")
        _patch_constructor(QRadioButton, "_tmr_i18n_text")
        _patch_constructor(QGroupBox, "_tmr_i18n_title")
        _patch_constructor(QMenu, "_tmr_i18n_title")
        _patch_constructor(QAction, "_tmr_i18n_text")

        _patch_text_method(QWidget, "setWindowTitle", "_tmr_i18n_window_title")
        _patch_text_method(QWidget, "setToolTip", "_tmr_i18n_tooltip")
        _patch_text_method(QWidget, "setStatusTip", "_tmr_i18n_status_tip")
        _patch_text_method(QWidget, "setWhatsThis", "_tmr_i18n_whats_this")
        _patch_text_method(QLabel, "setText", "_tmr_i18n_text")
        _patch_text_method(QPushButton, "setText", "_tmr_i18n_text")
        _patch_text_method(QCheckBox, "setText", "_tmr_i18n_text")
        _patch_text_method(QRadioButton, "setText", "_tmr_i18n_text")
        _patch_text_method(QGroupBox, "setTitle", "_tmr_i18n_title")
        _patch_text_method(QLineEdit, "setPlaceholderText", "_tmr_i18n_placeholder")
        _patch_text_method(QTextEdit, "setPlaceholderText", "_tmr_i18n_placeholder")
        _patch_text_method(QPlainTextEdit, "setPlaceholderText", "_tmr_i18n_placeholder")
        _patch_text_method(QMessageBox, "setText", "_tmr_i18n_text")
        _patch_text_method(QMessageBox, "setInformativeText", "_tmr_i18n_informative")
        _patch_text_method(QMessageBox, "setDetailedText", "_tmr_i18n_detailed")
        _patch_text_method(QProgressDialog, "setLabelText", "_tmr_i18n_label")
        _patch_text_method(QToolButton, "setText", "_tmr_i18n_text")
        _patch_text_method(QProgressBar, "setFormat", "_tmr_i18n_format")
        _patch_combo_box()
        _patch_tab_widget()
        _patch_action_and_menu()
        _patch_static_dialogs()
        _INSTALLED = True

    set_language(language, retranslate=False)


def retranslate_widgets(app: QApplication | None = None) -> None:
    app = app or QApplication.instance()
    if app is None:
        return

    method_map = {
        "_tmr_i18n_text": ((QLabel, "setText"), (QPushButton, "setText"), (QCheckBox, "setText"), (QRadioButton, "setText"), (QToolButton, "setText"), (QMessageBox, "setText")),
        "_tmr_i18n_window_title": ((QWidget, "setWindowTitle"),),
        "_tmr_i18n_tooltip": ((QWidget, "setToolTip"), (QAction, "setToolTip")),
        "_tmr_i18n_status_tip": ((QWidget, "setStatusTip"),),
        "_tmr_i18n_whats_this": ((QWidget, "setWhatsThis"),),
        "_tmr_i18n_placeholder": ((QLineEdit, "setPlaceholderText"), (QTextEdit, "setPlaceholderText"), (QPlainTextEdit, "setPlaceholderText")),
        "_tmr_i18n_title": ((QGroupBox, "setTitle"), (QMenu, "setTitle")),
        "_tmr_i18n_informative": ((QMessageBox, "setInformativeText"),),
        "_tmr_i18n_detailed": ((QMessageBox, "setDetailedText"),),
        "_tmr_i18n_label": ((QProgressDialog, "setLabelText"),),
        "_tmr_i18n_format": ((QProgressBar, "setFormat"),),
    }

    for widget in app.allWidgets():
        try:
            for prop, methods in method_map.items():
                source = widget.property(prop)
                if source is None:
                    continue
                for cls, method_name in methods:
                    if isinstance(widget, cls):
                        original = _ORIGINALS.get((cls, method_name))
                        if original is not None:
                            original(widget, translate_text(str(source)))
                            break

            if isinstance(widget, QComboBox):
                original = _ORIGINALS.get((QComboBox, "setItemText"))
                if original is not None:
                    for index in range(widget.count()):
                        source = widget.itemData(index, _SOURCE_ROLE)
                        if isinstance(source, str):
                            original(widget, index, translate_text(source))

            if isinstance(widget, QTabWidget):
                original = _ORIGINALS.get((QTabWidget, "setTabText"))
                sources = widget.property("_tmr_i18n_tabs") or {}
                if original is not None:
                    for index, source in sources.items():
                        if index < widget.count():
                            original(widget, index, translate_text(source))

            for action in widget.actions():
                source = action.property("_tmr_i18n_text")
                if isinstance(source, str):
                    original = _ORIGINALS.get((QAction, "setText"))
                    if original is not None:
                        original(action, translate_text(source))
                tooltip = action.property("_tmr_i18n_tooltip")
                if isinstance(tooltip, str):
                    original = _ORIGINALS.get((QAction, "setToolTip"))
                    if original is not None:
                        original(action, translate_text(tooltip))
        except RuntimeError:
            continue


def set_language(language: str, retranslate: bool = True) -> None:
    global _LANGUAGE
    normalized = str(language or "es").strip().lower()
    _LANGUAGE = "en" if normalized in ("en", "english") else "es"
    if retranslate:
        retranslate_widgets()
