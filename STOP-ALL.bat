@echo off
title BE Unlimited ERP - Stop
echo Stopping BE Unlimited ERP...
echo.

taskkill /FI "WINDOWTITLE eq BE - Backend API*" /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq BE - Demo Server*" /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq BE - Frontend*"    /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq BE - Website*"     /F >nul 2>&1

:: Kill by process
taskkill /F /IM uvicorn.exe  >nul 2>&1
taskkill /F /FI "IMAGENAME eq python.exe" /FI "WINDOWTITLE eq BE*" >nul 2>&1

echo  All services stopped.
echo.
timeout /t 2 /nobreak >nul
