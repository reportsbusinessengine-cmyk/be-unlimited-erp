# BE Unlimited ERP — Real-Time Infrastructure Guide

## هيكل الملفات

```
be-unlimited-realtime/
├── main_complete.py                    ← نقطة دخول كاملة (API + WS + Workers)
├── docker-compose.full.yml             ← كل الخدمات (DB + Redis + API + Celery + Nginx)
├── nginx/nginx.conf                    ← Nginx مع WebSocket support
└── app/
    ├── events/
    │   └── event_bus.py               ← ⭐ Event Bus (Redis Pub/Sub)
    │       ├── EventType              ← 40+ نوع حدث
    │       ├── Event                  ← الـ Schema الموحد
    │       ├── Events (Factory)       ← helpers لإنشاء events جاهزة
    │       └── EventBus              ← النشر والاستقبال عبر Redis
    ├── websocket/
    │   ├── manager.py                ← ⭐ WebSocket Connection Manager
    │   │   ├── ConnectedClient       ← بيانات كل اتصال
    │   │   └── WebSocketManager      ← broadcast, route, heartbeat
    │   └── endpoints.py              ← ⭐ WebSocket Endpoints
    │       ├── /ws/{tenant}/{user}   ← اتصال المستخدم
    │       └── /ws/admin/monitor     ← Super Admin monitor
    ├── notifications/
    │   └── notification_service.py   ← ⭐ مركز الإشعارات
    │       ├── NotificationService   ← WS + DB + Email
    │       └── HTTP API              ← قراءة/تعليم/حذف إشعارات
    ├── workers/
    │   ├── background_workers.py     ← ⭐ Celery Tasks
    │   │   ├── كل 5 دقائق           ← تحديث KPIs
    │   │   ├── كل ساعة              ← فحص المخزون
    │   │   ├── كل يوم               ← فواتير متأخرة + اشتراكات
    │   │   ├── أول الشهر            ← اهتلاك شهري
    │   │   ├── 10 الشهر             ← تذكير ض.ق.م
    │   │   ├── كل دقيقة             ← انتهاء موافقات
    │   │   └── كل 30 دقيقة          ← صيانة الأسطول
    │   ├── approval_engine.py        ← ⭐ Approval Matrix
    │   │   ├── ApprovalRule          ← قواعد موافقة مرنة
    │   │   ├── ApprovalRequest       ← طلب موافقة
    │   │   ├── ApprovalAction        ← إجراء كل خطوة
    │   │   └── ApprovalEngine        ← محرك المعالجة
    │   └── fleet_tracking.py         ← ⭐ تتبع الأسطول المباشر
    │       ├── VehicleGPSLog         ← سجل كل نقطة GPS
    │       ├── GeoFence              ← مناطق جغرافية
    │       ├── DeliveryOrder         ← أوامر التوصيل
    │       └── FleetTrackingService  ← منطق التتبع
    └── realtime_main.py              ← يجمع كل شيء
```

---

## تدفق الحدث — Event Flow

```
[أي Module]
    ↓  publish_event(Events.invoice_posted(...))
[Event Bus — Redis Pub/Sub]
    ↓  Channel: be_unlimited:{tenant_id}:events
[Notification Service — يستمع لكل channels]
    ↓  notify(event)
    ├── WebSocket Manager → كل المتصلين المؤهلين
    ├── Database → إشعار محفوظ للغير متصلين
    └── Email → للأحداث الحرجة
```

---

## WebSocket Protocol

### الاتصال
```
ws://api/api/v1/ws/{tenant_id}/{user_id}?token={ACCESS_JWT}
```

### رسائل من الـ Server
```json
// حدث عادي
{"type": "event", "event_type": "accounting.invoice_posted",
 "severity": "success", "title": "فاتورة جديدة",
 "message": "INV-2026-00042 — 48,600 جنيه", "icon": "🧾", "payload": {...}}

// تحديث KPIs
{"type": "kpi_update", "kpis": {"revenue_month": 320000, "invoices_today": 48}, "timestamp": "..."}

// مواقع الأسطول
{"type": "fleet_positions", "vehicles": [{"vehicle_code": "TRK-01", "lat": 30.0, "lng": 31.2}]}

// تحديث مخزون
{"type": "stock_update", "updates": [{"sku": "SKU-001", "qty": 12}]}

// Ping
{"type": "ping", "ts": "2026-05-12T10:00:00Z"}
```

### رسائل من الـ Client
```json
// Pong
{"type": "pong"}

// طلب تاريخ الإشعارات
{"type": "get_history", "limit": 20}

// Subscribe لأحداث معينة فقط
{"type": "subscribe", "event_types": ["fleet.gps_update", "warehouse.stock_critical"]}
```

---

## Approval Matrix — أمثلة

```python
# قاعدة: فاتورة > 100,000 جنيه تحتاج مدير ثم محاسب
{
    "document_type": "sale_invoice",
    "condition_type": "amount_gt",
    "condition_value": 100000,
    "steps": [
        {"step": 1, "role": "manager",    "label": "مدير المبيعات",  "timeout_hours": 24},
        {"step": 2, "role": "accountant", "label": "المدير المالي",  "timeout_hours": 48},
    ]
}

# قاعدة: أمر شراء > 50,000 يحتاج 3 موافقات
{
    "document_type": "purchase_order",
    "condition_type": "amount_gt",
    "condition_value": 50000,
    "steps": [
        {"step": 1, "role": "manager",    "label": "مدير القسم",    "timeout_hours": 12},
        {"step": 2, "role": "accountant", "label": "المحاسب الأول", "timeout_hours": 24},
        {"step": 3, "role": "admin",      "label": "المدير العام",  "timeout_hours": 48},
    ]
}

# قاعدة: الرواتب دايماً تحتاج HR ثم Finance
{
    "document_type": "payroll",
    "condition_type": "always",
    "steps": [
        {"step": 1, "role": "hr_officer", "label": "مسؤول HR",    "timeout_hours": 24},
        {"step": 2, "role": "accountant", "label": "مسؤول مالي", "timeout_hours": 24},
    ]
}
```

---

## Celery Background Tasks

| المهمة | الجدول | الوصف |
|--------|--------|-------|
| `update_kpis_all_tenants` | كل 5 دقائق | تحديث KPIs → WebSocket |
| `check_stock_alerts` | كل ساعة | مخزون حرج/منخفض |
| `check_overdue_invoices` | 8 صباحاً يومياً | فواتير متأخرة |
| `check_subscriptions` | 9 صباحاً يومياً | اشتراكات قاربت على الانتهاء |
| `run_monthly_depreciation` | 1 الشهر - 1 صباحاً | اهتلاك تلقائي |
| `vat_return_reminder` | 10 الشهر - 9 صباحاً | تذكير ض.ق.م |
| `expire_pending_approvals` | كل دقيقة | انتهاء مهلة الموافقات |
| `check_fleet_maintenance` | كل 30 دقيقة | صيانة المركبات |

---

## التشغيل

```bash
# تشغيل كل شيء
docker compose -f docker-compose.full.yml up -d

# أو تشغيل يدوي
# API
uvicorn main_complete:app --reload --port 8000

# Celery Worker
celery -A app.workers.background_workers.celery_app worker --loglevel=info

# Celery Beat (Scheduler)
celery -A app.workers.background_workers.celery_app beat --loglevel=info
```

---

## الخطوة القادمة — AI Layer

```python
# تكامل مع Claude API
@router.get("/ai/sales-forecast")
async def sales_forecast(months: int = 3, user = Depends(...)):
    response = await anthropic_client.messages.create(
        model="claude-opus-4-5",
        messages=[{
            "role": "user",
            "content": f"بناءً على بيانات المبيعات التالية: {sales_data}، توقع المبيعات للـ {months} أشهر القادمة"
        }]
    )
    return {"forecast": response.content[0].text}

# Smart Stock Alerts
@router.get("/ai/reorder-suggestions")
async def reorder_suggestions(user = Depends(...)):
    # يحلل معدل الاستهلاك ويقترح كميات إعادة الطلب
    ...

# Anomaly Detection في الحسابات
@router.get("/ai/accounting-anomalies")
async def detect_anomalies(user = Depends(...)):
    # يكتشف قيوداً غير عادية أو أخطاء محاسبية محتملة
    ...
```
