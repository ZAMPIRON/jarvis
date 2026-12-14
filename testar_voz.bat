@echo off
rem Toca as vozes candidatas para voce escolher
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python core\testar_voz.py
pause
