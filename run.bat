@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (python -m venv .venv) else (py -3 -m venv .venv)
    if errorlevel 1 exit /b 1
)
set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
if /i "%~1"=="setup" (
    "%PYTHON_EXE%" -m pip install -r requirements-dev.txt
    exit /b
)
if /i "%~1"=="worker" (
    if /i "%~2"=="--once" (
        "%PYTHON_EXE%" -m src.worker --once
    ) else (
        "%PYTHON_EXE%" -m src.worker
    )
    exit /b
)
if /i "%~1"=="samples" (
    "%PYTHON_EXE%" -m src.demo
    exit /b
)
if /i "%~1"=="test" (
    "%PYTHON_EXE%" -m coverage erase
    if errorlevel 1 exit /b 1
    "%PYTHON_EXE%" -m coverage run -m pytest -q
    if errorlevel 1 exit /b 1
    "%PYTHON_EXE%" -m coverage combine
    if errorlevel 1 exit /b 1
    "%PYTHON_EXE%" -m coverage report -m
    exit /b
)
"%PYTHON_EXE%" -m flask --app src.app run
