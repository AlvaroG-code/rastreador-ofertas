@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "VENV=%USERPROFILE%\.rastreador-ofertas\venv"
if not exist "%VENV%\Scripts\python.exe" (
  echo Primera vez: preparando la app. Tarda un par de minutos...
  py -3.12 -m venv "%VENV%" || python -m venv "%VENV%" || goto error
  "%VENV%\Scripts\python.exe" -m pip install -q -r requirements.txt || goto error
)
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep 3; Start-Process 'http://localhost:8765'"
echo La app esta en http://localhost:8765  -  Cierra esta ventana para apagarla.
"%VENV%\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8765 --log-level warning
if errorlevel 1 goto error
exit /b 0
:error
echo.
echo Algo ha fallado. Copia el mensaje de arriba para poder arreglarlo.
pause
exit /b 1
