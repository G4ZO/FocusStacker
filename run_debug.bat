@echo off
rem Same as run.bat but keeps a console window open, so error messages are visible.
cd /d "%~dp0"
.venv\Scripts\python.exe app.py %*
pause
