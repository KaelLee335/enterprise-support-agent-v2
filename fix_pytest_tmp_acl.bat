@echo off
rem Fix broken ACL on .pytest-tmp-v21 and delete it
rem Run as Administrator (right-click -> Run as administrator)

set TARGET=D:\project_2\.pytest-tmp-v21

echo === 1. Take ownership of %TARGET% ===
takeown /F "%TARGET%" /R /D Y
if errorlevel 1 (
    echo [ERROR] takeown failed. Are you running as Administrator?
    pause
    exit /b 1
)

echo === 2. Grant full control to Administrators ===
icacls "%TARGET%" /grant "*S-1-5-32-544:F" /T /C

echo === 3. Delete the directory ===
rd /s /q "%TARGET%"
if exist "%TARGET%" (
    echo [ERROR] Directory still exists, delete manually.
    pause
    exit /b 1
)

echo === DONE. Directory removed. ===
pause
