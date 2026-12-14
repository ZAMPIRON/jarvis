@echo off
rem Inicia o Jarvis em modo texto (como na Fase 1)
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python core\jarvis.py --texto
pause
