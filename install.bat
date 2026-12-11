@echo off
cd /d "%~dp0"
echo === Focus Stacker - installation ===
echo Folder: %CD%
echo.
echo [1/4] Looking for Python...
where py
if errorlevel 1 (
  echo.
  echo ERROR: the "py" command was not found.
  echo Install the "Python install manager" from https://www.python.org/downloads/
  echo then CLOSE this window, open a new one and run install.bat again.
  goto :fail
)
py list
echo.
echo [2/4] Installing Python 3.12 (if missing)...
py install 3.12
echo.
echo [3/4] Creating the program environment...
if exist .venv rmdir /s /q .venv
py -V:3.12 -m venv .venv
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
if not exist .venv\Scripts\python.exe python -m venv .venv
if not exist .venv\Scripts\python.exe (
  echo ERROR: could not create the environment.
  goto :fail
)
echo.
echo [4/4] Installing packages (a few minutes)...
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 (
  echo ERROR: package installation failed - see the messages above.
  goto :fail
)
.venv\Scripts\python -c "import cv2, rawpy, PySide6; print('All packages OK. GPU (OpenCL):', cv2.ocl.haveOpenCL())"
if errorlevel 1 goto :fail
echo.
echo SUCCESS. Start the program with run.bat
pause
exit /b 0

:fail
echo.
echo Installation did NOT finish. Take a screenshot of this window and send it.
pause
exit /b 1
