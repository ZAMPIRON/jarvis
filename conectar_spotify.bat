@echo off
rem Conecta sua conta do Spotify ao Jarvis. Rode uma vez.
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python core\conectar_spotify.py
pause
