@echo off
echo Installing libraries...
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail
echo Building YouTubeAutoSkip.exe...
python -m PyInstaller --onefile --noconsole --name YouTubeAutoSkip --add-data "skip_default.png;." auto_skip.py
if errorlevel 1 goto fail
echo.
echo Done. The program is here: dist\YouTubeAutoSkip.exe
pause
exit /b 0
:fail
echo.
echo Something went wrong, see the message above.
pause
exit /b 1
