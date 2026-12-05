@echo off
setlocal
echo Removing ZeroExtract right-click context menu...

reg delete "HKCU\Software\Classes\ZeroExtract.Menu" /f >nul 2>&1
reg delete "HKCU\Software\Classes\*\shell\ZeroExtract" /f >nul 2>&1
for %%E in (.zip .zip64 .z01 .rar .r00 .7z .001) do (
    reg delete "HKCU\Software\Classes\SystemFileAssociations\%%E\Shell\ZeroExtract" /f >nul 2>&1
)

echo [OK] Removed ZeroExtract from Windows Explorer context menu.
pause
