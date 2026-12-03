@echo off
cd /d "%~dp0"
mkdir "retires" 2>nul
move /y "Content\Game\.fatal 2" "retires\fatal 2"
move /y "Content\Game\.fatal 3" "retires\fatal 3"
move /y "Content\Game\.fatal 4" "retires\fatal 4"
move /y "Content\Game\.fatal 5" "retires\fatal 5"
move /y "Content\Game\.fatal 6" "retires\fatal 6"
move /y "Content\Game\.fatal 7" "retires\fatal 7"
move /y "Content\Game\.fatal 8" "retires\fatal 8"
move /y "Content\Game\UI\Media\Game\Policies\LotParkingFee.svg" "retires\"
move /y "Content\Game\UI\Media\Game\Policies\LotParkingFee.svg.cid" "retires\"
dir /a /s /b "Content\Game" > "liste-ipad.txt"
echo.
echo Termine : 9 fichiers deplaces dans Cities2_Data\retires
pause
