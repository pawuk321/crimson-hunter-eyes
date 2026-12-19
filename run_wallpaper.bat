@echo off
cd /d "%~dp0"
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw crimson_eyes_hunter.py --wallpaper
) else (
    start "" python crimson_eyes_hunter.py --wallpaper
)
