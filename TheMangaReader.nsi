; Instalador por usuario de The Manga Reader.
; No requiere elevacion y NUNCA elimina la biblioteca del usuario.

Unicode true
RequestExecutionLevel user
SetShellVarContext current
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

Name "${APP_NAME} ${APP_VERSION}"
OutFile "installer_output\TheMangaReader_Setup_v${APP_VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\The Manga Reader"
InstallDirRegKey HKCU "${REG_APP_KEY}" "InstallDir"

ShowInstDetails show
ShowUninstDetails show

!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Iniciar The Manga Reader"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "Spanish"

VIProductVersion "${APP_VERSION}.0"
VIAddVersionKey /LANG=1034 "ProductName" "The Manga Reader"
VIAddVersionKey /LANG=1034 "ProductVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=1034 "FileDescription" "Instalador de The Manga Reader"
VIAddVersionKey /LANG=1034 "LegalCopyright" "The Manga Reader contributors"

Section "The Manga Reader (requerido)" SEC_MAIN
    SectionIn RO
    SetOutPath "$INSTDIR"
    File /r "dist\TheMangaReader\*.*"

    WriteUninstaller "$INSTDIR\Uninstall.exe"

    WriteRegStr HKCU "${REG_APP_KEY}" "InstallDir" "$INSTDIR"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "DisplayName" "${APP_NAME}"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "DisplayVersion" "${APP_VERSION}"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "Publisher" "The Manga Reader"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegStr HKCU "${REG_UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
    WriteRegDWORD HKCU "${REG_UNINSTALL_KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${REG_UNINSTALL_KEY}" "NoRepair" 1

    CreateDirectory "$SMPROGRAMS\The Manga Reader"
    CreateShortcut "$SMPROGRAMS\The Manga Reader\The Manga Reader.lnk" "$INSTDIR\${APP_EXE}"
    CreateShortcut "$SMPROGRAMS\The Manga Reader\Desinstalar The Manga Reader.lnk" "$INSTDIR\Uninstall.exe"
SectionEnd

Section /o "Crear acceso directo en el escritorio" SEC_DESKTOP
    CreateShortcut "$DESKTOP\The Manga Reader.lnk" "$INSTDIR\${APP_EXE}"
SectionEnd

Section "Uninstall"
    Delete "$DESKTOP\The Manga Reader.lnk"
    Delete "$SMPROGRAMS\The Manga Reader\The Manga Reader.lnk"
    Delete "$SMPROGRAMS\The Manga Reader\Desinstalar The Manga Reader.lnk"
    RMDir "$SMPROGRAMS\The Manga Reader"

    DeleteRegKey HKCU "${REG_UNINSTALL_KEY}"
    DeleteRegKey HKCU "${REG_APP_KEY}"

    ; Solo se elimina la carpeta del programa. Los datos del usuario se dejan intactos:
    ; %LOCALAPPDATA%\TheMangaReader (library.db, covers y backups).
    RMDir /r "$INSTDIR"

    MessageBox MB_OK|MB_ICONINFORMATION "The Manga Reader se ha desinstalado.$\r$\n$\r$\nLa biblioteca, portadas y respaldos se conservaron en:$\r$\n$LOCALAPPDATA\TheMangaReader"
SectionEnd
