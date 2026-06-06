# BE Unlimited ERP — AI Layer & Monitoring Guide

## هيكل الملفات

```
be-unlimited-ai/
├── requirements-ai.txt                  ← مكتبات AI
├── docker-compose.ai.yml                ← Prometheus + Grafana + Flower
├── monitoring/
│   └── prometheus.yml                   ← Prometheus config
└── app/
    ├── ai_main.py                       ← يجمع كل AI routers
    ├── ai/
    │   ├── forecasting/
    │   │   └── sales_forecasting.py     ← ⭐ توقع المبيعات
    │   │       ├── Statistical Model    ← Moving Average + Seasonality
    │   │       ├── Prophet (optional)   ← Facebook Time Series
    │   │       └── XGBoost (optional)   ← Feature-based ML
    │   ├── anomaly/
    │   │   └── anomaly_detection.py     ← ⭐ كشف الشذوذ
    │   │       ├── InventoryIntelligence← توقع نفاد المخزون
    │   │       └── AnomalyDetector      ← فحص 6 أنواع شذوذ
    │   └── assistant/
    │       └── erp_assistant.py         ← ⭐ المساعد الذكي
    │           ├── ERPDataService       ← طبقة الأمان (AI → Service → DB)
    │           ├── IntentParser         ← فهم سؤال المستخدم
    │           ├── ERPAssistant         ← Claude API integration
    │           └── SmartAlertsEngine    ← تنبيهات استباقية
    └── monitoring/
        └── monitoring.py                ← ⭐ Prometheus + Sentry + Health
            ├── MetricsCollector         ← جمع المقاييس
            ├── MonitoringMiddleware     ← middleware للـ FastAPI
            ├── HealthCheckService       ← DB + Redis + Celery
            └── HTTP Endpoints           ← /metrics, /health, /stats
```

---

## AI Endpoints الكاملة

### توقع المبيعات
| Endpoint | الوصف |
|----------|-------|
| `GET /ai/sales/forecast?horizon_days=30` | توقع المبيعات 30 يوم |
| `GET /ai/sales/forecast?demo=true` | بيانات تجريبية للعرض |
| `GET /ai/sales/weekly-pattern` | نمط المبيعات الأسبوعي |

### ذكاء المخزون
| Endpoint | الوصف |
|----------|-------|
| `GET /ai/inventory/reorder-suggestions` | منتجات تحتاج إعادة طلب |
| `GET /ai/inventory/product/{id}/analysis` | تحليل منتج واحد |
| `GET /ai/inventory/slow-moving?days=60` | منتجات راكدة |

### كشف الشذوذ المحاسبي
| Endpoint | الوصف |
|----------|-------|
| `GET /ai/anomaly/scan?days=30` | فحص شامل |
| `GET /ai/anomaly/scan?severity=critical` | الحرج فقط |
| `GET /ai/anomaly/expense-analysis` | تحليل ارتفاع المصروفات |

### المساعد الذكي
| Endpoint | الوصف |
|----------|-------|
| `POST /ai/assistant/ask` | اسأل أي سؤال عن شركتك |
| `GET /ai/assistant/quick-summary` | ملخص سريع للمؤشرات |

### التنبيهات الذكية
| Endpoint | الوصف |
|----------|-------|
| `GET /ai/alerts/smart` | كل التنبيهات الاستباقية |
| `GET /ai/alerts/cash-flow` | تحليل مخاطر السيولة |

### المراقبة
| Endpoint | الوصف |
|----------|-------|
| `GET /monitoring/metrics` | Prometheus scrape |
| `GET /monitoring/health` | فحص صحة كامل |
| `GET /monitoring/health/live` | Kubernetes liveness |
| `GET /monitoring/health/ready` | Kubernetes readiness |
| `GET /monitoring/stats` | CPU + RAM + Disk |

---

## نماذج استخدام المساعد

```python
# أمثلة أسئلة حقيقية:
questions = [
    "كام إجمالي مبيعاتنا الشهر الماضي؟",
    "أي عملاء متأخرين في السداد أكثر من 90 يوم؟",
    "المخزون عندنا على ما يرام؟",
    "السيولة النقدية كيف؟",
    "فيه منتجات على وشك تنفد؟",
    "كام موظف في إجازة النهارده؟",
    "الأسطول شغال بكفاءة؟",
]

# Response example:
{
    "answer": "📈 المبيعات (30 يوم): 1,280,000 جنيه — 386 فاتورة — محصّل: 980,000 — متبقي: 300,000",
    "context": {...},
    "model": "claude-sonnet",
    "response_time_ms": 340
}
```

---

## كشف الشذوذ — الأنواع المدعومة

| النوع | الوصف | مثال |
|-------|-------|-------|
| `unusual_amount` | مبلغ بعيد عن المتوسط (Z-Score > 3) | فاتورة 500K وسط فواتير 10K |
| `duplicate_payment` | نفس المبلغ لنفس الطرف في 3 أيام | دفع مورد مرتين |
| `excessive_discount` | خصم أعلى من 25% | خصم 40% بدون موافقة |
| `unusual_timing` | قيود بين 1-5 صباحاً | معاملة الساعة 3 فجراً |
| `expense_spike` | ارتفاع 3× في حساب مصروفات | نقل الجيزة ارتفع 320% |
| `round_numbers` | مبالغ مدورة > 10,000 | دفع 100,000 بالظبط |

---

## التنبيهات الذكية — Smart Alerts

| التنبيه | المتابعة | الشدة |
|---------|---------|-------|
| Cash Flow Risk | سيولة < شهر | critical |
| Collection Delays | > 30% من المديونية فوق 90 يوم | high |
| Payroll Risk | سيولة < رواتب عند آخر الشهر | critical |
| Tax Deadline | الإقرار خلال 5 أيام | high/medium |
| Vendor Concentration | مورد واحد > 70% من المشتريات | medium |

---

## توقع المبيعات — نماذج الـ AI

### 1. Statistical (دايماً شغال)
- Moving Average أسبوعي
- موسمية أيام الأسبوع
- معدل النمو التدريجي
- Confidence Intervals

### 2. Prophet (لو مثبت)
```bash
pip install prophet
```
- Yearly + Weekly Seasonality
- Ramadan seasonality مخصص لمصر
- Changepoint detection
- Confidence: 91%

### 3. XGBoost (لو مثبت)
```bash
pip install xgboost
```
- 13 feature متغير
- Lag features (1, 7, 14, 30 يوم)
- Rolling averages
- Confidence: 88%

---

## Monitoring Stack

### تشغيل الـ monitoring:
```bash
docker compose -f docker-compose.ai.yml up -d

# Grafana:    http://localhost:3001  (admin / admin123)
# Prometheus: http://localhost:9090
# Flower:     http://localhost:5555  (celery monitor)
```

### Prometheus Metrics المُصدَّرة:
```
be_unlimited_http_requests_total          ← طلبات API
be_unlimited_http_request_duration_seconds← وقت الاستجابة
be_unlimited_ws_connections_active        ← اتصالات WebSocket
be_unlimited_db_query_duration_seconds    ← أداء DB
be_unlimited_business_events_total        ← أحداث الأعمال
be_unlimited_invoices_created_total       ← فواتير منشأة
be_unlimited_active_tenants              ← tenants نشطة
```

### Grafana Alerts المُوصى بها:
```yaml
- Error Rate > 1% → إشعار فوري
- P95 Response > 2s → تحذير
- DB Connection Lost → حرج
- Redis Disconnected → حرج
- Disk > 85% → تحذير
- CPU > 90% لـ 5 دقائق → حرج
```

---

## الإضافة لـ main.py

```python
# في main.py الرئيسي:
from app.ai_main import ai_main_router
from app.monitoring.monitoring import (
    MonitoringMiddleware, metrics_collector, init_sentry
)
from starlette.middleware.base import BaseHTTPMiddleware

# Sentry (اختياري)
init_sentry(dsn=settings.SENTRY_DSN, environment=settings.ENVIRONMENT)

# Prometheus Middleware
app.add_middleware(BaseHTTPMiddleware, dispatch=MonitoringMiddleware(app, metrics_collector))

# AI Routes
app.include_router(ai_main_router, prefix="/api/v1")
```

---

## الخطوة القادمة — المرحلة النهائية

### Landing Page + Demo System
```
- صفحة تسويقية احترافية
- Demo تفاعلي يعمل على الـ browser
- نموذج طلب العرض
- صفحة التسعير
- مقارنة مع SAP / Odoo
```

### Mobile Driver App
```
- React Native / Flutter
- GPS tracking كل 30 ثانية
- قائمة التوصيلات
- تأكيد التسليم + صورة
- Offline mode
```

### Advanced BI
```
- Drill-down reports
- Custom dashboards
- Export to Excel/PDF
- Scheduled reports بالـ email
```
