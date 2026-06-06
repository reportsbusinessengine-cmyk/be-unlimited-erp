@echo off
echo Starting Backend API...
cd /d "D:\be-unlimited-FULL\be-unlimited-full\app"
call venv\Scripts\activate
echo Backend: http://localhost:8000
echo API Docs: http://localhost:8000/api/docs
uvicorn main_complete:app --host 0.0.0.0 --port 8000 --reload
pause
