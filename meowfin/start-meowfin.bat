@echo off
setlocal
cd /d "%~dp0\.."
set HOST=0.0.0.0
set PORT=8091
python meowfin\app.py --host %HOST% --port %PORT%
