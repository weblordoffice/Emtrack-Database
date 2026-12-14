@echo off
setlocal
cd /d "%~dp0"

if exist "venv311\Scripts\python.exe" goto :check_web

set "PY_EXE="
for /f "delims=" %%I in ('py -3.11 -c "import sys; print(sys.executable)" 2^>nul') do set "PY_EXE=%%I"
if not defined PY_EXE if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set "PY_EXE=%LocalAppData%\Programs\Python\Python311\python.exe"
if not defined PY_EXE if exist "%ProgramFiles%\Python311\python.exe" set "PY_EXE=%ProgramFiles%\Python311\python.exe"

if not defined PY_EXE (
    echo [ERROR] Python 3.11 ^(64-bit^) not found. Please install Python 3.11 first.
    pause
    exit /b 1
)

echo [Setup] Creating venv311 and installing backend dependencies...
"%PY_EXE%" -m venv venv311
"venv311\Scripts\python.exe" -m pip install --upgrade pip
"venv311\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Dependency installation failed.
    pause
    exit /b 1
)

:check_web
if not exist "emtrack_flutter\build\web\index.html" (
    echo [Build] Building Flutter web bundle...
    where flutter >nul 2>&1
    if errorlevel 1 (
        if exist "C:\src\flutter\bin\flutter.bat" (
            pushd emtrack_flutter
            call "C:\src\flutter\bin\flutter.bat" build web
            popd
        ) else (
            echo [ERROR] Flutter SDK not found and emtrack_flutter\build\web is not built yet.
            pause
            exit /b 1
        )
    ) else (
        pushd emtrack_flutter
        call flutter build web
        popd
    )
)

echo [Run] Starting EmTrack Migration Server at http://localhost:8080 ...
start "" "http://localhost:8080"
"venv311\Scripts\python.exe" -m uvicorn backend_api:app --host 127.0.0.1 --port 8080
