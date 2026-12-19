; The Manga Reader - instalador oficial para Windows.
; Solo instala/desinstala archivos del programa.
; La biblioteca y los respaldos del usuario se conservan en %LOCALAPPDATA%\TheMangaReader.

Unicode true
RequestExecutionLevel user
SetCompressor /SOLID zlib

!include "MUI2.nsh"
!include "LogicLib.nsh"

!define APP_NAME "The Manga Reader"
!ifndef APP_VERSION
!define APP_VERSION "0.2.0"
!endif
!define APP_EXE "TheMangaReader.exe"
!define REG_APP_KEY "Software\TheMangaReader"
!define REG_UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\TheMangaReader"
!define PROJECT_URL "https://github.com/L1ghtB0ss/The-Manga-Reader"
!define RELEASES_URL "https://github.com/L1ghtB0ss/The-Manga-Reader/releases"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "installer_output\TheMangaReader_Setup_v${APP_VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\The Manga Reader"
InstallDirRegKey HKCU "${REG_APP_KEY}" "InstallDir"

; Mantener el registro de archivos expandido oculto por defecto.
; El usuario avanzado todavía puede abrir los detalles desde el asistente.
ShowInstDetails hide
ShowUninstDetails hide

; Apariencia Modern UI 2.
!define MUI_ABORTWARNING
!define MUI_UNABORTWARNING
!define MUI_BGCOLOR "F7FAF8"
!define MUI_TEXTCOLOR "17251D"
!define MUI_ICON "assets\branding\TheMangaReader.ico"
!define MUI_UNICON "assets\branding\TheMangaReader.ico"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_BITMAP "assets\branding\NSIS_Header.bmp"
!define MUI_HEADERIMAGE_UNBITMAP "assets\branding\NSIS_Header.bmp"
!define MUI_WELCOMEFINISHPAGE_BITMAP "assets\branding\NSIS_Welcome.bmp"
!define MUI_INSTFILESPAGE_PROGRESSBAR "colored"
!define MUI_INSTALLCOLORS "00A86B 10241B"
!define MUI_BRANDINGTEXT "The Manga Reader | Setup"

; Selector de idioma y preferencia guardada para el desinstalador.
!define MUI_LANGDLL_ALLLANGUAGES
!define MUI_LANGDLL_REGISTRY_ROOT "HKCU"
!define MUI_LANGDLL_REGISTRY_KEY "${REG_APP_KEY}"
!define MUI_LANGDLL_REGISTRY_VALUENAME "InstallerLanguage"
!define MUI_LANGDLL_WINDOWTITLE "The Manga Reader Setup"
!define MUI_LANGDLL_INFO "Select the language for the installer / Selecciona el idioma del instalador:"

; Textos bilingues de las paginas.
LangString WELCOME_TITLE 1034 "Bienvenido a The Manga Reader"
LangString WELCOME_TITLE 1033 "Welcome to The Manga Reader"
LangString WELCOME_TEXT 1034 "Este asistente instalara The Manga Reader ${APP_VERSION} en tu equipo.$\r$\n$\r$\nPodras elegir la carpeta de instalacion y crear un acceso directo en el escritorio.$\r$\n$\r$\nTu biblioteca, portadas y respaldos se guardan por separado y no se eliminaran al desinstalar el programa."
LangString WELCOME_TEXT 1033 "This wizard will install The Manga Reader ${APP_VERSION} on your computer.$\r$\n$\r$\nYou can choose the installation folder and create a desktop shortcut.$\r$\n$\r$\nYour library, covers and backups are stored separately and will not be removed when the application is uninstalled."

LangString DIRECTORY_TEXT 1034 "Elige donde deseas instalar The Manga Reader."
LangString DIRECTORY_TEXT 1033 "Choose where you would like to install The Manga Reader."
LangString COMPONENTS_TEXT 1034 "Selecciona las opciones adicionales que deseas instalar. La aplicacion es obligatoria."
LangString COMPONENTS_TEXT 1033 "Select the additional options you want. The application itself is required."

LangString MAIN_SECTION 1034 "The Manga Reader (obligatorio)"
LangString MAIN_SECTION 1033 "The Manga Reader (required)"
LangString DESKTOP_SECTION 1034 "Crear acceso directo en el escritorio"
LangString DESKTOP_SECTION 1033 "Create a desktop shortcut"
LangString DESC_MAIN 1034 "Instala la aplicacion y sus componentes necesarios."
LangString DESC_MAIN 1033 "Installs the application and its required components."
LangString DESC_DESKTOP 1034 "Agrega un acceso directo al escritorio."
LangString DESC_DESKTOP 1033 "Adds a shortcut to the desktop."

LangString FINISH_TITLE 1034 "Instalacion completada"
LangString FINISH_TITLE 1033 "Installation complete"
LangString FINISH_TEXT 1034 "The Manga Reader se instalo correctamente.$\r$\n$\r$\nPuedes abrirlo desde el menu Inicio o desde el acceso directo que hayas creado."
LangString FINISH_TEXT 1033 "The Manga Reader was installed successfully.$\r$\n$\r$\nYou can launch it from the Start menu or from the shortcut you created."
LangString FINISH_RUN_TEXT 1034 "Iniciar The Manga Reader"
LangString FINISH_RUN_TEXT 1033 "Launch The Manga Reader"
LangString FINISH_README_TEXT 1034 "Abrir la guia de usuario"
LangString FINISH_README_TEXT 1033 "Open the user guide"
LangString FINISH_LINK_TEXT 1034 "Visitar el proyecto y consultar actualizaciones"
LangString FINISH_LINK_TEXT 1033 "Visit the project and check for updates"

LangString UNINSTALL_TOP 1034 "Se eliminara la aplicacion de esta carpeta. Tu biblioteca, portadas y respaldos personales se conservaran."
LangString UNINSTALL_TOP 1033 "The application will be removed from this folder. Your personal library, covers and backups will be kept."
LangString UNINSTALL_MESSAGE 1034 "The Manga Reader se ha desinstalado.$\r$\n$\r$\nTu biblioteca, portadas y respaldos se conservaron en:$\r$\n$LOCALAPPDATA\TheMangaReader"
LangString UNINSTALL_MESSAGE 1033 "The Manga Reader has been uninstalled.$\r$\n$\r$\nYour library, covers and backups were kept in:$\r$\n$LOCALAPPDATA\TheMangaReader"
LangString SHORTCUT_APP 1034 "The Manga Reader"
LangString SHORTCUT_APP 1033 "The Manga Reader"
LangString SHORTCUT_UNINSTALL 1034 "Desinstalar The Manga Reader"
LangString SHORTCUT_UNINSTALL 1033 "Uninstall The Manga Reader"

!define MUI_WELCOMEPAGE_TITLE "$(WELCOME_TITLE)"
!define MUI_WELCOMEPAGE_TEXT "$(WELCOME_TEXT)"
!define MUI_DIRECTORYPAGE_TEXT_TOP "$(DIRECTORY_TEXT)"
!define MUI_COMPONENTSPAGE_TEXT_TOP "$(COMPONENTS_TEXT)"
!define MUI_FINISHPAGE_TITLE "$(FINISH_TITLE)"
!define MUI_FINISHPAGE_TEXT "$(FINISH_TEXT)"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "$(FINISH_RUN_TEXT)"
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR\LEEME.txt"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "$(FINISH_README_TEXT)"
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!define MUI_FINISHPAGE_LINK "$(FINISH_LINK_TEXT)"
!define MUI_FINISHPAGE_LINK_LOCATION "${RELEASES_URL}"
!define MUI_UNCONFIRMPAGE_TEXT_TOP "$(UNINSTALL_TOP)"

; Version metadata shown in Windows Explorer and in Installed Apps.
VIProductVersion "${APP_VERSION}.0"
VIAddVersionKey /LANG=1034 "CompanyName" "The Manga Reader contributors"
VIAddVersionKey /LANG=1034 "FileDescription" "Instalador de The Manga Reader"
VIAddVersionKey /LANG=1034 "FileVersion" "${APP_VERSION}.0"
VIAddVersionKey /LANG=1034 "InternalName" "TheMangaReaderSetup"
VIAddVersionKey /LANG=1034 "OriginalFilename" "TheMangaReader_Setup_v${APP_VERSION}.exe"
VIAddVersionKey /LANG=1034 "ProductName" "The Manga Reader"
VIAddVersionKey /LANG=1034 "ProductVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=1034 "LegalCopyright" "The Manga Reader contributors"
VIAddVersionKey /LANG=1033 "CompanyName" "The Manga Reader contributors"
VIAddVersionKey /LANG=1033 "FileDescription" "The Manga Reader installer"
VIAddVersionKey /LANG=1033 "FileVersion" "${APP_VERSION}.0"
VIAddVersionKey /LANG=1033 "InternalName" "TheMangaReaderSetup"
VIAddVersionKey /LANG=1033 "OriginalFilename" "TheMangaReader_Setup_v${APP_VERSION}.exe"
VIAddVersionKey /LANG=1033 "ProductName" "The Manga Reader"
VIAddVersionKey /LANG=1033 "ProductVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=1033 "LegalCopyright" "The Manga Reader contributors"

; Pages.
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "Spanish"
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_RESERVEFILE_LANGDLL

Function .onInit
    !insertmacro MUI_LANGDLL_DISPLAY
FunctionEnd

Function un.onInit
    !insertmacro MUI_UNGETLANGUAGE
FunctionEnd

; Instalacion principal.
Section "$(MAIN_SECTION)" SEC_MAIN
    SectionIn RO
    SetShellVarContext current
    SetOutPath "$INSTDIR"
    File /r "dist\TheMangaReader\*.*"

    WriteUninstaller "$INSTDIR\Uninstall.exe"

    WriteRegStr HKCU "${REG_APP_KEY}" "InstallDir" "$INSTDIR"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "DisplayName" "${APP_NAME}"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "DisplayVersion" "${APP_VERSION}"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "Publisher" "The Manga Reader contributors"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "URLInfoAbout" "${PROJECT_URL}"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "HelpLink" "${PROJECT_URL}"
    WriteRegDWORD HKCU "${REG_UNINSTALL_KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${REG_UNINSTALL_KEY}" "NoRepair" 1

    CreateDirectory "$SMPROGRAMS\The Manga Reader"
    CreateShortcut "$SMPROGRAMS\The Manga Reader\$(SHORTCUT_APP).lnk" "$INSTDIR\${APP_EXE}"
    CreateShortcut "$SMPROGRAMS\The Manga Reader\$(SHORTCUT_UNINSTALL).lnk" "$INSTDIR\Uninstall.exe"
SectionEnd

Section /o "$(DESKTOP_SECTION)" SEC_DESKTOP
    SetShellVarContext current
    CreateShortcut "$DESKTOP\The Manga Reader.lnk" "$INSTDIR\${APP_EXE}"
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_MAIN} $(DESC_MAIN)
    !insertmacro MUI_DESCRIPTION_TEXT ${SEC_DESKTOP} $(DESC_DESKTOP)
!insertmacro MUI_FUNCTION_DESCRIPTION_END

; Desinstalacion: solo elimina el programa y sus accesos directos.
Section "Uninstall"
    SetShellVarContext current

    Delete "$DESKTOP\The Manga Reader.lnk"
    Delete "$SMPROGRAMS\The Manga Reader\$(SHORTCUT_APP).lnk"
    Delete "$SMPROGRAMS\The Manga Reader\$(SHORTCUT_UNINSTALL).lnk"
    RMDir "$SMPROGRAMS\The Manga Reader"

    DeleteRegKey HKCU "${REG_UNINSTALL_KEY}"
    DeleteRegKey HKCU "${REG_APP_KEY}"

    ; No tocar $LOCALAPPDATA\TheMangaReader: contiene datos personales.
    RMDir /r "$INSTDIR"

    MessageBox MB_OK|MB_ICONINFORMATION $(UNINSTALL_MESSAGE)
SectionEnd
