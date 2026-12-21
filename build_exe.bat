@echo off
setlocal
echo Installing PyInstaller if needed...
python -m pip install --upgrade pyinstaller
if errorlevel 1 exit /b 1

echo Building ColabMatlabLauncher.exe...
python -m PyInstaller --noconfirm --onefile --windowed --name ColabMatlabLauncher launcher.py
if errorlevel 1 exit /b 1

echo.
echo Build complete: dist\ColabMatlabLauncher.exe
endlocal
