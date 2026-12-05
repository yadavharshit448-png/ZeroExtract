@echo off
setlocal
echo ========================================================
echo   ZeroExtract Windows Explorer Right-Click Menu Setup
echo ========================================================
echo.

set "SCRIPT_DIR=%~dp0"
set "INSTALL_DIR=%LOCALAPPDATA%\Programs\ZeroExtract"

if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"

REM Install to standard user application folder to prevent Deny-ACL permission issues
if not exist "%SCRIPT_DIR%dist\zeroextract.exe" (
    echo Build ZeroExtract with build_exe.bat before registering Explorer actions.
    exit /b 1
)
if not exist "%SCRIPT_DIR%dist\zeroextract-explorer.exe" (
    echo Build ZeroExtract with build_exe.bat before registering Explorer actions.
    exit /b 1
)
for %%F in (zeroextract.exe zeroextract-explorer.exe) do (
    copy /y "%SCRIPT_DIR%dist\%%F" "%INSTALL_DIR%\%%F" >nul || exit /b 1
)
copy /y "%SCRIPT_DIR%zeroextract.ico" "%INSTALL_DIR%\zeroextract.ico" >nul || exit /b 1
set "LAUNCHER=%INSTALL_DIR%\zeroextract-explorer.exe"
set "ICON_ARG=%INSTALL_DIR%\zeroextract.ico"

echo Registering WinRAR-style cascading right-click menu for current user...
echo Target Launcher: %LAUNCHER%
echo Target Icon:     %ICON_ARG%
echo.

REM Remove legacy flat menu entries so Explorer uses the clean cascading submenu
reg delete "HKCU\Software\Classes\*\shell\ZeroExtract" /f >nul 2>&1
reg delete "HKCU\Software\Classes\ZeroExtract.Menu" /f >nul 2>&1
for %%E in (.zip .zip64 .z01 .rar .r00 .7z .001) do (
    reg delete "HKCU\Software\Classes\SystemFileAssociations\%%E\Shell\ZeroExtract" /f >nul 2>&1
)

REM Define cascading submenu commands under HKCU\Software\Classes\ZeroExtract.Menu\shell
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\01_open" /v "MUIVerb" /d "Open with ZeroExtract" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\01_open" /v "Icon" /d "%ICON_ARG%" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\01_open" /v "MultiSelectModel" /d "Player" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\01_open\command" /ve /d "\"%LAUNCHER%\" --explorer open \"%%1\"" /f >nul

reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\02_extract_files" /v "MUIVerb" /d "Extract files..." /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\02_extract_files" /v "Icon" /d "%ICON_ARG%" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\02_extract_files" /v "MultiSelectModel" /d "Player" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\02_extract_files\command" /ve /d "\"%LAUNCHER%\" --explorer dialog \"%%1\"" /f >nul

reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\03_extract_folder" /v "MUIVerb" /d "Extract to archive folder (No Extra Space)" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\03_extract_folder" /v "Icon" /d "%ICON_ARG%" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\03_extract_folder" /v "MultiSelectModel" /d "Player" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\03_extract_folder\command" /ve /d "\"%LAUNCHER%\" --explorer folder \"%%1\"" /f >nul

reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\04_extract_here" /v "MUIVerb" /d "Extract Here (No Extra Space)" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\04_extract_here" /v "Icon" /d "%ICON_ARG%" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\04_extract_here" /v "MultiSelectModel" /d "Player" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\04_extract_here\command" /ve /d "\"%LAUNCHER%\" --explorer here \"%%1\"" /f >nul

reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\05_test" /v "MUIVerb" /d "Test archive (Dry-Run)" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\05_test" /v "Icon" /d "%ICON_ARG%" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\05_test" /v "MultiSelectModel" /d "Player" /f >nul
reg add "HKCU\Software\Classes\ZeroExtract.Menu\shell\05_test\command" /ve /d "\"%LAUNCHER%\" --explorer test \"%%1\"" /f >nul

REM Attach cascading submenu for single and multi-selected archive files
reg add "HKCU\Software\Classes\*\shell\ZeroExtract" /v "MUIVerb" /d "ZeroExtract" /f >nul
reg add "HKCU\Software\Classes\*\shell\ZeroExtract" /v "Icon" /d "%ICON_ARG%" /f >nul
reg add "HKCU\Software\Classes\*\shell\ZeroExtract" /v "ExtendedSubCommandsKey" /d "ZeroExtract.Menu" /f >nul
reg add "HKCU\Software\Classes\*\shell\ZeroExtract" /v "MultiSelectModel" /d "Player" /f >nul
reg add "HKCU\Software\Classes\*\shell\ZeroExtract" /v "AppliesTo" /d "System.FileExtension:=\".zip\" OR System.FileExtension:=\".zip64\" OR System.FileExtension:=\".z01\" OR System.FileExtension:=\".rar\" OR System.FileExtension:=\".r00\" OR System.FileExtension:=\".7z\" OR System.FileExtension:=\".001\"" /f >nul

echo [OK] Successfully registered WinRAR-style ZeroExtract context menu!
echo Right-click any .zip, .rar, .7z, .z01, .r00, or .001 file in Windows Explorer
echo to see the "ZeroExtract >" submenu.
echo.
pause
