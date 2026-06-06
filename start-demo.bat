@echo off
echo Starting Demo Server...
cd /d "D:\be-unlimited-FULL\be-unlimited-full\demo-app"
call venv\Scripts\activate
echo Demo: http://localhost:8001
echo Login: admin / demo2026
uvicorn main:app --host 0.0.0.0 --port 8001 --reload
pause
