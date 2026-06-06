@echo off
echo Starting Website...
cd /d "D:\be-unlimited-FULL\be-unlimited-full\website-serve"
echo Website: http://localhost:9000
python -m http.server 9000
pause
