#!/bin/bash
# ═══════════════════════════════════════════════════════════
#  BE Unlimited ERP — Master Installation Script
#  يشغّل كل المشروع من الصفر في خطوة واحدة
#
#  الاستخدام:
#    chmod +x install.sh
#    ./install.sh                    ← تثبيت محلي (Development)
#    ./install.sh --production       ← تثبيت Production على السيرفر
#    ./install.sh --demo-only        ← تشغيل Demo فقط
# ═══════════════════════════════════════════════════════════

set -e

# ── Colors ──────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
BOLD='\033[1m'
NC='\033[0m'

ok()   { echo -e "${GREEN}✅ $1${NC}"; }
info() { echo -e "${BLUE}ℹ️  $1${NC}"; }
warn() { echo -e "${YELLOW}⚠️  $1${NC}"; }
err()  { echo -e "${RED}❌ $1${NC}"; exit 1; }
step() { echo -e "\n${BOLD}${BLUE}══ $1 ══${NC}"; }

# ── Parse args ───────────────────────────────────────────
MODE="development"
[[ "$1" == "--production" ]] && MODE="production"
[[ "$1" == "--demo-only"  ]] && MODE="demo"

echo ""
echo -e "${BOLD}╔═══════════════════════════════════════╗${NC}"
echo -e "${BOLD}║    BE Unlimited ERP — Installation    ║${NC}"
echo -e "${BOLD}║         Mode: ${YELLOW}$MODE${BOLD}                  ║${NC}"
echo -e "${BOLD}╚═══════════════════════════════════════╝${NC}"
echo ""

# ════════════════════════════════════════════════════════
#  STEP 1 — Check prerequisites
# ════════════════════════════════════════════════════════
step "التحقق من المتطلبات"

check_cmd() {
  if ! command -v "$1" &>/dev/null; then
    warn "$1 غير مثبت — جارٍ التثبيت..."
    return 1
  fi
  ok "$1 متاح ($(command -v $1))"
  return 0
}

# Python 3.10+
if ! python3 --version 2>/dev/null | grep -qE "3\.(10|11|12)"; then
  warn "Python 3.10+ مطلوب"
  if [[ "$(uname)" == "Linux" ]]; then
    sudo apt update -qq && sudo apt install -y python3.11 python3.11-venv python3-pip
  elif [[ "$(uname)" == "Darwin" ]]; then
    brew install python@3.11 || err "ثبّت Python 3.11 يدوياً من python.org"
  fi
fi
ok "Python $(python3 --version)"

# Node.js 18+
if ! node --version 2>/dev/null | grep -qE "v(18|19|20|21|22)"; then
  warn "Node.js 18+ مطلوب"
  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash - 2>/dev/null || true
  sudo apt-get install -y nodejs 2>/dev/null || brew install node || warn "ثبّت Node.js يدوياً"
fi
ok "Node.js $(node --version)"

# Docker (Production only)
if [[ "$MODE" == "production" ]]; then
  check_cmd docker || (
    curl -fsSL https://get.docker.com | sh
    sudo usermod -aG docker "$USER"
    ok "Docker مثبّت"
  )
  check_cmd "docker compose" || err "docker compose غير متاح — حدّث Docker"
fi

# ════════════════════════════════════════════════════════
#  STEP 2 — Extract all modules
# ════════════════════════════════════════════════════════
step "فك ضغط المكتبات"

INSTALL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
info "مجلد التثبيت: $INSTALL_DIR"

extract_if_exists() {
  local zip="$1"
  local dest="$2"
  if [[ -f "$zip" ]]; then
    mkdir -p "$dest"
    unzip -q -o "$zip" -d "$dest" && ok "تم فك ضغط: $(basename $zip)"
  else
    warn "ملف غير موجود: $zip"
  fi
}

extract_if_exists "$INSTALL_DIR/backend/be-unlimited-backend.zip"       "$INSTALL_DIR/backend/"
extract_if_exists "$INSTALL_DIR/accounting/be-unlimited-accounting.zip" "$INSTALL_DIR/accounting/"
extract_if_exists "$INSTALL_DIR/realtime/be-unlimited-realtime.zip"     "$INSTALL_DIR/realtime/"
extract_if_exists "$INSTALL_DIR/ai/be-unlimited-ai.zip"                 "$INSTALL_DIR/ai/"
extract_if_exists "$INSTALL_DIR/demo-server/be-unlimited-demo.zip"      "$INSTALL_DIR/demo-server/"

# ════════════════════════════════════════════════════════
#  STEP 3 — Merge modules into one app
# ════════════════════════════════════════════════════════
step "دمج الوحدات"

APP_DIR="$INSTALL_DIR/app"
mkdir -p "$APP_DIR"

# Copy backend as base
if [[ -d "$INSTALL_DIR/backend/be-unlimited-backend" ]]; then
  cp -r "$INSTALL_DIR/backend/be-unlimited-backend/." "$APP_DIR/"
  ok "Backend API منسوخ"
fi

# Merge accounting engine
if [[ -d "$INSTALL_DIR/accounting/be-unlimited-accounting" ]]; then
  cp -rn "$INSTALL_DIR/accounting/be-unlimited-accounting/app/." "$APP_DIR/app/" 2>/dev/null || true
  ok "Accounting Engine مدموج"
fi

# Merge real-time
if [[ -d "$INSTALL_DIR/realtime/be-unlimited-realtime" ]]; then
  cp -rn "$INSTALL_DIR/realtime/be-unlimited-realtime/app/." "$APP_DIR/app/" 2>/dev/null || true
  ok "Real-Time Infrastructure مدموجة"
fi

# Merge AI layer
if [[ -d "$INSTALL_DIR/ai/be-unlimited-ai" ]]; then
  cp -rn "$INSTALL_DIR/ai/be-unlimited-ai/app/." "$APP_DIR/app/" 2>/dev/null || true
  ok "AI Layer مدموج"
fi

# ════════════════════════════════════════════════════════
#  STEP 4 — Python virtual environment
# ════════════════════════════════════════════════════════
step "إعداد بيئة Python"

cd "$APP_DIR"
python3 -m venv venv
source venv/bin/activate

pip install --upgrade pip -q

# Install base requirements
pip install -q \
  fastapi==0.111.0 \
  uvicorn[standard]==0.30.0 \
  sqlalchemy[asyncio]==2.0.30 \
  asyncpg==0.29.0 \
  alembic==1.13.1 \
  python-jose[cryptography]==3.3.0 \
  passlib[bcrypt]==1.7.4 \
  python-multipart==0.0.9 \
  pydantic==2.7.1 \
  pydantic-settings==2.3.0 \
  python-dotenv==1.0.1 \
  redis==5.0.4 \
  httpx==0.27.0 \
  celery==5.4.0 \
  python-dateutil==2.9.0

ok "المكتبات الأساسية مثبّتة"

# Optional AI packages
info "تثبيت مكتبات AI (قد تأخذ وقتاً)..."
pip install -q numpy pandas scikit-learn 2>/dev/null && ok "NumPy + Pandas + Scikit-learn" || warn "مكتبات AI الأساسية فشلت — اختياري"
pip install -q xgboost 2>/dev/null && ok "XGBoost" || warn "XGBoost غير متاح — اختياري"
pip install -q prophet 2>/dev/null && ok "Prophet (Facebook)" || warn "Prophet غير متاح — اختياري"
pip install -q prometheus-client sentry-sdk[fastapi] psutil 2>/dev/null && ok "Monitoring" || warn "Monitoring اختياري"

# ════════════════════════════════════════════════════════
#  STEP 5 — Environment Configuration
# ════════════════════════════════════════════════════════
step "إعداد متغيرات البيئة"

if [[ ! -f "$APP_DIR/.env" ]]; then
  # Generate secure secret key
  SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_hex(64))")

  cat > "$APP_DIR/.env" << EOF
# ══ BE Unlimited ERP — Environment ══════════════════
# تم توليده تلقائياً بتاريخ: $(date)

# ── Security ──────────────────────────────────────────
SECRET_KEY=$SECRET_KEY
ALGORITHM=HS256
ENVIRONMENT=${MODE}
DEBUG=$([ "$MODE" == "production" ] && echo "False" || echo "True")

# ── Database ──────────────────────────────────────────
# خيار 1: SQLite (للتطوير المحلي — لا يحتاج تثبيت)
DATABASE_URL=sqlite+aiosqlite:///./be_unlimited.db

# خيار 2: PostgreSQL (للـ Production)
# DB_USER=be_user
# DB_PASS=strong_password_here
# DATABASE_URL=postgresql+asyncpg://be_user:strong_password@localhost:5432/be_unlimited

# ── Redis ─────────────────────────────────────────────
# اختياري — بدونه يعمل بدون Real-time
REDIS_URL=redis://localhost:6379/0

# ── Egypt ETA ─────────────────────────────────────────
ETA_CLIENT_ID=
ETA_CLIENT_SECRET=
ETA_BASE_URL=https://api.invoicing.eta.gov.eg

# ── Email ─────────────────────────────────────────────
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASS=

# ── CORS ──────────────────────────────────────────────
ALLOWED_ORIGINS=["http://localhost:3000","http://localhost:5173"]
EOF
  ok ".env تم إنشاؤه — راجعه وعدّل القيم"
else
  ok ".env موجود مسبقاً"
fi

# ════════════════════════════════════════════════════════
#  STEP 6 — Database setup
# ════════════════════════════════════════════════════════
step "إعداد قاعدة البيانات"

# Install aiosqlite for local development
pip install -q aiosqlite 2>/dev/null && ok "aiosqlite (SQLite async)" || true

# Create tables
cd "$APP_DIR"
python3 - << 'PYEOF'
import asyncio
import sys

async def create_tables():
    try:
        from app.db.session import engine, Base
        from app.models import all_models
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print("✅ جداول قاعدة البيانات جاهزة")
    except Exception as e:
        print(f"⚠️  إنشاء الجداول: {e}")
        print("   يمكن تشغيل النظام والجداول ستُنشأ تلقائياً عند أول طلب")

asyncio.run(create_tables())
PYEOF

# ════════════════════════════════════════════════════════
#  STEP 7 — Frontend setup
# ════════════════════════════════════════════════════════
step "إعداد الـ Frontend"

FRONTEND_DIR="$INSTALL_DIR/frontend-app"
mkdir -p "$FRONTEND_DIR/src"

# Create Vite + React project structure
cat > "$FRONTEND_DIR/package.json" << 'EOF'
{
  "name": "be-unlimited-erp-frontend",
  "version": "4.2.1",
  "type": "module",
  "scripts": {
    "dev":     "vite --port 3000",
    "build":   "vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "react":     "^18.3.0",
    "react-dom": "^18.3.0",
    "react-router-dom": "^6.23.0"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "^4.3.0",
    "vite": "^5.3.0"
  }
}
EOF

cat > "$FRONTEND_DIR/vite.config.js" << 'EOF'
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
  build: { outDir: 'dist' },
});
EOF

cat > "$FRONTEND_DIR/index.html" << 'EOF'
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>BE Unlimited ERP</title>
</head>
<body>
  <div id="root"></div>
  <script type="module" src="/src/main.jsx"></script>
</body>
</html>
EOF

cat > "$FRONTEND_DIR/src/main.jsx" << 'EOF'
import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
createRoot(document.getElementById('root')).render(<App />);
EOF

# Copy the Demo JSX as the main App
if [[ -f "$INSTALL_DIR/frontend/BE-Unlimited-Demo.jsx" ]]; then
  cp "$INSTALL_DIR/frontend/BE-Unlimited-Demo.jsx" "$FRONTEND_DIR/src/App.jsx"
  ok "Demo Frontend منسوخ"
elif [[ -f "$INSTALL_DIR/frontend/BE-Unlimited-ERP-Login.jsx" ]]; then
  cp "$INSTALL_DIR/frontend/BE-Unlimited-ERP-Login.jsx" "$FRONTEND_DIR/src/App.jsx"
  ok "ERP Frontend منسوخ"
fi

# Install npm packages
cd "$FRONTEND_DIR"
npm install --silent 2>/dev/null && ok "npm packages مثبّتة" || warn "npm install فشل — شغّل يدوياً: cd frontend-app && npm install"

# ════════════════════════════════════════════════════════
#  STEP 8 — Demo Server
# ════════════════════════════════════════════════════════
step "إعداد Demo Server"

DEMO_DIR="$INSTALL_DIR/demo-app"
mkdir -p "$DEMO_DIR"

if [[ -d "$INSTALL_DIR/demo-server/be-unlimited-demo" ]]; then
  cp -r "$INSTALL_DIR/demo-server/be-unlimited-demo/." "$DEMO_DIR/"
  ok "Demo server منسوخ"
fi

cd "$DEMO_DIR"
python3 -m venv venv_demo 2>/dev/null || true
source venv_demo/bin/activate 2>/dev/null || true
pip install -q fastapi uvicorn 2>/dev/null && ok "Demo dependencies" || warn "ثبّت يدوياً: pip install fastapi uvicorn"

# ════════════════════════════════════════════════════════
#  STEP 9 — Create run scripts
# ════════════════════════════════════════════════════════
step "إنشاء سكريبتات التشغيل"

# === start.sh — يشغّل كل حاجة ===
cat > "$INSTALL_DIR/start.sh" << 'STARTEOF'
#!/bin/bash
GREEN='\033[0;32m'; BLUE='\033[0;34m'; NC='\033[0m'
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo -e "${BLUE}🚀 Starting BE Unlimited ERP...${NC}"

# 1. Backend API
echo -e "${GREEN}Starting Backend API (port 8000)...${NC}"
cd "$DIR/app"
source venv/bin/activate
uvicorn main_complete:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!
echo "   PID: $BACKEND_PID"

# 2. Demo Server
echo -e "${GREEN}Starting Demo Server (port 8001)...${NC}"
cd "$DIR/demo-app"
source venv_demo/bin/activate 2>/dev/null || source venv/bin/activate 2>/dev/null || true
uvicorn main:app --host 0.0.0.0 --port 8001 --reload &
DEMO_PID=$!
echo "   PID: $DEMO_PID"

# 3. Frontend
echo -e "${GREEN}Starting Frontend (port 3000)...${NC}"
cd "$DIR/frontend-app"
npm run dev &
FRONTEND_PID=$!
echo "   PID: $FRONTEND_PID"

echo ""
echo -e "${GREEN}══════════════════════════════════════${NC}"
echo -e "${GREEN}  BE Unlimited ERP — Running!${NC}"
echo -e "${GREEN}══════════════════════════════════════${NC}"
echo ""
echo "  🌐 Frontend:    http://localhost:3000"
echo "  🔌 Backend API: http://localhost:8000"
echo "  🚀 Demo Server: http://localhost:8001"
echo "  📋 API Docs:    http://localhost:8000/api/docs"
echo "  🚀 Demo Login:  http://localhost:8001"
echo ""
echo "  Demo Accounts (كلمة السر: demo2026):"
echo "  - مجموعة النيل للتوزيع   → admin"
echo "  - مستشفى النور             → doctor"
echo "  - شركة الدلتا للمقاولات  → pm"
echo "  - مصنع الأمل               → plant"
echo ""
echo "  اضغط Ctrl+C لإيقاف كل شيء"
echo ""

# Wait for all
wait $BACKEND_PID $DEMO_PID $FRONTEND_PID
STARTEOF
chmod +x "$INSTALL_DIR/start.sh"
ok "start.sh جاهز"

# === start-backend.sh ===
cat > "$INSTALL_DIR/start-backend.sh" << 'EOF'
#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR/app"
source venv/bin/activate
echo "🔌 Backend API: http://localhost:8000"
echo "📋 API Docs:    http://localhost:8000/api/docs"
uvicorn main_complete:app --host 0.0.0.0 --port 8000 --reload
EOF
chmod +x "$INSTALL_DIR/start-backend.sh"

# === start-demo.sh ===
cat > "$INSTALL_DIR/start-demo.sh" << 'EOF'
#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR/demo-app"
source venv_demo/bin/activate 2>/dev/null || source venv/bin/activate 2>/dev/null || true
echo "🚀 Demo Server: http://localhost:8001"
echo "   Login: admin / demo2026"
uvicorn main:app --host 0.0.0.0 --port 8001 --reload
EOF
chmod +x "$INSTALL_DIR/start-demo.sh"

# === start-frontend.sh ===
cat > "$INSTALL_DIR/start-frontend.sh" << 'EOF'
#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR/frontend-app"
echo "🌐 Frontend: http://localhost:3000"
npm run dev
EOF
chmod +x "$INSTALL_DIR/start-frontend.sh"

# === stop.sh ===
cat > "$INSTALL_DIR/stop.sh" << 'EOF'
#!/bin/bash
echo "Stopping BE Unlimited ERP..."
pkill -f "uvicorn main" 2>/dev/null && echo "✅ Backends stopped" || echo "No backends running"
pkill -f "vite"         2>/dev/null && echo "✅ Frontend stopped" || echo "No frontend running"
echo "Done."
EOF
chmod +x "$INSTALL_DIR/stop.sh"
ok "stop.sh جاهز"

# ════════════════════════════════════════════════════════
#  STEP 10 — Website files
# ════════════════════════════════════════════════════════
step "إعداد الموقع والمبيعات"

# Copy website to a simple serve dir
mkdir -p "$INSTALL_DIR/website-serve"
[[ -f "$INSTALL_DIR/website/be-unlimited-website.html" ]] && \
  cp "$INSTALL_DIR/website/be-unlimited-website.html" "$INSTALL_DIR/website-serve/index.html" && \
  ok "Company website جاهز"

[[ -f "$INSTALL_DIR/website/be-unlimited-landing.html" ]] && \
  cp "$INSTALL_DIR/website/be-unlimited-landing.html" "$INSTALL_DIR/website-serve/landing.html" && \
  ok "Landing page جاهز"

[[ -f "$INSTALL_DIR/sales-kit/be-unlimited-sales-kit.html" ]] && \
  cp "$INSTALL_DIR/sales-kit/be-unlimited-sales-kit.html" "$INSTALL_DIR/website-serve/sales-kit.html" && \
  ok "Sales kit جاهز"

cat > "$INSTALL_DIR/serve-website.sh" << 'EOF'
#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR/website-serve"
echo "🌐 Company Website: http://localhost:9000"
echo "   index.html  → الموقع الرسمي"
echo "   landing.html → Landing Page"
echo "   sales-kit.html → Sales Kit"
python3 -m http.server 9000
EOF
chmod +x "$INSTALL_DIR/serve-website.sh"
ok "serve-website.sh جاهز"

# ════════════════════════════════════════════════════════
#  FINAL SUMMARY
# ════════════════════════════════════════════════════════

echo ""
echo -e "${GREEN}╔═══════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║   ✅ التثبيت مكتمل بنجاح!               ║${NC}"
echo -e "${GREEN}╚═══════════════════════════════════════════╝${NC}"
echo ""
echo -e "${BOLD}للتشغيل الكامل:${NC}"
echo "  ./start.sh"
echo ""
echo -e "${BOLD}أو تشغيل كل جزء منفرداً:${NC}"
echo "  ./start-backend.sh   → Backend API (port 8000)"
echo "  ./start-demo.sh      → Demo Server (port 8001)"
echo "  ./start-frontend.sh  → Frontend    (port 3000)"
echo "  ./serve-website.sh   → Website     (port 9000)"
echo ""
echo -e "${BOLD}للإيقاف:${NC}"
echo "  ./stop.sh"
echo ""
echo -e "${BOLD}📁 هيكل المشروع:${NC}"
echo "  app/            ← Backend API + Accounting + AI"
echo "  demo-app/       ← Demo Server"
echo "  frontend-app/   ← React Frontend"
echo "  website-serve/  ← الموقع + Landing + Sales Kit"
echo ""
echo -e "${YELLOW}⚠️  تذكر: عدّل app/.env قبل التشغيل${NC}"
echo ""
