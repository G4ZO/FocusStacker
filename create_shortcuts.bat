@echo off
rem Creates "Focus Stacker" shortcuts (with the app icon) on the Desktop and in the Start menu.
rem They start the program through Python, so they also work with Smart App Control on.
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
  echo Run install.bat first.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d = (Get-Location).Path; $ws = New-Object -ComObject WScript.Shell;" ^
  "foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {" ^
  "  $s = $ws.CreateShortcut((Join-Path $dir 'Focus Stacker.lnk'));" ^
  "  $s.TargetPath = Join-Path $d '.venv\Scripts\pythonw.exe';" ^
  "  $s.Arguments = [char]34 + (Join-Path $d 'app.py') + [char]34;" ^
  "  $s.WorkingDirectory = $d;" ^
  "  $s.IconLocation = (Join-Path $d 'icon.ico') + ',0';" ^
  "  $s.Description = 'Focus Stacker';" ^
  "  $s.Save() }"
if errorlevel 1 (
  echo Could not create the shortcuts.
  pause
  exit /b 1
)
echo Shortcuts created on the Desktop and in the Start menu.
pause
