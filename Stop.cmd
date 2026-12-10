@echo off
cd /d "%~dp0"
python -c "import pathlib,urllib.request; key=pathlib.Path('data/pairing.key').read_text().strip(); r=urllib.request.Request('http://127.0.0.1:8765/api/stop',data=b'{}',headers={'Content-Type':'application/json','Cookie':'deskpanel='+key}); urllib.request.urlopen(r,timeout=5).read()"
if errorlevel 1 pause
