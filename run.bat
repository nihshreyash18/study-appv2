@echo off
title StudyHub
cd /d "%~dp0"
echo Installing requirements (first time only)...
python -m pip install -q -r requirements.txt || py -m pip install -q -r requirements.txt
echo.
echo StudyHub is starting. Opening http://localhost:5000
start "" http://localhost:5000
python app.py || py app.py
pause
