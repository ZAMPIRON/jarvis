@echo off
rem Conecta sua conta Google (Agenda e Gmail, so leitura). Rode uma vez.
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python core\conectar_google.py
pause
