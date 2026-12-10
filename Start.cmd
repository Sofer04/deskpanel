@echo off
cd /d "%~dp0"
python -c "import urllib.request,json; r=json.load(urllib.request.urlopen('http://127.0.0.1:8765/api/pairing',timeout=2)); assert 'links' in r" >nul 2>nul
if not errorlevel 1 (
  python -c "import webbrowser; webbrowser.open('http://127.0.0.1:8765/setup')"
  exit /b
)
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto failed
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import psutil,requests,caldav,keyring,qrcode"
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" server.py --open
if errorlevel 1 goto failed
exit /b
:failed
echo DeskPanel failed to start. Check the error above. Python 3.11+ is required.
pause
