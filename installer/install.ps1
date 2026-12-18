# Bộ cài Veo Tool cho Windows (chạy qua CAI_DAT.bat).
# - Tự cài Python 3.12 nếu máy chưa có (không cần quyền Admin)
# - Chép tool vào %LOCALAPPDATA%\VeoTool\app, cài thư viện 1 lần
# - Tạo biểu tượng "Veo Tool" ngoài Desktop và trong Start Menu
# Cài đặt / key / hồ sơ Chrome nằm ở %APPDATA%\VeoTool và KHÔNG bị xóa khi cài lại hay gỡ.
param([switch]$Uninstall, [switch]$NoLaunch)

$ErrorActionPreference = 'Continue'   # lỗi được kiểm tra từng bước bên dưới
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$Base = Join-Path $env:LOCALAPPDATA 'VeoTool'
$App = Join-Path $Base 'app'
$Src = Split-Path -Parent $PSScriptRoot
$Desktop = [Environment]::GetFolderPath('Desktop')
$Programs = [Environment]::GetFolderPath('Programs')
$LnkDesktop = Join-Path $Desktop 'Veo Tool.lnk'
$LnkMenu = Join-Path $Programs 'Veo Tool.lnk'
$LnkUninstall = Join-Path $Programs 'Gỡ cài đặt Veo Tool.lnk'
$PyVersionUrl = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe'

function Say($msg, $color = 'White') { Write-Host $msg -ForegroundColor $color }
function Step($msg) { Write-Host ''; Write-Host "==> $msg" -ForegroundColor Cyan }

function Fail($msg) {
    Write-Host ''
    Write-Host "LỖI: $msg" -ForegroundColor Red
    Write-Host 'Chụp màn hình cửa sổ này gửi lại để được hỗ trợ.' -ForegroundColor Yellow
    exit 1
}

if ($Uninstall) {
    Step 'Gỡ cài đặt Veo Tool'
    Set-Location $env:TEMP
    Get-Process pythonw, python -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and $_.Path.StartsWith($App, [StringComparison]::OrdinalIgnoreCase) } |
        Stop-Process -Force -ErrorAction SilentlyContinue
    foreach ($l in @($LnkDesktop, $LnkMenu, $LnkUninstall)) { Remove-Item $l -Force -ErrorAction SilentlyContinue }
    if (Test-Path $App) { Remove-Item $App -Recurse -Force -ErrorAction SilentlyContinue }
    Say 'Đã gỡ Veo Tool. Cài đặt và key vẫn giữ ở %APPDATA%\VeoTool (xóa tay nếu muốn).' Green
    exit 0
}

# ---------- 1. Tìm hoặc cài Python ----------
function Test-Py($exe, [string[]]$pre) {
    try {
        if ($exe -like '*WindowsApps*') { return $null }   # bản giả của Microsoft Store
        $out = & $exe @pre -c "import sys;print('%d.%d'%sys.version_info[:2]);print(sys.executable)" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
        $ver = [version]($out[0].Trim())
        $path = $out[1].Trim()
        if ($path -like '*WindowsApps*') { return $null }
        if ($ver.Major -eq 3 -and $ver.Minor -ge 11 -and $ver.Minor -le 13) { return $path }   # thư viện cần Python 3.11+
    } catch {}
    return $null
}

function Find-Python {
    $known = @('3.12', '3.13', '3.11')
    foreach ($v in $known) {
        $p = Join-Path $env:LOCALAPPDATA ("Programs\Python\Python" + $v.Replace('.', '') + '\python.exe')
        if (Test-Path $p) { $r = Test-Py $p @(); if ($r) { return $r } }
    }
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in $known) { $r = Test-Py 'py' @("-$v"); if ($r) { return $r } }
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $r = Test-Py $cmd.Source @(); if ($r) { return $r } }
    return $null
}

Step 'Kiểm tra Python'
$Py = Find-Python
if (-not $Py) {
    Say 'Máy chưa có Python phù hợp. Đang tự cài Python 3.12 (2-5 phút, không cần làm gì)...' Yellow
    $installed = $false
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        try {
            winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Host
            $Py = Find-Python
            if ($Py) { $installed = $true }
        } catch {}
    }
    if (-not $installed) {
        $exe = Join-Path $env:TEMP 'python-3.12-setup.exe'
        Say "Đang tải Python từ python.org..."
        try { Invoke-WebRequest -Uri $PyVersionUrl -OutFile $exe -UseBasicParsing }
        catch { Fail "Không tải được Python ($($_.Exception.Message)). Kiểm tra mạng, hoặc tự cài Python 3.12 ở https://www.python.org/downloads/ rồi chạy lại CAI_DAT.bat." }
        Say 'Đang cài Python...'
        $p = Start-Process -FilePath $exe -ArgumentList '/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_launcher=1', 'Include_test=0', 'Shortcuts=0' -Wait -PassThru
        Remove-Item $exe -Force -ErrorAction SilentlyContinue
        $Py = Find-Python
        if (-not $Py) { Fail "Cài Python chưa được (mã $($p.ExitCode)). Hãy tự cài Python 3.12 ở https://www.python.org/downloads/ (tick 'Add python.exe to PATH') rồi chạy lại CAI_DAT.bat." }
    }
}
Say "Dùng Python: $Py" Green

# ---------- 2. Chép tool ----------
Step "Chép tool vào $App"
Get-Process pythonw, python -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith($App, [StringComparison]::OrdinalIgnoreCase) } |
    ForEach-Object { Say 'Đang đóng Veo Tool đang mở...' Yellow; Stop-Process $_ -Force -ErrorAction SilentlyContinue }
try { New-Item -ItemType Directory -Force -Path $App -ErrorAction Stop | Out-Null } catch { Fail "Không tạo được thư mục $App" }
$srcFull = (Resolve-Path $Src).Path.TrimEnd('\')
$appFull = (Resolve-Path $App).Path.TrimEnd('\')
if ($srcFull -ieq $appFull) {
    Say 'Đang chạy từ thư mục đã cài, bỏ qua bước chép.'
} else {
    $skip = @('.venv', 'venv', '_update_backup', '__pycache__', '.git', 'dist', 'build', 'releases')
    Get-ChildItem -LiteralPath $Src -Force | Where-Object { $skip -notcontains $_.Name } | ForEach-Object {
        $dst = Join-Path $App $_.Name
        try {
            if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Recurse -Force -ErrorAction Stop }
            Copy-Item -LiteralPath $_.FullName -Destination $dst -Recurse -Force -ErrorAction Stop
        } catch { Fail "Không chép được $($_.Exception.Message). Đóng Veo Tool (nếu đang mở) rồi chạy lại." }
    }
}
if (-not (Test-Path (Join-Path $App 'main.py'))) { Fail 'Không thấy main.py. Hãy giải nén HẾT file zip rồi mới bấm CAI_DAT.bat.' }

# ---------- 3. Môi trường + thư viện ----------
Step 'Cài thư viện (lần đầu 2-5 phút)'
$Venv = Join-Path $App '.venv'
$VPy = Join-Path $Venv 'Scripts\python.exe'
$VPyw = Join-Path $Venv 'Scripts\pythonw.exe'
$ok = $false
if (Test-Path $VPy) {
    # .venv cũ tạo bằng Python 3.10 trở xuống thì tạo lại (thư viện mới cần 3.11+)
    & $VPy -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $ok = $true } else { Say 'Môi trường cũ dùng Python quá cũ, tạo lại...' Yellow }
}
if (-not $ok) {
    if (Test-Path $Venv) { Remove-Item $Venv -Recurse -Force -ErrorAction SilentlyContinue }
    & $Py -m venv $Venv
    if ($LASTEXITCODE -ne 0) { Fail 'Không tạo được môi trường Python (.venv).' }
}
& $VPy -m pip install --disable-pip-version-check -q --upgrade pip
& $VPy -m pip install --disable-pip-version-check -r (Join-Path $App 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Fail 'Cài thư viện lỗi. Kiểm tra mạng rồi chạy lại CAI_DAT.bat.' }
& $VPy -c "import PySide6, requests, google.genai" 2>$null
if ($LASTEXITCODE -ne 0) { Fail 'Thư viện chưa cài đủ. Chạy lại CAI_DAT.bat.' }

# ---------- 4. Biểu tượng ----------
Step 'Tạo biểu tượng Veo Tool (Desktop + Start Menu)'
$Icon = Join-Path $App 'veo_tool\icon.ico'
try { $sh = New-Object -ComObject WScript.Shell } catch { Fail 'Không tạo được biểu tượng (WScript.Shell bị chặn).' }
function New-Lnk($path, $target, $argsText, $desc) {
    $l = $sh.CreateShortcut($path)
    $l.TargetPath = $target
    $l.Arguments = $argsText
    $l.WorkingDirectory = $App
    if (Test-Path $Icon) { $l.IconLocation = $Icon }
    $l.Description = $desc
    $l.Save()
}
$MainArg = '"' + (Join-Path $App 'main.py') + '"'
New-Lnk $LnkDesktop $VPyw $MainArg 'Veo Tool'
New-Lnk $LnkMenu $VPyw $MainArg 'Veo Tool'
$Un = Join-Path $App 'installer\GO_CAI_DAT.bat'
if (Test-Path $Un) { New-Lnk $LnkUninstall $Un '' 'Gỡ cài đặt Veo Tool' }

Write-Host ''
Say '============================================' Green
Say ' CÀI XONG! Lần sau chỉ cần bấm đúp biểu tượng' Green
Say ' "Veo Tool" ngoài màn hình Desktop.' Green
Say ' Có bản sửa lỗi: bấm nút ⬆ CẬP NHẬT trong tool.' Green
Say '============================================' Green
if (-not $NoLaunch) { Start-Process -FilePath $VPyw -ArgumentList $MainArg -WorkingDirectory $App }
exit 0
