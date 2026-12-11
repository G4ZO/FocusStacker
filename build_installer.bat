@echo off
rem Builds dist\FocusStacker\FocusStacker.exe and then Output\FocusStacker-Setup.exe
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Run install.bat first.
  goto :fail
)
echo [1/3] Installing PyInstaller...
.venv\Scripts\python -m pip install --upgrade pyinstaller
if errorlevel 1 goto :fail

echo [2/3] Building FocusStacker.exe...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
.venv\Scripts\pyinstaller --noconfirm --windowed --name FocusStacker --icon icon.ico ^
  --add-data "icon.ico;." --collect-all rawpy app.py
if errorlevel 1 goto :fail

echo [3/3] Building the installer...
set ISCC=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  echo Inno Setup was not found - installing it with winget...
  winget install --id JRSoftware.InnoSetup -e --accept-source-agreements --accept-package-agreements
  if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
  if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
)
if not defined ISCC (
  echo Could not find Inno Setup. Install it from https://jrsoftware.org/isdl.php and run this again.
  goto :fail
)
"%ISCC%" installer.iss
if errorlevel 1 goto :fail
echo.
echo SUCCESS: Output\FocusStacker-Setup.exe
pause
exit /b 0

:fail
echo.
echo Build did NOT finish - take a screenshot of this window and send it.
pause
exit /b 1
