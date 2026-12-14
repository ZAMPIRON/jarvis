@echo off
rem Inicia o Jarvis por voz no notebook
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python core\jarvis.py
pause
