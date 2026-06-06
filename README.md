# BE Unlimited ERP — دليل التثبيت الكامل

## محتويات المشروع

```
be-unlimited-full/
├── install.sh                  ← 🚀 ابدأ هنا
├── start.sh                    ← تشغيل كل شيء
├── start-backend.sh            ← Backend فقط
├── start-demo.sh               ← Demo فقط
├── start-frontend.sh           ← Frontend فقط
├── serve-website.sh            ← الموقع فقط
├── stop.sh                     ← إيقاف كل شيء
│
├── backend/                    ← Backend API (FastAPI)
│   └── be-unlimited-backend.zip
├── accounting/                 ← Accounting Engine
│   └── be-unlimited-accounting.zip
├── realtime/                   ← WebSocket + Workers
│   └── be-unlimited-realtime.zip
├── ai/                         ← AI Layer + Monitoring
│   └── be-unlimited-ai.zip
├── demo-server/                ← Demo SaaS Server
│   └── be-unlimited-demo.zip
├── frontend/                   ← React JSX Files
│   ├── BE-Unlimited-Demo.jsx
│   └── BE-Unlimited-ERP-Login.jsx
├── website/                    ← HTML Files
│   ├── be-unlimited-website.html
│   └── be-unlimited-landing.html
└── sales-kit/
    └── be-unlimited-sales-kit.html
```

---

## التثبيت السريع (5 دقائق)

### Windows
```cmd
# 1. ثبّت Python 3.11 من python.org
# 2. ثبّت Node.js 20 من nodejs.org
# 3. افتح PowerShell في مجلد المشروع
python install.py
```

### Mac / Linux
```bash
chmod +x install.sh
./install.sh
```

### بعد التثبيت — تشغيل كل شيء
```bash
./start.sh
```

---

## الـ URLs بعد التشغيل

| الخدمة | الرابط | الوصف |
|--------|--------|-------|
| Frontend | http://localhost:3000 | واجهة ERP كاملة |
| Backend API | http://localhost:8000 | REST API |
| API Docs | http://localhost:8000/api/docs | Swagger |
| Demo Server | http://localhost:8001 | Demo بيانات جاهزة |
| Website | http://localhost:9000 | موقع الشركة |

---

## Demo Accounts

| الشركة | Username | Password | القطاع |
|--------|----------|----------|--------|
| مجموعة النيل للتوزيع | `admin` | `demo2026` | توزيع |
| مستشفى النور | `doctor` | `demo2026` | مستشفى |
| شركة الدلتا للمقاولات | `pm` | `demo2026` | مقاولات |
| مصنع الأمل | `plant` | `demo2026` | تصنيع |

---

## المتطلبات

| برنامج | الإصدار | ضروري؟ |
|--------|---------|--------|
| Python | 3.10+ | ✅ |
| Node.js | 18+ | ✅ |
| Redis | 7+ | اختياري (للـ WebSocket) |
| PostgreSQL | 16 | اختياري (SQLite للتطوير) |
| Docker | 24+ | للـ Production |

---

## التثبيت اليدوي (خطوة بخطوة)

### 1. Backend
```bash
cd app/
python3 -m venv venv
source venv/bin/activate       # Linux/Mac
# venv\Scripts\activate        # Windows
pip install -r requirements.txt
cp .env.example .env
# عدّل .env
uvicorn main_complete:app --reload --port 8000
```

### 2. Demo Server
```bash
cd demo-app/
pip install fastapi uvicorn
uvicorn main:app --reload --port 8001
```

### 3. Frontend
```bash
cd frontend-app/
npm install
npm run dev
```

### 4. Website (بدون npm)
```bash
cd website-serve/
python3 -m http.server 9000
# افتح http://localhost:9000
```

---

## Production Deployment

راجع ملف: `be-unlimited-production-setup.sh`

```bash
# على Hetzner CX31 (15€/شهر)
bash be-unlimited-production-setup.sh --production
```

**الـ URLs الإنتاجية:**
- `beunlimitederp.com` → الموقع
- `demo.beunlimitederp.com` → Demo
- `api.beunlimitederp.com` → API

---

## هيكل الكود الكامل

### Backend (app/)
```
app/
├── main_complete.py           ← نقطة الدخول
├── api/v1/
│   ├── auth.py               ← Login/JWT/RBAC
│   ├── sales.py              ← المبيعات + ETA
│   ├── warehouse.py          ← المخازن
│   └── hr_fleet_admin.py     ← HR + Fleet + Admin
├── accounting/
│   ├── engine/
│   │   ├── posting_engine.py ← Auto-Posting ⭐
│   │   ├── chart_of_accounts.py
│   │   ├── cost_centers.py
│   │   └── fixed_assets.py
│   ├── statements/
│   │   └── financial_statements.py ← P&L + Balance Sheet
│   └── tax/
│       └── tax_engine.py     ← VAT + ETA
├── websocket/
│   ├── manager.py            ← WebSocket Manager
│   └── endpoints.py          ← WS Endpoints
├── events/
│   └── event_bus.py          ← Redis Pub/Sub
├── workers/
│   ├── background_workers.py ← Celery Tasks
│   ├── approval_engine.py    ← Approval Matrix
│   └── fleet_tracking.py     ← GPS + Deliveries
├── ai/
│   ├── forecasting/
│   │   └── sales_forecasting.py ← Prophet + XGBoost
│   ├── anomaly/
│   │   └── anomaly_detection.py ← كشف الشذوذ
│   └── assistant/
│       └── erp_assistant.py  ← Arabic AI Assistant
├── monitoring/
│   └── monitoring.py         ← Prometheus + Sentry
└── models/
    ├── all_models.py          ← DB Models
    └── accounting_models.py   ← Accounting Models
```

---

## الأسعار

| الخطة | السعر/شهر | المستخدمون |
|-------|-----------|------------|
| Starter | 800 ج | 5 |
| Professional | 2,200 ج | 15 |
| Enterprise | 4,500 ج | 30 |
| Enterprise Plus | مخصص | غير محدود |

---

## تواصل وعرض

- واتساب: 01000-000-000
- الموقع: beunlimitederp.com
- Demo: demo.beunlimitederp.com
