@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m ascii_gen.launcher %*
) else (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -m ascii_gen.launcher %*
    ) else (
        python -m ascii_gen.launcher %*
    )
)
set "code=%errorlevel%"
if not "%code%"=="0" (
    if not "%code%"=="130" (
        echo.
        echo Что-то пошло не так. Код: %code%
        pause
    )
)
exit /b %code%
