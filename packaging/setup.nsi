Unicode true
!ifdef X64
Target amd64-unicode
!endif
!include MUI2.nsh
!include FileFunc.nsh
!include x64.nsh
Name "${NAME}"
OutFile "${OUT}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\${ID}"
SetCompressor /SOLID lzma
SetCompressorDictSize 32
BrandingText "${NAME} ${VER}"
VIProductVersion "${VER}.0"
VIAddVersionKey /LANG=1042 "ProductName" "${NAME}"
VIAddVersionKey /LANG=1042 "FileDescription" "${NAME} 설치"
VIAddVersionKey /LANG=1042 "FileVersion" "${VER}"
VIAddVersionKey /LANG=1042 "ProductVersion" "${VER}"
VIAddVersionKey /LANG=1042 "CompanyName" "${MAKER}"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${ID}"
!define RUNKEY "Software\Microsoft\Windows\CurrentVersion\Run"
!define MUI_ICON "${ICO}"
!define MUI_UNICON "${ICO}"
!define MUI_WELCOMEPAGE_TITLE "${NAME} 설치"
!define MUI_WELCOMEPAGE_TEXT "이 컴퓨터에 ${NAME} 설치를 시작합니다.$\r$\n$\r$\n이미 쓰고 있었다면 새 버전으로 바뀌고, ${WHAT}, 설정은 그대로 남습니다.$\r$\n$\r$\n계속하려면 [다음]을 누르세요."
!define MUI_COMPONENTSPAGE_NODESC
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}.exe"
!define MUI_FINISHPAGE_RUN_TEXT "지금 실행하기"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Korean"

; 켜져 있으면 닫는다. 내용은 바로바로 저장되므로 잃지 않는다. 파이썬으로 돌던 예전 버전도 같이 닫는다.
!macro CloseApp
  nsExec::Exec 'taskkill /F /IM "${EXE}.exe"'
  Pop $0
  IfFileExists "$INSTDIR\venv\*.*" 0 +3
  nsExec::Exec `powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $$_.Name -like 'python*' -and $$_.CommandLine -like '*\${ID}\app.pyw*' } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force }"`
  Pop $0
  Sleep 700
!macroend

!macro RemoveProgram
  RMDir /r "$INSTDIR\lib"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\licenses"
  RMDir /r "$INSTDIR\venv"
  RMDir /r "$INSTDIR\${PKG}"
  Delete "$INSTDIR\app.pyw"
  Delete "$INSTDIR\python312.zip"
  Delete "$INSTDIR\python312.dll"
  Delete "$INSTDIR\python3.dll"
  Delete "$INSTDIR\vcruntime140.dll"
  Delete "$INSTDIR\vcruntime140_1.dll"
  Delete "$INSTDIR\${EXE}.exe"
!macroend

; 사용자가 고른 아이콘이 있으면 바로가기에도 그것을 쓴다
Function FindIcon
  StrCpy $4 "$INSTDIR\${EXE}.exe"
  IfFileExists "$APPDATA\${ID}\icon.ico" 0 +2
  StrCpy $4 "$APPDATA\${ID}\icon.ico"
FunctionEnd

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "64비트 윈도우에서만 쓸 수 있습니다."
    Abort
  ${EndIf}
FunctionEnd

Section "${NAME} (필수)"
  SectionIn RO
  StrCpy $3 0
  again:
  !insertmacro CloseApp
  !insertmacro RemoveProgram
  ; 쓰고 있던 파일은 앱이 완전히 꺼져야 지워진다. 하나라도 남아 있으면 덮어쓰지 않고 기다린다 (최대 약 20초)
  IfFileExists "$INSTDIR\${EXE}.exe" wait
  IfFileExists "$INSTDIR\python312.dll" wait
  IfFileExists "$INSTDIR\lib\*.*" wait
  IfFileExists "$INSTDIR\app\*.*" wait clean
  wait:
  IntOp $3 $3 + 1
  IntCmp $3 25 0 again
    MessageBox MB_ICONSTOP "${NAME} 프로그램이 아직 켜져 있어 설치하지 못했습니다.$\r$\n컴퓨터를 다시 켠 뒤 설치 파일을 한 번 더 실행해주세요."
    Abort
  clean:
  SetOutPath "$INSTDIR"
  ClearErrors
  File /r "${SRC}\*.*"
  IfErrors 0 copied
    MessageBox MB_ICONSTOP "파일을 복사하지 못했습니다. 설치 파일을 한 번 더 실행해주세요."
    Abort
  copied:
  WriteUninstaller "$INSTDIR\uninstall.exe"
  Delete "$SMPROGRAMS\${OLD}.lnk"  ; 이름이 바뀌기 전의 바로가기
  Delete "$DESKTOP\${OLD}.lnk"
  Call FindIcon
  CreateShortcut "$SMPROGRAMS\${NAME}.lnk" "$INSTDIR\${EXE}.exe" "" "$4"
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "${NAME}"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VER}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "${MAKER}"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\${EXE}.exe"
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNKEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNKEY}" "EstimatedSize" ${SIZE}
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
  ; 예전 버전에서 '부팅 때 실행'을 켜뒀으면 새 프로그램으로 바꿔 적는다
  ReadRegStr $0 HKCU "${RUNKEY}" "${RUN}"
  StrCmp $0 "" +2
  WriteRegStr HKCU "${RUNKEY}" "${RUN}" '"$INSTDIR\${EXE}.exe"'
SectionEnd

Section "바탕화면에 바로가기 만들기"
  ; 업데이트일 때는 사용자가 지운 바로가기를 다시 만들지 않는다
  ${GetParameters} $1
  ClearErrors
  ${GetOptions} $1 "/UPDATE" $2
  IfErrors make
  IfFileExists "$DESKTOP\${NAME}.lnk" make done
  make:
  Delete "$DESKTOP\${NAME}.lnk"
  Call FindIcon
  CreateShortcut "$DESKTOP\${NAME}.lnk" "$INSTDIR\${EXE}.exe" "" "$4"
  done:
SectionEnd

Function .onInstSuccess
  ${GetParameters} $1
  ClearErrors
  ${GetOptions} $1 "/UPDATE" $2
  IfErrors +2
  Exec '"$INSTDIR\${EXE}.exe"'
FunctionEnd

Section "Uninstall"
  !insertmacro CloseApp
  !insertmacro RemoveProgram
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${NAME}.lnk"
  Delete "$DESKTOP\${NAME}.lnk"
  DeleteRegValue HKCU "${RUNKEY}" "${RUN}"
  DeleteRegKey HKCU "${UNKEY}"
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "저장된 ${WHAT}, 설정, 연동 키도 지울까요?$\r$\n$\r$\n'아니요'를 누르면 남겨두고, 다시 설치하면 이어서 쓸 수 있습니다." /SD IDNO IDNO +2
  RMDir /r "$APPDATA\${ID}"
SectionEnd
