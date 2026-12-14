@echo off
rem Baixa a versao nova do Jarvis do GitHub e instala o que faltar. Rode no PC (gu).
rem Antes, feche a janela do agente (iniciar_agente_pc.bat).
chcp 65001 >nul
cd /d "%~dp0"
git pull --ff-only origin main
if errorlevel 1 (
  echo.
  echo Nao consegui atualizar. Mande um print desta janela para o Claude.
  pause
  exit /b 1
)
.venv\Scripts\pip install -q -r requirements-pc.txt
echo.
echo Pronto! Agora abra o iniciar_agente_pc.bat de novo.
pause
