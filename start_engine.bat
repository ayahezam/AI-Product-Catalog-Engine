@echo off
echo ========================================================
echo Starting ExportConnect AI Engine
echo ========================================================
echo.
echo Launching FastAPI Server on http://127.0.0.1:8002
echo The web interface has all fields PRE-FILLED (El Mordjene).
echo.
echo Once the server says "Application startup complete",
echo open your browser to http://127.0.0.1:8002 and click Generate!
echo.
cd /d "%~dp0"
..\catalogue_module\venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8002 --reload
pause
