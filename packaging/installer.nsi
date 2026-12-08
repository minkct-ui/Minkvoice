; NSIS: tạo bộ cài MinkVoice-<phiên bản>-Setup.exe (cài cho riêng người dùng, không cần quyền Admin).
; Build trên Linux/Windows:  makensis -INPUTCHARSET UTF8 -DMINKVOICE_VERSION=1.4.0 -DSRC_DIR=<thư mục dist/MinkVoice>
;                                     -DOUT_FILE=<đường dẫn .exe> -DICON=<assets/MinkVoice.ico> -DSIZE_KB=<dung lượng KB> packaging/installer.nsi
; Hoặc dùng packaging/build-installer.sh.
Unicode true
!ifndef MINKVOICE_VERSION
  !define MINKVOICE_VERSION "0.0.0"
!endif
!ifndef SIZE_KB
  !define SIZE_KB 150000
!endif

!define APP "MinkVoice"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP}"

Name "${APP} ${MINKVOICE_VERSION}"
OutFile "${OUT_FILE}"
InstallDir "$LOCALAPPDATA\Programs\${APP}"
InstallDirRegKey HKCU "Software\${APP}" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 32
BrandingText "${APP} ${MINKVOICE_VERSION}"
VIProductVersion "${MINKVOICE_VERSION}.0"
VIAddVersionKey /LANG=1066 "ProductName" "${APP}"
VIAddVersionKey /LANG=1066 "FileDescription" "Bộ cài ${APP}"
VIAddVersionKey /LANG=1066 "FileVersion" "${MINKVOICE_VERSION}"
VIAddVersionKey /LANG=1066 "LegalCopyright" "MinkVoice"

!include MUI2.nsh
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\MinkVoice.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Mở MinkVoice ngay"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Tạo biểu tượng ngoài Desktop"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION CreateDesktopShortcut

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Vietnamese"

Function CreateDesktopShortcut
  CreateShortCut "$DESKTOP\${APP}.lnk" "$INSTDIR\MinkVoice.exe"
FunctionEnd

Section "Install"
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  ; nâng cấp: xoá phần chương trình của bản cũ cho sạch (dữ liệu người dùng nằm ở %LOCALAPPDATA%\MinkVoice nên không bị đụng tới)
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\ffmpeg"
  ; không đưa portable.txt vào bản cài: bản cài lưu dữ liệu ở %LOCALAPPDATA%\MinkVoice
  File /r /x portable.txt "${SRC_DIR}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  CreateShortCut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\MinkVoice.exe"

  WriteRegStr HKCU "Software\${APP}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${MINKVOICE_VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${APP}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\MinkVoice.exe"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" ${SIZE_KB}
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  ; chỉ xoá đúng những gì bộ cài đã đặt (không RMDir /r cả thư mục: người dùng có thể đã chọn thư mục có file khác)
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\ffmpeg"
  Delete "$INSTDIR\MinkVoice.exe"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${APP}.lnk"
  Delete "$DESKTOP\${APP}.lnk"
  DeleteRegKey HKCU "${UNINST_KEY}"
  DeleteRegKey HKCU "Software\${APP}"
  ; dữ liệu người dùng (lịch sử giọng, cài đặt, API key): hỏi trước khi xoá, mặc định giữ lại
  IfSilent keep_data
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Xoá luôn dữ liệu của bạn (lịch sử giọng nói, cài đặt, API key, giọng offline đã tải)?$\n$\nChọn Không để giữ lại, lần sau cài lại vẫn còn nguyên." IDNO keep_data
  RMDir /r "$LOCALAPPDATA\${APP}"
keep_data:
SectionEnd
