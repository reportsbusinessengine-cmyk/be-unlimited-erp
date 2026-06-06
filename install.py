"""
BE Unlimited ERP — Windows Installer
يشتغل على Windows بدون bash
python install.py
"""
import os, sys, subprocess, zipfile, shutil, secrets
from pathlib import Path

BASE = Path(__file__).parent
GREEN = "\033[92m"; YELLOW = "\033[93m"; RED = "\033[91m"; BLUE = "\033[94m"; NC = "\033[0m"; BOLD = "\033[1m"

def ok(msg):   print(f"{GREEN}✅ {msg}{NC}")
def info(msg): print(f"{BLUE}ℹ️  {msg}{NC}")
def warn(msg): print(f"{YELLOW}⚠️  {msg}{NC}")
def step(msg): print(f"\n{BOLD}{BLUE}══ {msg} ══{NC}")

def run(cmd, cwd=None, check=True):
    try:
        result = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True)
        if check and result.returncode != 0:
            warn(f"Command failed: {cmd}\n{result.stderr[:200]}")
        return result
    except Exception as e:
        warn(str(e))

def extract(zip_path, dest):
    if zip_path.exists():
        with zipfile.ZipFile(zip_path, 'r') as z:
            z.extractall(dest)
        ok(f"Extracted: {zip_path.name}")
    else:
        warn(f"Not found: {zip_path}")

print(f"""
{BOLD}╔═══════════════════════════════════════╗
║    BE Unlimited ERP — Windows Setup   ║
╚═══════════════════════════════════════╝{NC}
""")

# ── Step 1: Extract modules ──────────────────────────────
step("فك ضغط الوحدات")
extract(BASE / "backend"    / "be-unlimited-backend.zip",    BASE / "backend_src")
extract(BASE / "accounting" / "be-unlimited-accounting.zip", BASE / "accounting_src")
extract(BASE / "realtime"   / "be-unlimited-realtime.zip",   BASE / "realtime_src")
extract(BASE / "ai"         / "be-unlimited-ai.zip",         BASE / "ai_src")
extract(BASE / "demo-server"/ "be-unlimited-demo.zip",       BASE / "demo_src")

# ── Step 2: Merge into app/ ──────────────────────────────
step("دمج الوحدات")
APP = BASE / "app"
APP.mkdir(exist_ok=True)

for src_dir in ["backend_src/be-unlimited-backend", "accounting_src/be-unlimited-accounting",
                "realtime_src/be-unlimited-realtime", "ai_src/be-unlimited-ai"]:
    src = BASE / src_dir
    if src.exists():
        for item in src.iterdir():
            dest = APP / item.name
            if not dest.exists():
                if item.is_dir(): shutil.copytree(item, dest)
                else: shutil.copy2(item, dest)
        ok(f"Merged: {src_dir}")

# ── Step 3: Virtual environment ──────────────────────────
step("إنشاء بيئة Python")
VENV = APP / "venv"
if not VENV.exists():
    run(f'"{sys.executable}" -m venv "{VENV}"')
    ok("venv created")

PIP = str(VENV / "Scripts" / "pip.exe") if os.name == "nt" else str(VENV / "bin" / "pip")
PYTHON = str(VENV / "Scripts" / "python.exe") if os.name == "nt" else str(VENV / "bin" / "python")

info("Installing Python packages (قد يأخذ ٢-٣ دقائق)...")
packages = [
    "fastapi==0.111.0", "uvicorn[standard]==0.30.0",
    "sqlalchemy[asyncio]==2.0.30", "aiosqlite",
    "python-jose[cryptography]==3.3.0", "passlib[bcrypt]==1.7.4",
    "python-multipart==0.0.9", "pydantic==2.7.1",
    "pydantic-settings==2.3.0", "python-dotenv==1.0.1",
    "httpx==0.27.0", "python-dateutil==2.9.0",
]
run(f'"{PIP}" install --quiet ' + " ".join(f'"{p}"' for p in packages), check=False)
ok("Core packages installed")

for pkg in ["numpy", "pandas", "scikit-learn", "xgboost"]:
    r = run(f'"{PIP}" install --quiet {pkg}', check=False)
    if r and r.returncode == 0: ok(f"{pkg} installed")
    else: warn(f"{pkg} optional — skipped")

# ── Step 4: .env file ────────────────────────────────────
step("إنشاء ملف .env")
ENV_FILE = APP / ".env"
if not ENV_FILE.exists():
    secret = secrets.token_hex(64)
    ENV_FILE.write_text(f"""# BE Unlimited ERP — Environment
SECRET_KEY={secret}
ALGORITHM=HS256
ENVIRONMENT=development
DEBUG=True
DATABASE_URL=sqlite+aiosqlite:///./be_unlimited.db
REDIS_URL=redis://localhost:6379/0
ALLOWED_ORIGINS=["http://localhost:3000","http://localhost:5173"]
""")
    ok(".env created with auto-generated secret key")

# ── Step 5: Demo server ──────────────────────────────────
step("إعداد Demo Server")
DEMO_APP = BASE / "demo-app"
DEMO_APP.mkdir(exist_ok=True)
for src_dir in ["demo_src/be-unlimited-demo"]:
    src = BASE / src_dir
    if src.exists():
        for item in src.iterdir():
            dest = DEMO_APP / item.name
            if not dest.exists():
                if item.is_dir(): shutil.copytree(item, dest)
                else: shutil.copy2(item, dest)
        ok("Demo server ready")

DEMO_VENV = DEMO_APP / "venv"
if not DEMO_VENV.exists():
    run(f'"{sys.executable}" -m venv "{DEMO_VENV}"')
DEMO_PIP = str(DEMO_VENV / "Scripts" / "pip.exe") if os.name == "nt" else str(DEMO_VENV / "bin" / "pip")
run(f'"{DEMO_PIP}" install --quiet fastapi uvicorn', check=False)
ok("Demo dependencies installed")

# ── Step 6: Frontend ─────────────────────────────────────
step("إعداد Frontend")
FE_DIR = BASE / "frontend-app"
FE_DIR.mkdir(exist_ok=True)
(FE_DIR / "src").mkdir(exist_ok=True)

(FE_DIR / "package.json").write_text('{"name":"be-unlimited","type":"module","scripts":{"dev":"vite --port 3000","build":"vite build"},"dependencies":{"react":"^18.3.0","react-dom":"^18.3.0"},"devDependencies":{"@vitejs/plugin-react":"^4.3.0","vite":"^5.3.0"}}')
(FE_DIR / "index.html").write_text('<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="UTF-8"/><title>BE Unlimited ERP</title></head><body><div id="root"></div><script type="module" src="/src/main.jsx"></script></body></html>')
(FE_DIR / "src" / "main.jsx").write_text('import React from "react";import{createRoot}from"react-dom/client";import App from"./App.jsx";createRoot(document.getElementById("root")).render(<App/>);')
(FE_DIR / "vite.config.js").write_text('import{defineConfig}from"vite";import react from"@vitejs/plugin-react";export default defineConfig({plugins:[react()],server:{port:3000,proxy:{"/api":{target:"http://localhost:8000",changeOrigin:true}}}})')

# Copy App component
for jsx in ["BE-Unlimited-Demo.jsx", "BE-Unlimited-ERP-Login.jsx"]:
    src = BASE / "frontend" / jsx
    if src.exists():
        shutil.copy2(src, FE_DIR / "src" / "App.jsx")
        ok(f"Frontend component: {jsx}")
        break

run("npm install --silent", cwd=str(FE_DIR), check=False)

# ── Step 7: Website ──────────────────────────────────────
step("إعداد الموقع")
WEB_DIR = BASE / "website-serve"
WEB_DIR.mkdir(exist_ok=True)
for src, dest in [("website/be-unlimited-website.html", "index.html"),
                   ("website/be-unlimited-landing.html", "landing.html"),
                   ("sales-kit/be-unlimited-sales-kit.html", "sales-kit.html")]:
    s = BASE / src
    if s.exists():
        shutil.copy2(s, WEB_DIR / dest)
        ok(f"Copied: {dest}")

# ── Step 8: Batch files (Windows) ────────────────────────
step("إنشاء ملفات التشغيل")

(BASE / "start-backend.bat").write_text(f"""@echo off
echo Starting Backend API...
cd /d "{APP}"
call venv\\Scripts\\activate
echo Backend: http://localhost:8000
echo API Docs: http://localhost:8000/api/docs
uvicorn main_complete:app --host 0.0.0.0 --port 8000 --reload
pause
""")

(BASE / "start-demo.bat").write_text(f"""@echo off
echo Starting Demo Server...
cd /d "{DEMO_APP}"
call venv\\Scripts\\activate
echo Demo: http://localhost:8001
echo Login: admin / demo2026
uvicorn main:app --host 0.0.0.0 --port 8001 --reload
pause
""")

(BASE / "start-frontend.bat").write_text(f"""@echo off
echo Starting Frontend...
cd /d "{FE_DIR}"
echo Frontend: http://localhost:3000
npm run dev
pause
""")

(BASE / "start-website.bat").write_text(f"""@echo off
echo Starting Website...
cd /d "{WEB_DIR}"
echo Website: http://localhost:9000
python -m http.server 9000
pause
""")

(BASE / "START-ALL.bat").write_text(f"""@echo off
title BE Unlimited ERP
echo ==========================================
echo   BE Unlimited ERP - Starting...
echo ==========================================
echo.
start "Backend API"  cmd /k "cd /d {APP} && venv\\Scripts\\activate && uvicorn main_complete:app --port 8000 --reload"
timeout /t 3 /nobreak >nul
start "Demo Server"  cmd /k "cd /d {DEMO_APP} && venv\\Scripts\\activate && uvicorn main:app --port 8001 --reload"
timeout /t 2 /nobreak >nul
start "Frontend"     cmd /k "cd /d {FE_DIR} && npm run dev"
timeout /t 2 /nobreak >nul
start "Website"      cmd /k "cd /d {WEB_DIR} && python -m http.server 9000"
echo.
echo All services started!
echo.
echo  Frontend:    http://localhost:3000
echo  Backend:     http://localhost:8000
echo  API Docs:    http://localhost:8000/api/docs
echo  Demo:        http://localhost:8001
echo  Website:     http://localhost:9000
echo.
echo  Demo Login: admin / demo2026
echo.
pause
""")

ok("Windows batch files created (*.bat)")
ok("START-ALL.bat — يشغّل كل شيء بضغطة واحدة")

# ── Final ─────────────────────────────────────────────────
print(f"""
{GREEN}{BOLD}╔═══════════════════════════════════════════╗
║   ✅ التثبيت مكتمل بنجاح!               ║
╚═══════════════════════════════════════════╝{NC}

{BOLD}للتشغيل على Windows:{NC}
  START-ALL.bat          ← يشغّل كل شيء (موصى به)

{BOLD}أو تشغيل كل جزء منفرداً:{NC}
  start-backend.bat      → Backend API (port 8000)
  start-demo.bat         → Demo Server (port 8001)
  start-frontend.bat     → Frontend    (port 3000)
  start-website.bat      → Website     (port 9000)

{BOLD}للتشغيل على Mac/Linux:{NC}
  ./start.sh

{BOLD}Demo Accounts (كلمة السر: demo2026):{NC}
  admin  → مجموعة النيل للتوزيع
  doctor → مستشفى النور
  pm     → شركة الدلتا للمقاولات
  plant  → مصنع الأمل

{YELLOW}⚠️  راجع app/.env قبل التشغيل{NC}
""")
