# BE Unlimited ERP — الدليل الكامل للمطورين

## هيكل المشروع الكامل

```
be-unlimited-backend/
├── main.py                          # نقطة دخول التطبيق
├── requirements.txt                 # المكتبات المطلوبة
├── docker-compose.yml               # تشغيل كامل (DB + Redis + API + Nginx)
├── Dockerfile                       # صورة Docker للـ API
├── .env.example                     # قالب متغيرات البيئة
├── alembic/                         # Database Migrations
│   ├── alembic.ini
│   └── versions/
└── app/
    ├── api/
    │   └── v1/
    │       ├── router.py            # يجمع كل الـ routers
    │       └── endpoints/
    │           ├── auth.py          # ✅ Login / Logout / Refresh / Register
    │           ├── sales.py         # ✅ الفواتير + الفاتورة الإلكترونية
    │           ├── warehouse.py     # ✅ المخازن + حركة المخزون
    │           └── hr_fleet_admin.py # ✅ HR + Payroll + Fleet + Admin
    ├── core/
    │   ├── config.py                # ✅ إعدادات من .env
    │   ├── security.py              # ✅ JWT + Bcrypt
    │   └── permissions.py           # ✅ RBAC Engine
    ├── db/
    │   ├── session.py               # ✅ Async SQLAlchemy
    │   └── base.py                  # import all models
    └── models/
        └── all_models.py            # ✅ كل الـ Database Models
```

---

## الـ API Endpoints الكاملة

### Authentication
| Method | Endpoint | الوصف | Auth |
|--------|----------|-------|------|
| POST | `/api/v1/auth/login` | تسجيل الدخول | ❌ |
| POST | `/api/v1/auth/refresh` | تجديد التوكن | Cookie |
| POST | `/api/v1/auth/logout` | تسجيل الخروج | Cookie |
| GET  | `/api/v1/auth/me` | بيانات المستخدم الحالي | ✅ |
| POST | `/api/v1/auth/register` | تسجيل شركة جديدة | ❌ |

### Sales (المبيعات)
| Method | Endpoint | الصلاحية المطلوبة |
|--------|----------|------------------|
| GET  | `/api/v1/sales/invoices` | `sales:read` |
| POST | `/api/v1/sales/invoices` | `sales:create` |
| GET  | `/api/v1/sales/invoices/{id}` | `sales:read` |
| POST | `/api/v1/sales/invoices/{id}/issue` | `sales:update` |
| POST | `/api/v1/sales/invoices/{id}/submit-eta` | `einvoice:create` |
| GET  | `/api/v1/sales/dashboard` | `sales:read` |

### Warehouse (المخازن)
| Method | Endpoint | الصلاحية |
|--------|----------|----------|
| GET  | `/api/v1/warehouse/products` | `warehouse:read` |
| POST | `/api/v1/warehouse/products` | `warehouse:create` |
| PUT  | `/api/v1/warehouse/products/{id}` | `warehouse:update` |
| GET  | `/api/v1/warehouse/stock` | `warehouse:read` |
| POST | `/api/v1/warehouse/stock/adjust` | `warehouse:update` |
| POST | `/api/v1/warehouse/stock/transfer` | `warehouse:update` |
| GET  | `/api/v1/warehouse/alerts` | `warehouse:read` |

### HR & Payroll
| Method | Endpoint | الصلاحية |
|--------|----------|----------|
| GET  | `/api/v1/hr/employees` | `hr:read` |
| POST | `/api/v1/hr/employees` | `hr:create` |
| GET  | `/api/v1/hr/employees/{id}` | `hr:read` |
| POST | `/api/v1/hr/payroll/run` | `payroll:create` |
| GET  | `/api/v1/hr/departments` | `hr:read` |

### Fleet (الأسطول)
| Method | Endpoint | الصلاحية |
|--------|----------|----------|
| GET  | `/api/v1/fleet/vehicles` | `fleet:read` |
| POST | `/api/v1/fleet/vehicles` | `fleet:create` |
| PUT  | `/api/v1/fleet/vehicles/{id}/status` | `fleet:update` |
| POST | `/api/v1/fleet/vehicles/gps` | `fleet:update` |

### Admin Panel (Super Admin فقط)
| Method | Endpoint | الوصف |
|--------|----------|-------|
| GET  | `/api/v1/admin/tenants` | كل الشركات |
| POST | `/api/v1/admin/tenants` | إضافة شركة |
| PUT  | `/api/v1/admin/tenants/{id}/activate` | تفعيل/إيقاف |
| PUT  | `/api/v1/admin/tenants/modules` | تحكم في الوحدات |
| PUT  | `/api/v1/admin/tenants/subscription` | تحديث الاشتراك |
| GET  | `/api/v1/admin/analytics` | إحصائيات النظام |

---

## الـ RBAC Roles

| الدور | الصلاحيات |
|-------|-----------|
| `super_admin` | كل شيء (BE Unlimited فقط) |
| `admin` | كل شيء داخل الشركة |
| `manager` | قراءة + إنشاء + تعديل (بدون حذف وبدون HR) |
| `accountant` | الحسابات + الفاتورة الإلكترونية + التقارير |
| `sales_rep` | المبيعات + CRM |
| `warehouse_mgr` | المخازن فقط |
| `hr_officer` | HR + Payroll |
| `fleet_driver` | قراءة + تحديث الأسطول فقط |
| `viewer` | قراءة فقط |

---

## الـ Multi-Tenancy

كل سطر في قاعدة البيانات مرتبط بـ `tenant_id`.
الـ API تتحقق تلقائياً أن المستخدم يرى بيانات شركته فقط.

```
شركة A → tenant_id: "uuid-a" → بياناتها محمية
شركة B → tenant_id: "uuid-b" → لا تستطيع رؤية بيانات A أبداً
```

---

## تشغيل المشروع

### 1. محلياً (Development)
```bash
# نسخ المتغيرات
cp .env.example .env
# تعديل .env بقيم حقيقية

# تثبيت المكتبات
pip install -r requirements.txt

# تشغيل قاعدة البيانات
docker run -d --name pg -e POSTGRES_PASSWORD=pass -p 5432:5432 postgres:16

# إنشاء الجداول
python -c "
import asyncio
from app.db.session import engine, Base
from app.models import all_models
asyncio.run(Base.metadata.create_all(engine))
"

# تشغيل الـ API
uvicorn main:app --reload --port 8000
```

### 2. Production (Docker)
```bash
cp .env.example .env
# عدّل .env

docker compose up -d

# الـ API على: http://localhost:8000
# Swagger docs: http://localhost:8000/api/docs
```

---

## الأمان — Security Checklist

- [x] **Bcrypt** — كل كلمات السر مشفرة، لا يُحفظ النص الصريح أبداً
- [x] **JWT** — Access Token (30 دقيقة) + Refresh Token (7 أيام)
- [x] **httpOnly Cookie** — الـ refresh token في cookie آمن
- [x] **Token Revocation** — الـ refresh tokens مسجلة في DB وقابلة للإلغاء
- [x] **Brute Force Protection** — قفل الحساب بعد 5 محاولات فاشلة
- [x] **RBAC** — كل endpoint محمي بصلاحية محددة
- [x] **Tenant Isolation** — عزل تام بين الشركات
- [x] **Audit Log** — كل عملية مسجلة (من؟ ماذا؟ متى؟)
- [x] **No UUID Guessing** — UUID v4 للـ primary keys
- [ ] **HTTPS** — يجب تفعيله في Nginx في production
- [ ] **Rate Limiting** — يكتمل بربط Redis
- [ ] **2FA** — للمرحلة القادمة

---

## الخطوات القادمة

### المرحلة الثانية (المحاسبة)
- Chart of Accounts كاملة
- القيود اليومية (Journal Entries)
- ميزان المراجعة
- قائمة الدخل + الميزانية العمومية

### المرحلة الثالثة (WebSocket + Real-time)
```python
# إضافة WebSocket للإشعارات المباشرة
@app.websocket("/ws/{tenant_id}")
async def websocket_endpoint(websocket: WebSocket, tenant_id: str):
    await manager.connect(websocket, tenant_id)
    # Live fleet tracking, stock alerts, notifications
```

### المرحلة الرابعة (AI Layer)
- تكامل مع Claude API لتحليل المبيعات
- توقع الطلب على المخزون
- اكتشاف الشذوذ في الحسابات
- مساعد ذكاء اصطناعي عربي
