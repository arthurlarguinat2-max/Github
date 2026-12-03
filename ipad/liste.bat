@echo off
cd /d "%~dp0"
dir /a /s /b "Content\Game" > "liste-ipad.txt"
echo.
echo Termine : le fichier liste-ipad.txt est dans Cities2_Data
pause
