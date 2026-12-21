# 만든 설치 파일을 실제 윈도우에 설치해서 켜지는지 확인한다.
$ErrorActionPreference = "Stop"
$app = Get-Content "$PSScriptRoot/app.json" -Raw -Encoding utf8 | ConvertFrom-Json
$setup = (Get-ChildItem "$PSScriptRoot/../dist/*_Setup_*.exe")[0].FullName
$home_ = "$env:LOCALAPPDATA\$($app.id)"
$data = "$env:APPDATA\$($app.id)"
$out = New-Item -ItemType Directory -Force "$PSScriptRoot/../check"

function Install($options) {
    # -Wait는 설치가 끝나고 켜진 앱까지 기다리므로 쓰지 않는다
    $p = Start-Process $setup $options -PassThru
    $null = $p.Handle
    if (-not $p.WaitForExit(120000)) { Shot "stuck"; throw "설치가 2분 안에 끝나지 않았습니다" }
    if ($p.ExitCode -ne 0) { throw "설치 실패: $($p.ExitCode)" }
}
function Shot($name) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $b = [System.Windows.Forms.SystemInformation]::VirtualScreen
    $image = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    [System.Drawing.Graphics]::FromImage($image).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    $image.Save("$out/$name.png")
}
function Alive($name) {
    if (-not (Get-Process $app.exe -ErrorAction SilentlyContinue)) { throw "${name}: 앱이 꺼져 있습니다" }
    if (Test-Path "$data\error.log") { Get-Content "$data\error.log" -Encoding utf8; throw "${name}: 오류 기록이 있습니다" }
}

Install "/S"
$count = (Get-ChildItem $home_ -Recurse -File).Count
$clock = [Diagnostics.Stopwatch]::StartNew()
Start-Process "$home_\$($app.exe).exe"
while ($clock.Elapsed.TotalSeconds -lt 40) {
    $p = Get-Process $app.exe -ErrorAction SilentlyContinue
    if ($p -and $p.MainWindowHandle -ne 0) { break }
    Start-Sleep -Milliseconds 100
}
"창이 뜰 때까지: $([math]::Round($clock.Elapsed.TotalSeconds, 1))초"
Start-Sleep 6
Alive "처음 실행"
Shot "first"

# 켜진 채로 덮어 설치 (자동 업데이트와 같은 방법). 파일이 하나도 빠지지 않고 다시 켜져야 한다
Copy-Item "$PSScriptRoot/../$($app.package)/data/icon.ico" "$data\icon.ico"
Install "/S /UPDATE"
Start-Sleep 10
Alive "업데이트 뒤"
Shot "updated"
function ShortcutIcon {
    $item = (New-Object -ComObject Shell.Application).NameSpace([Environment]::GetFolderPath("Desktop")).ParseName("$($app.name).lnk")
    if (-not $item) { throw "바탕화면 바로가기가 없습니다" }
    $icon = ""
    $null = $item.GetLink.GetIconLocation([ref]$icon)
    $icon
}
if ((ShortcutIcon) -ne "$data\icon.ico") { throw "고른 아이콘이 유지되지 않았습니다: $(ShortcutIcon)" }
$again = (Get-ChildItem $home_ -Recurse -File).Count
if ($again -ne $count) { throw "업데이트 뒤 파일 수가 다릅니다: $count -> $again" }

# 앱의 '기본으로' 단추가 쓰는 스크립트를 그대로 돌려본다
$code = [regex]::Match((Get-Content "$PSScriptRoot/../$($app.package)/ownicon.py" -Raw -Encoding utf8), '(?s)script = """(.*?)"""').Groups[1].Value
$env:APP_NAME = $app.name
$env:APP_ICON = "$home_\$($app.exe).exe"
powershell -NoProfile -EncodedCommand ([Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($code)))
if ((ShortcutIcon) -ne $env:APP_ICON) { throw "바로가기 아이콘을 바꾸지 못했습니다: $(ShortcutIcon)" }

$p = Start-Process "$home_\uninstall.exe" "/S" -PassThru -Wait
Start-Sleep 12
if (Test-Path "$home_\$($app.exe).exe") { throw "지워지지 않았습니다" }
if (-not (Test-Path "$data\*.db")) { throw "저장한 내용까지 지워졌습니다" }
"설치 파일 $count 개, 업데이트와 제거까지 확인했습니다."
