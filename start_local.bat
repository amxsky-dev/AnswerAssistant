@echo off
set PYTHONIOENCODING=utf-8
echo [ChoiceBot] Starting the local development server (run.py)...
if exist .venv\Scripts\activate.bat (
    call .venv\Scripts\activate.bat
)
python run.py
pause
