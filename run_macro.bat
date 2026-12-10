@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [SETUP] Creating virtual environment .venv and installing dependencies...
    python -c "import sys; sys.exit(0)" >nul 2>&1
    if not errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -c "import sys; sys.exit(0)" >nul 2>&1
        if not errorlevel 1 (
            py -3 -m venv .venv
        ) else if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
            "%LOCALAPPDATA%\Python\bin\python.exe" -m venv .venv
        ) else (
            echo [ERROR] Python 3.10+ not found. Install Python and try again.
            pause
            exit /b 1
        )
    )
    if errorlevel 1 (
        echo [ERROR] Failed to create .venv.
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies from requirements.txt.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" macro.py %*
if errorlevel 1 (
    echo.
    echo Program exited with an error.
    pause
)
