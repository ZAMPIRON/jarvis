@echo off
rem Inicia o Agente Jarvis no PC principal
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python agente_pc\agente.py
pause
