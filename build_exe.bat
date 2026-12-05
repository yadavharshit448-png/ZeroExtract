@echo off
setlocal
cd /d "%~dp0"
python -m PyInstaller --version >nul 2>&1 || python -m pip install pyinstaller || exit /b 1
python -m PyInstaller --clean --noconfirm zeroextract.spec || exit /b 1
python tests\smoke_executable.py dist\zeroextract.exe || exit /b 1
set "DEST=%LOCALAPPDATA%\Programs\ZeroExtract"
if not exist "%DEST%" mkdir "%DEST%" || exit /b 1
for %%F in (zeroextract.exe zeroextract-explorer.exe) do (
    copy /y "dist\%%F" "%DEST%\%%F.new" >nul || exit /b 1
    fc /b "dist\%%F" "%DEST%\%%F.new" >nul || exit /b 1
    move /y "%DEST%\%%F.new" "%DEST%\%%F" >nul || exit /b 1
)
copy /y zeroextract.ico "%DEST%\zeroextract.ico" >nul || exit /b 1
echo Verified and installed ZeroExtract in "%DEST%"

