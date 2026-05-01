@echo off
setlocal EnableDelayedExpansion
chcp 65001 > nul

echo ============================================================
echo  AI Buddy — Setup
echo ============================================================
echo.

:: ------------------------------------------------------------
:: 1. Python check
:: ------------------------------------------------------------
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found in PATH.
    echo Install Python 3.10+ from https://python.org and try again.
    pause & exit /b 1
)
for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PY_VER=%%v
echo Found Python %PY_VER%
echo.

:: ------------------------------------------------------------
:: 2. Standard dependencies
:: ------------------------------------------------------------
echo Installing standard dependencies...
pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo ERROR: pip install failed. Check your internet connection.
    pause & exit /b 1
)
echo.

:: ------------------------------------------------------------
:: 3. llama-cpp-python  (pre-built CPU wheel — no compiler needed)
:: ------------------------------------------------------------
echo Installing llama-cpp-python (CPU build)...
pip install llama-cpp-python ^
    --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
if errorlevel 1 (
    echo.
    echo WARN: Pre-built wheel failed. Trying source build (needs C++ tools)...
    pip install llama-cpp-python
    if errorlevel 1 (
        echo ERROR: Could not install llama-cpp-python.
        echo See https://github.com/abetlen/llama-cpp-python for help.
        pause & exit /b 1
    )
)
echo.

:: ------------------------------------------------------------
:: 4. Model download instructions
:: ------------------------------------------------------------
echo ============================================================
echo  Model Setup
echo ============================================================
echo.
echo Download the Qwen 3.5 2B Q4_K_M GGUF model:
echo.
echo   URL  : https://huggingface.co/unsloth/Qwen3.5-2B-GGUF
echo   File : Qwen3.5-2B-Q4_K_M.gguf  (~1.3 GB)
echo.
echo Place the downloaded file here:
echo   %~dp0models\Qwen3.5-2B-Q4_K_M.gguf
echo.

if not exist "%~dp0models" (
    mkdir "%~dp0models"
    echo Created models\ folder.
)
if not exist "%~dp0data" (
    mkdir "%~dp0data"
    echo Created data\ folder.
)
if not exist "%~dp0logs" (
    mkdir "%~dp0logs"
    echo Created logs\ folder.
)

:: Check if model already exists
if exist "%~dp0models\Qwen3.5-2B-Q4_K_M.gguf" (
    echo Model file found — you are good to go!
) else (
    echo Model file NOT found yet. Download it before running AI Buddy.
)
echo.

:: ------------------------------------------------------------
:: 5. Optional: add to Windows startup
:: ------------------------------------------------------------
set /p ADD_STARTUP="Add AI Buddy to Windows startup? [y/N]: "
if /i "!ADD_STARTUP!"=="y" (
    set SHORTCUT=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\AI Buddy.lnk
    powershell -NoProfile -Command ^
        "$ws = New-Object -ComObject WScript.Shell; " ^
        "$s = $ws.CreateShortcut('!SHORTCUT!'); " ^
        "$s.TargetPath = 'pythonw.exe'; " ^
        "$s.Arguments = '\"%~dp0src\main.py\"'; " ^
        "$s.WorkingDirectory = '%~dp0'; " ^
        "$s.Description = 'AI Buddy productivity assistant'; " ^
        "$s.Save();"
    if errorlevel 1 (
        echo WARN: Could not create startup shortcut.
    ) else (
        echo Startup shortcut created:
        echo   !SHORTCUT!
    )
)
echo.

echo ============================================================
echo  Setup complete!
echo.
echo  To start AI Buddy:
echo    python src\main.py          (with console window)
echo    pythonw src\main.py         (silent background mode)
echo.
echo  To view stats:
echo    python src\tracker.py --stats today
echo    python src\tracker.py --stats week
echo ============================================================
echo.
pause
