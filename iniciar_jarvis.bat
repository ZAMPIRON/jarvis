@echo off
rem Inicia o Jarvis por voz. Codigo 42 = reiniciar depois de instalar uma habilidade.
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
call .venv\Scripts\activate.bat
:ligar
python core\jarvis.py
set COD=%errorlevel%
if "%COD%"=="42" goto ligar
if not "%COD%"=="0" if exist dados\habilidade_nova.txt (
  python core\habilidades.py --desfazer
  goto ligar
)
pause
