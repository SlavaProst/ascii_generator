@echo off
chcp 65001 >nul
rem Короткий путь к тому же запуску, что и run.bat.
call "%~dp0run.bat" %*
