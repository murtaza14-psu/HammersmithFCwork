@echo off
rem Make a match report: double-click (it asks which match) or drag a match folder onto this file.
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
    python make_report.py %* --open
) else (
    py make_report.py %* --open
)
echo.
pause
