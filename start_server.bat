@echo off
set PYTHONIOENCODING=utf-8
echo [ChoiceBot] Starting the production server (Waitress)...
if exist .venv\Scripts\activate.bat (
    call .venv\Scripts\activate.bat
)
python serve.py
pause
