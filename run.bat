@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

if not exist "venv311\Scripts\python.exe" (
    set "PY_EXE="

    for /f "delims=" %%I in ('py -3.11 -c "import sys; print(sys.executable)" 2^>nul') do set "PY_EXE=%%I"

    if not defined PY_EXE if exist "%LocalAppData%\Programs\Python\Python311\python.exe" (
        set "PY_EXE=%LocalAppData%\Programs\Python\Python311\python.exe"
    )
    if not defined PY_EXE if exist "%ProgramFiles%\Python311\python.exe" (
        set "PY_EXE=%ProgramFiles%\Python311\python.exe"
    )

    if not defined PY_EXE (
        echo [Setup] Python 3.11 ^(64-bit^) not found. Installing automatically...
        where winget >nul 2>&1
        if not errorlevel 1 (
            winget install -e --id Python.Python.3.11 --architecture x64 --silent --accept-package-agreements --accept-source-agreements
        )

        if exist "%LocalAppData%\Programs\Python\Python311\python.exe" (
            set "PY_EXE=%LocalAppData%\Programs\Python\Python311\python.exe"
        ) else if exist "%ProgramFiles%\Python311\python.exe" (
            set "PY_EXE=%ProgramFiles%\Python311\python.exe"
        ) else (
            echo [Setup] Downloading official Python 3.11.9 ^(64-bit^) installer...
            powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe' -OutFile '%TEMP%\python-3.11.9-amd64.exe'"
            if exist "%TEMP%\python-3.11.9-amd64.exe" (
                echo [Setup] Running silent Python 3.11.9 installation...
                "%TEMP%\python-3.11.9-amd64.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_pip=1 Include_tcltk=1 Include_test=0
                del /q "%TEMP%\python-3.11.9-amd64.exe" >nul 2>&1
            )
            if exist "%LocalAppData%\Programs\Python\Python311\python.exe" (
                set "PY_EXE=%LocalAppData%\Programs\Python\Python311\python.exe"
            )
        )
    )

    if not defined PY_EXE (
        echo [ERROR] Could not auto-install Python 3.11 ^(64-bit^).
        echo Please install Python 3.11 ^(64-bit^) manually from https://www.python.org/downloads/release/python-3119/
        pause
        exit /b 1
    )

    echo [Setup] Creating Python virtual environment using "!PY_EXE!"...
    "!PY_EXE!" -m venv venv311
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )

    echo [Setup] Upgrading pip and installing dependencies...
    "venv311\Scripts\python.exe" -m pip install --upgrade pip
    "venv311\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies.
        rmdir /s /q venv311
        pause
        exit /b 1
    )
)

if /i "%~1"=="merge" (
    echo [Run] Starting EmTrackMerger...
    "venv311\Scripts\python.exe" EmTrackMerger.py
) else (
    echo [Run] Starting Database Manager GUI...
    "venv311\Scripts\python.exe" DatabaseManager.py
)

if errorlevel 1 (
    echo [ERROR] Application exited with an error.
    pause
)
