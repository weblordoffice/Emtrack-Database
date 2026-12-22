param(
    [string]$SaPassword = "EmTrackDev@2026",
    [string]$InstanceName = "SQLEXPRESS",
    [string]$DbName = "EmTrackDB_Dev",
    [string]$MediaDir = (Join-Path $env:TEMP "EmTrackSQL2022Setup\media"),
    [string]$ExtractDir = (Join-Path $env:TEMP "EmTrackSQL2022Setup\extracted")
)

$ErrorActionPreference = "Stop"
$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host "[Elevation] Opening Administrator PowerShell window..." -ForegroundColor Yellow
    $argList = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -SaPassword `"$SaPassword`" -InstanceName `"$InstanceName`" -DbName `"$DbName`" -MediaDir `"$MediaDir`" -ExtractDir `"$ExtractDir`""
    Start-Process powershell.exe -Verb RunAs -ArgumentList $argList -Wait
    exit $LASTEXITCODE
}

Set-Location $RepoDir
$LogFile = Join-Path $RepoDir "setup_local_sql.log"
try { Start-Transcript -Path $LogFile -Force | Out-Null } catch {}

try {
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host " EmTrack Local Dev SQL Server 2022 Express Setup & DB Clone " -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan

    $svcName = if ($InstanceName -eq "MSSQLSERVER") { "MSSQLSERVER" } else { "MSSQL`$$InstanceName" }
    $svc = Get-Service -Name $svcName -ErrorAction SilentlyContinue

    if (-not $svc) {
        New-Item -ItemType Directory -Force -Path $MediaDir, $ExtractDir | Out-Null
        $coreExe = Join-Path $MediaDir "SQLEXPR_x64_ENU.exe"
        if (-not (Test-Path $coreExe) -or (Get-Item $coreExe).Length -lt 250000000) {
            Write-Host "[1/4] Downloading SQL Server 2022 Express (279 MB)..."
            curl.exe -L -o $coreExe "https://download.microsoft.com/download/3/8/d/38de7036-2433-4207-8eae-06e247e17b25/SQLEXPR_x64_ENU.exe"
            if (-not (Test-Path $coreExe) -or (Get-Item $coreExe).Length -lt 250000000) {
                throw "Download failed for SQLEXPR_x64_ENU.exe."
            }
        } else {
            Write-Host "[1/4] Using already-downloaded SQLEXPR_x64_ENU.exe." -ForegroundColor Green
        }

        $setupExe = Join-Path $ExtractDir "SETUP.EXE"
        if (-not (Test-Path $setupExe)) {
            Write-Host "[2/4] Extracting SQL Server 2022 Express installer..."
            $exProc = Start-Process -FilePath $coreExe -ArgumentList "/Q", "/X:$ExtractDir" -Wait -PassThru
            if ($exProc.ExitCode -ne 0 -or -not (Test-Path $setupExe)) {
                throw "Failed to extract installer (ExitCode=$($exProc.ExitCode))."
            }
        }

        Write-Host "[3/4] Installing SQL Server 2022 Express ($InstanceName) with Mixed Mode & TCP/IP (2-4 mins)..."
        $setupArgs = @(
            "/Q",
            "/IACCEPTSQLSERVERLICENSETERMS",
            "/ACTION=Install",
            "/FEATURES=SQLENGINE",
            "/INSTANCENAME=$InstanceName",
            "/SECURITYMODE=SQL",
            "/SAPWD=`"$SaPassword`"",
            "/TCPENABLED=1",
            "/NPENABLED=1",
            "/SQLSVCACCOUNT=`"NT AUTHORITY\SYSTEM`"",
            "/SQLSYSADMINACCOUNTS=`"BUILTIN\Administrators`""
        )
        $inProc = Start-Process -FilePath $setupExe -ArgumentList $setupArgs -Wait -PassThru
        if ($inProc.ExitCode -ne 0 -and $inProc.ExitCode -ne 3010) {
            throw "SQL Server Express install failed with exit code $($inProc.ExitCode). Check C:\Program Files\Microsoft SQL Server\160\Setup Bootstrap\Log"
        }
        Write-Host "      SQL Server 2022 Express installed cleanly!" -ForegroundColor Green
    } else {
        Write-Host "[1-3] SQL Server service '$svcName' is already installed ($($svc.Status))." -ForegroundColor Green
    }

    Write-Host "[4/4] Configuring static TCP/IP port 1433 & Mixed Mode authentication..."
    $instKey = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL" -ErrorAction SilentlyContinue).$InstanceName
    if ($instKey) {
        $sqlReg = "HKLM:\SOFTWARE\Microsoft\Microsoft SQL Server\$instKey\MSSQLServer"
        if (Test-Path $sqlReg) {
            Set-ItemProperty -Path $sqlReg -Name "LoginMode" -Value 2
        }
        $tcpKey = "$sqlReg\SuperSocketNetLib\Tcp"
        if (Test-Path $tcpKey) {
            Set-ItemProperty -Path $tcpKey -Name "Enabled" -Value 1
        }
        $ipAllKey = "$tcpKey\IPAll"
        if (Test-Path $ipAllKey) {
            Set-ItemProperty -Path $ipAllKey -Name "TcpDynamicPorts" -Value ""
            Set-ItemProperty -Path $ipAllKey -Name "TcpPort" -Value "1433"
        }
    }

    Restart-Service -Name $svcName -Force
    Start-Sleep -Seconds 3

    $py = Join-Path $RepoDir "venv311\Scripts\python.exe"
    if (Test-Path $py) {
        Write-Host ""
        Write-Host "[Clone] Cloning EmTrackDB_Staging schema + lookups into local '$DbName'..." -ForegroundColor Cyan
        & $py (Join-Path $RepoDir "clone_dev_db.py") --dst-server "localhost,1433" --dst-user "sa" --dst-pwd $SaPassword --dst-db $DbName
    } else {
        Write-Warning "venv311 not found; run .\run.bat once or run clone_dev_db.py manually."
    }

    Write-Host ""
    Write-Host "ALL DONE!" -ForegroundColor Green
    Write-Host "  SSMS / App Server : localhost,1433"
    Write-Host "  Database Name     : $DbName"
    Write-Host "  Username          : sa"
    Write-Host "  Password          : $SaPassword"
} catch {
    Write-Host ""
    Write-Host "ERROR: $_" -ForegroundColor Red
} finally {
    try { Stop-Transcript | Out-Null } catch {}
    Read-Host "Press Enter to close..."
}
