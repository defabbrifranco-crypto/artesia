@echo off
title ARTESIA
cd /d "%~dp0"
if not exist "avvia.py" goto manca
set "PY=%LOCALAPPDATA%\Python\bin\python.exe"
if exist "%PY%" goto avvia
where py >nul 2>nul
if errorlevel 1 goto senzapython
set "PY=py"

:avvia
"%PY%" avvia.py --telefono
if errorlevel 1 goto problema
exit /b 0

:manca
echo Manca il file avvia.py. Estrai prima tutto lo ZIP, poi riprova.
goto fine

:senzapython
echo Non trovo Python su questo computer. Installalo da https://www.python.org/downloads/
goto fine

:problema
echo.
echo ARTESIA si e' fermata. Il motivo e' scritto qui sopra.

:fine
echo.
pause
exit /b 1
