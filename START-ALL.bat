@echo off
title BE Unlimited ERP - All Services
echo ==========================================
echo    BE Unlimited ERP - Starting...
echo ==========================================
echo.

:: 1. تشغيل الـ Backend
:: ملاحظة: تم تعديل المجلد ليدخل إلى backend واستخدام venv_new
start "Backend API" cmd /k "cd /d D:\be-unlimited-FULL\be-unlimited-full\backend && call venv_new\Scripts\activate && uvicorn main:app --port 8000 --reload"

timeout /t 5 /nobreak >nul

:: 2. تشغيل الـ Demo Server (تأكد من المسار)
start "Demo Server" cmd /k "cd /d D:\be-unlimited-FULL\be-unlimited-full\demo-app && call venv_new\Scripts\activate && uvicorn main:app --port 8001 --reload"

timeout /t 2 /nobreak >nul

:: 3. تشغيل الـ Frontend
start "Frontend" cmd /k "cd /d D:\be-unlimited-FULL\be-unlimited-full\frontend && npm run dev"

timeout /t 2 /nobreak >nul

:: 4. تشغيل الـ Website
start "Website" cmd /k "cd /d D:\be-unlimited-FULL\be-unlimited-full\website-serve && python -m http.server 9000"

echo.
echo All services started successfully!
echo.
pause