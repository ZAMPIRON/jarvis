@echo off
rem Faz o Jarvis ligar junto com o Windows. No GU liga o agente; no notebook, o Jarvis.
rem Para desfazer: Windows+R, shell:startup, e apague o atalho "Jarvis".
chcp 65001 >nul
cd /d "%~dp0"
set "ALVO=iniciar_jarvis.bat"
if /i "%COMPUTERNAME%"=="GU" set "ALVO=iniciar_agente_pc.bat"
set "JARVIS_ALVO=%~dp0%ALVO%"
set "JARVIS_PASTA=%~dp0."
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) 'Jarvis.lnk')); $s.TargetPath=$env:JARVIS_ALVO; $s.WorkingDirectory=$env:JARVIS_PASTA; $s.WindowStyle=7; $s.Save()"
if errorlevel 1 (echo Nao consegui criar o atalho. Mande um print para o Claude.) else (echo Pronto! %ALVO% vai ligar junto com o Windows.)
pause
