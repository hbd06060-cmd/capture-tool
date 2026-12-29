; 캡처도구 설치 파일의 껍데기.
; 하는 일: 내용물을 임시 폴더에 풀고, 화면(setup.pyw)을 띄우고, 끝나면 치운다.
; 제거.exe 도 여기서 만들어 둔다. (setup.pyw 가 설치 폴더에 넣는다)
Unicode true
ManifestDPIAware true
ManifestSupportedOS all
RequestExecutionLevel user
!ifdef FAST
SetCompressor /FINAL zlib
!else
SetCompressor /SOLID /FINAL lzma
!endif
SetCompressorDictSize 32

Name "캡처도구"
OutFile "${OUT}"
Icon "${ICON}"
UninstallIcon "${ICON}"
Caption "캡처도구 설치"
UninstallCaption "캡처도구 제거"
SilentInstall silent
SilentUnInstall silent

LoadLanguageFile "${NSISDIR}\Contrib\Language files\Korean.nlf"
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1042 "ProductName" "캡처도구"
VIAddVersionKey /LANG=1042 "FileDescription" "캡처도구 설치"
VIAddVersionKey /LANG=1042 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1042 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1042 "LegalCopyright" "캡처도구"

!include LogicLib.nsh
!include x64.nsh
!include StrFunc.nsh
${Using:StrFunc} UnStrStr

!define UNINST "Software\Microsoft\Windows\CurrentVersion\Uninstall\CaptureTool"
!define RUN "Software\Microsoft\Windows\CurrentVersion\Run"

Function HideSplash       ; 보통은 setup.pyw 가 먼저 거둔다
  System::Call 'kernel32::OpenEventW(i 2, i 0, w "Local\CaptureToolSetupReady") p .r1'
  ${If} $1 P<> 0
    System::Call 'kernel32::SetEvent(p r1)'
    System::Call 'kernel32::CloseHandle(p r1)'
    Sleep 200               ; 그림 파일이 풀려야 임시 폴더가 지워진다
  ${EndIf}
FunctionEnd

Section
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "64비트 윈도우에서만 쓸 수 있습니다."
    SetErrorLevel 2
    Quit
  ${EndIf}
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "${SPLASH}\splash.exe"
  File "${SPLASH}\splash.png"
  Exec '"$PLUGINSDIR\splash.exe"'
  SetOutPath "$PLUGINSDIR\p"
  File /r "${PAYLOAD}\*"
  WriteUninstaller "$PLUGINSDIR\p\제거.exe"
  ${If} ${Errors}
    Call HideSplash
    MessageBox MB_ICONSTOP "설치 파일을 풀지 못했습니다. 저장 공간이 모자라거나 백신이 막고 있을 수 있습니다."
    SetErrorLevel 2
    Quit
  ${EndIf}
  ExecWait '"$PLUGINSDIR\p\runtime\pythonw.exe" -B -X utf8 "$PLUGINSDIR\p\setup\setup.pyw"' $0
  SetOutPath "$TEMP"
  Call HideSplash
  ${If} $0 != 0
    MessageBox MB_ICONSTOP "설치 프로그램이 도중에 멈췄습니다. (코드 $0)$\n$\n자세한 내용은 아래 파일에 있습니다.$\n$TEMP\캡처도구_설치기록.txt"
    SetErrorLevel 2
  ${EndIf}
SectionEnd

Section "Uninstall"
  ; 엉뚱한 폴더를 지우지 않도록, 캡처도구가 맞는지부터 본다
  ${IfNot} ${FileExists} "$INSTDIR\app\main.pyw"
    MessageBox MB_ICONSTOP "이 폴더에서 캡처도구를 찾지 못했습니다.$\n$INSTDIR" /SD IDOK
    Quit
  ${EndIf}
  MessageBox MB_OKCANCEL|MB_ICONQUESTION "캡처도구를 제거할까요?$\n$\n저장한 캡처 그림은 지우지 않습니다." /SD IDOK IDOK +2
  Quit
  StrCpy $2 "keep"
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "설정과 최근 캡처 기록도 함께 지울까요?$\n$\n[아니요]를 누르면 남겨 두어, 나중에 다시 설치할 때 이어서 쓸 수 있습니다." /SD IDNO IDNO +2
  StrCpy $2 "wipe"

  SetOutPath "$TEMP"
  ExecWait '"$INSTDIR\runtime\pythonw.exe" "$INSTDIR\app\main.pyw" --quit' $0
  Sleep 1200
  ClearErrors
  Delete "$INSTDIR\캡처도구.exe"
  ${If} ${Errors}
    MessageBox MB_ICONSTOP "캡처도구가 아직 켜져 있어 제거하지 못했습니다.$\n시계 옆 아이콘을 오른쪽 클릭해 [종료]를 누른 뒤 다시 해 주세요." /SD IDOK
    Quit
  ${EndIf}
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\자료\업데이트"
  RMDir /r "$INSTDIR\자료\끌어놓기"
  Delete "$INSTDIR\버전정보.json"
  Delete "$INSTDIR\사용설명서.html"
  Delete "$INSTDIR\먼저 읽어보세요.txt"
  Delete "$INSTDIR\제거.exe"
  ${If} $2 == "wipe"
    RMDir /r "$INSTDIR\자료\임시보관"
    Delete "$INSTDIR\자료\최근기록.json"
    Delete "$INSTDIR\자료\실행기록.txt"
    Delete "$INSTDIR\자료\업데이트토큰.txt"
    Delete "$INSTDIR\설정.json"
    Delete "$INSTDIR\오류기록.txt"
  ${EndIf}
  RMDir "$INSTDIR\자료"      ; 비었을 때만 지워진다
  RMDir "$INSTDIR"

  Delete "$SMPROGRAMS\캡처도구.lnk"
  Delete "$DESKTOP\캡처도구.lnk"
  ReadRegStr $0 HKCU "${RUN}" "캡처도구"
  ${UnStrStr} $1 "$0" "$INSTDIR\"
  ${If} $1 != ""
    DeleteRegValue HKCU "${RUN}" "캡처도구"
  ${EndIf}
  DeleteRegKey HKCU "${UNINST}"
  MessageBox MB_ICONINFORMATION "캡처도구를 제거했습니다." /SD IDOK
SectionEnd
