# NEXORA - Automated Windows Setup and Persistent MySQL Launcher
# Connects to permanent MySQL 8 database `nexora_db` using a secure in-memory password prompt.
# Never writes or logs SQL credentials to disk.

$ErrorActionPreference = "Stop"

$ProjectRoot = $PSScriptRoot
$BackendDir = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "frontend"
$VenvDir = Join-Path $BackendDir ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$RequirementsFile = Join-Path $BackendDir "requirements.txt"
$NodeModulesDir = Join-Path $FrontendDir "node_modules"

$DbHost = "localhost"
$DbPort = "3306"
$DbUser = "root"
$DbName = "nexora_db"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "       NEXORA Retail Management & Intelligence System     " -ForegroundColor Cyan
Write-Host "         Persistent MySQL (nexora_db) Launcher            " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""

function Test-PortListening ($port) {
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $iar = $tcp.BeginConnect("127.0.0.1", $port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(200, $false) -and $tcp.Connected) {
            $tcp.EndConnect($iar); $tcp.Close(); return $true
        }
        $tcp.Close(); return $false
    } catch { return $false }
}

function Find-CompatiblePython {
    foreach ($c in @(@("py", "-3.12"), @("py", "-3.11"), @("py", "-3.10"), @("python", $null), @("python3", $null))) {
        $cmd = $c[0]; $arg = $c[1]
        if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { continue }
        try {
            $argsList = if ($arg) { @($arg, "-c") } else { @("-c") }
            $out = & $cmd @argsList "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $out -match "^3\.(\d+)$" -and [int]$Matches[1] -ge 10) {
                return @{ Cmd = $cmd; Arg = $arg; Version = $out.Trim() }
            }
        } catch {}
    }
    return $null
}

# [1/6] Verify ML assets
Write-Host "[1/6] Verifying ML models and datasets..." -ForegroundColor Yellow
foreach ($rel in @(
    "backend\ml\data\processed\daily_product_demand.csv",
    "backend\ml\models\models_metadata.json",
    "backend\ml\models\demand_model_7d.joblib",
    "backend\ml\models\demand_model_15d.joblib",
    "backend\ml\models\demand_model_30d.joblib",
    "backend\ml\models\demand_model_90d.joblib"
)) {
    if (-not (Test-Path (Join-Path $ProjectRoot $rel))) {
        Write-Host "[ERROR] Missing required ML asset: $rel" -ForegroundColor Red; exit 1
    }
}
Write-Host "      ML assets verified." -ForegroundColor Green

# [2/6] Check MySQL 8 service
Write-Host "[2/6] Checking MySQL 8 service (MySQL80)..." -ForegroundColor Yellow
$mysqlSvc = Get-Service -Name "MySQL80" -ErrorAction SilentlyContinue
if ($null -eq $mysqlSvc) {
    Write-Host "[ERROR] MySQL80 Windows service not found. Install MySQL Server 8.0.16+ first." -ForegroundColor Red; exit 1
}
if ($mysqlSvc.Status -ne "Running") {
    Write-Host "[ERROR] MySQL80 service is $($mysqlSvc.Status). Start it in an Administrator PowerShell:" -ForegroundColor Red
    Write-Host "        Start-Service MySQL80" -ForegroundColor White
    exit 1
}
Write-Host "      MySQL80 is Running." -ForegroundColor Green

# [3/6] Verify Python .venv and Node.js dependencies
Write-Host "[3/6] Checking Python and Node.js environments..." -ForegroundColor Yellow
if (-not (Get-Command "node" -ErrorAction SilentlyContinue) -or -not (Get-Command "npm" -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] Node.js and npm are required. Install Node.js LTS and re-run .\start.ps1." -ForegroundColor Red; exit 1
}
if (-not (Test-Path $VenvPython)) {
    $pyInfo = Find-CompatiblePython
    if ($null -eq $pyInfo) {
        Write-Host "[ERROR] Python 3.10+ is required. Install Python 3.11/3.12 and re-run .\start.ps1." -ForegroundColor Red; exit 1
    }
    Write-Host "      Creating backend\.venv with Python $($pyInfo.Version)..." -ForegroundColor Cyan
    if ($pyInfo.Arg) { & $pyInfo.Cmd $pyInfo.Arg -m venv $VenvDir } else { & $pyInfo.Cmd -m venv $VenvDir }
    & $VenvPython -m pip install --upgrade pip -q
    & $VenvPython -m pip install -r $RequirementsFile
}
if (-not (Test-Path $NodeModulesDir)) {
    Write-Host "      Installing frontend dependencies (npm install)..." -ForegroundColor Cyan
    Push-Location $FrontendDir; try { npm install } finally { Pop-Location }
}
Write-Host "      Backend .venv and frontend node_modules ready." -ForegroundColor Green

# [4/6] Secure MySQL password prompt, database check/creation, and Alembic upgrade
Write-Host "[4/6] Connecting to MySQL database '$DbName'..." -ForegroundColor Yellow
$env:DB_HOST = $DbHost
$env:DB_PORT = $DbPort
$env:DB_USER = $DbUser
$env:DB_NAME = $DbName

$dbOk = $false
$maxAuthAttempts = 3
$attempt = 0

while (-not $dbOk -and $attempt -lt $maxAuthAttempts) {
    $attempt++
    $secPw = Read-Host -AsSecureString "Enter MySQL password for '$DbUser@$DbHost' (hidden)"
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secPw)
    try {
        $env:DB_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
        $secPw.Dispose()
    }

    Push-Location $BackendDir
    try {
        & $VenvPython -m app.cli.ensure_mysql_db
        $rc = $LASTEXITCODE
        if ($rc -eq 0) {
            & $VenvPython -m app.services.setup_service
            if ($LASTEXITCODE -ne 0) {
                Write-Host "[ERROR] Database migration or UCI baseline initialization failed. Inspect error above and resolve before retrying." -ForegroundColor Red
                $env:DB_PASSWORD = $null; Remove-Item Env:\DB_PASSWORD -ErrorAction SilentlyContinue; exit 1
            }
            $dbOk = $true
        } elseif ($rc -eq 10) {
            Write-Host "[WARN] Authentication failed (attempt $attempt of $maxAuthAttempts)." -ForegroundColor Yellow
            if ($attempt -ge $maxAuthAttempts) {
                Write-Host "[ERROR] Maximum authentication attempts reached." -ForegroundColor Red
                $env:DB_PASSWORD = $null; Remove-Item Env:\DB_PASSWORD -ErrorAction SilentlyContinue; exit 1
            }
        } else {
            Write-Host "[ERROR] Database helper failed (exit $rc). Stopping startup." -ForegroundColor Red
            $env:DB_PASSWORD = $null; Remove-Item Env:\DB_PASSWORD -ErrorAction SilentlyContinue; exit 1
        }
    } finally {
        Pop-Location
    }
}

# [5/6] Launch FastAPI Backend and Vite Frontend (tracking only child PIDs)
Write-Host "[5/6] Starting NEXORA services..." -ForegroundColor Yellow
$StartedProcs = @()

try {
    if (Test-PortListening 8000) {
        Write-Host "      [INFO] Port 8000 already listening; reusing running backend." -ForegroundColor Yellow
    } else {
        $beProc = Start-Process -FilePath $VenvPython -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") -WorkingDirectory $BackendDir -PassThru -WindowStyle Minimized
        $StartedProcs += $beProc
    }

    # Clear password from launcher environment immediately after spawning backend
    $env:DB_PASSWORD = $null
    Remove-Item Env:\DB_PASSWORD -ErrorAction SilentlyContinue

    Write-Host "[6/6] Waiting for backend + database readiness (/ready?require_db=true)..." -ForegroundColor Yellow
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/ready?require_db=true" -Method Get -TimeoutSec 2 -ErrorAction Stop
            if ($resp.status -eq "ready") { $ready = $true; break }
        } catch {}
        Start-Sleep -Seconds 1
    }
    if (-not $ready) {
        Write-Host "[ERROR] Backend did not become ready with database 'nexora_db'." -ForegroundColor Red; exit 1
    }

    if (Test-PortListening 5173) {
        Write-Host "      [INFO] Port 5173 already listening; reusing running frontend." -ForegroundColor Yellow
    } else {
        $feProc = Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev", "--", "--host", "127.0.0.1", "--port", "5173") -WorkingDirectory $FrontendDir -PassThru -WindowStyle Minimized
        $StartedProcs += $feProc
    }

    Write-Host ""
    Write-Host "==========================================================" -ForegroundColor Green
    Write-Host "         NEXORA is Running (Database: nexora_db)          " -ForegroundColor Green
    Write-Host "==========================================================" -ForegroundColor Green
    Write-Host "  - Frontend App:   http://localhost:5173" -ForegroundColor Yellow
    Write-Host "  - Backend API:    http://localhost:8000" -ForegroundColor Yellow
    Write-Host "  - Swagger Docs:   http://localhost:8000/docs" -ForegroundColor Yellow
    Write-Host "  - Readiness:      http://localhost:8000/ready?require_db=true" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Press ENTER (or Ctrl+C) to stop only the servers started by this launcher." -ForegroundColor Gray
    Write-Host "Your MySQL database 'nexora_db' and all data will remain preserved." -ForegroundColor Gray
    Read-Host | Out-Null
} finally {
    $env:DB_PASSWORD = $null
    Remove-Item Env:\DB_PASSWORD -ErrorAction SilentlyContinue
    foreach ($p in $StartedProcs) {
        if ($p -and -not $p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
    Write-Host "Stopped NEXORA launcher processes. Database 'nexora_db' preserved." -ForegroundColor Cyan
}
