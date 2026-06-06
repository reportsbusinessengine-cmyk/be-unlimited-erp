# BE Unlimited ERP — Accounting Engine
## الدليل الكامل للمحاسبة

---

## هيكل الملفات

```
app/
├── models/
│   └── accounting_models.py        ← Database Models
│       ├── Account                 ← شجرة الحسابات
│       ├── JournalEntry            ← القيد اليومي (رأس)
│       ├── JournalLine             ← سطور القيد
│       ├── CostCenter              ← مراكز التكلفة
│       ├── FiscalPeriod            ← الفترات المالية
│       └── AccountBalance          ← أرصدة مُخزَّنة (Cache)
│
├── accounting/
│   ├── engine/
│   │   ├── chart_of_accounts.py   ← شجرة الحسابات الافتراضية (مصري)
│   │   ├── posting_engine.py      ← محرك الترحيل التلقائي ⭐
│   │   ├── cost_centers.py        ← مراكز التكلفة والميزانية
│   │   └── fixed_assets.py        ← الأصول الثابتة والاهتلاك
│   ├── statements/
│   │   └── financial_statements.py ← القوائم المالية ⭐
│   └── tax/
│       └── tax_engine.py          ← محرك الضرائب المصري ⭐
│
└── api/
    ├── accounting_router.py       ← Endpoints رئيسية
    └── accounting_main.py         ← يجمع كل الـ routers
```

---

## ✅ الـ Endpoints الكاملة

### شجرة الحسابات
| Method | Endpoint | الوصف |
|--------|----------|-------|
| POST | `/accounting/setup/default-coa` | إنشاء شجرة الحسابات الافتراضية |
| GET  | `/accounting/accounts` | عرض الحسابات |
| POST | `/accounting/accounts` | إضافة حساب جديد |

### القيود اليومية
| Method | Endpoint | الوصف |
|--------|----------|-------|
| GET  | `/accounting/journal-entries` | قائمة القيود |
| POST | `/accounting/journal-entries` | قيد يدوي جديد |
| POST | `/accounting/journal-entries/{id}/post` | ترحيل قيد |
| POST | `/accounting/journal-entries/{id}/reverse` | عكس قيد |

### القوائم المالية
| Method | Endpoint | الوصف |
|--------|----------|-------|
| GET | `/accounting/reports/trial-balance` | ميزان المراجعة |
| GET | `/accounting/reports/profit-loss` | قائمة الدخل |
| GET | `/accounting/reports/balance-sheet` | المركز المالي |
| GET | `/accounting/reports/account-ledger` | كشف حساب |
| GET | `/accounting/reports/aging` | أعمار الديون |

### الترحيل التلقائي
| Method | Endpoint | الوصف |
|--------|----------|-------|
| POST | `/accounting/post/invoice/{id}` | ترحيل فاتورة مبيعات |
| POST | `/accounting/post/payroll` | ترحيل رواتب |

### مراكز التكلفة
| Method | Endpoint | الوصف |
|--------|----------|-------|
| GET  | `/cost-centers` | كل مراكز التكلفة |
| POST | `/cost-centers` | إضافة مركز |
| PUT  | `/cost-centers/{id}/budget` | تحديث ميزانية |
| GET  | `/cost-centers/{id}/report` | تقرير فعلي vs مخطط |
| GET  | `/cost-centers/report/all` | مقارنة كل المراكز |

### الأصول الثابتة
| Method | Endpoint | الوصف |
|--------|----------|-------|
| GET  | `/fixed-assets` | قائمة الأصول |
| POST | `/fixed-assets` | إضافة أصل + قيد الشراء |
| GET  | `/fixed-assets/{id}/schedule` | جدول الاهتلاك |
| POST | `/fixed-assets/run-monthly-depreciation` | تشغيل الاهتلاك الشهري |
| POST | `/fixed-assets/{id}/dispose` | استبعاد / بيع أصل |

### الضرائب
| Method | Endpoint | الوصف |
|--------|----------|-------|
| GET | `/tax/vat/calculate` | حساب ض.ق.م |
| GET | `/tax/withholding/calculate` | خصم وإضافة |
| GET | `/tax/income-tax/employee` | ضريبة دخل موظف |
| GET | `/tax/corporate-tax` | ضريبة دخل شركات |
| GET | `/tax/vat-return` | إقرار ض.ق.م الشهري |

---

## ⭐ الـ Auto-Posting Engine — قيود تلقائية

### فاتورة مبيعات
```
Dr  1130  العملاء              × الإجمالي
    Cr  4110  إيرادات مبيعات      × الأساس
    Cr  2120  ض.ق.م محصلة         × الضريبة

Dr  6100  تكلفة المبيعات       × التكلفة
    Cr  1140  المخزون              × التكلفة
```

### فاتورة مشتريات
```
Dr  1140  المخزون              × الأساس
Dr  1160  ض.ق.م مسترد           × الضريبة
    Cr  2110  الموردون             × الإجمالي
```

### رواتب شهرية
```
Dr  5110  الرواتب والأجور       × الإجمالي
Dr  5112  تأمينات (حصة صاحب عمل) × حصة الشركة
    Cr  2130  رواتب مستحقة        × الصافي
    Cr  2131  تأمينات مستحقة      × الإجمالي
    Cr  2121  ضريبة دخل مستحقة   × الضريبة
```

### اهتلاك شهري
```
Dr  5210/5220/5230/5240  مصروف اهتلاك    × القسط
    Cr  1221/1231/1241/1251  مجمع اهتلاك  × القسط
```

---

## قواعد القيد المزدوج

```python
# كل قيد يمر بـ 3 تحققات:

# 1. التوازن
assert sum(debit) == sum(credit)

# 2. لا سطور بمبالغ صفر
assert all(line.debit > 0 or line.credit > 0 for line in lines)

# 3. لا سطر مدين ودائن في نفس الوقت
assert all(not (line.debit > 0 and line.credit > 0) for line in lines)
```

---

## شجرة الحسابات الافتراضية

```
1xxx — الأصول
  1100  الأصول المتداولة
    1110  الصندوق
    1120  البنك
    1130  العملاء
    1140  المخزون
    1160  ض.ق.م مسترد
  1200  الأصول الثابتة
    1220  مباني + 1221 مجمع اهتلاك
    1230  آلات  + 1231 مجمع اهتلاك
    1240  سيارات + 1241 مجمع اهتلاك

2xxx — الخصوم
  2100  الخصوم المتداولة
    2110  الموردون
    2120  ض.ق.م محصلة
    2130  رواتب مستحقة
    2131  تأمينات مستحقة

3xxx — حقوق الملكية
4xxx — الإيرادات
  4110  مبيعات منتجات
  4120  مبيعات خدمات

5xxx — المصروفات
  5110  الرواتب
  5200  الاهتلاك

6xxx — تكلفة المبيعات
  6100  تكلفة البضاعة المباعة
```

---

## الضرائب المصرية المدعومة

| الضريبة | المعدل | الحساب |
|---------|--------|--------|
| ض.ق.م (VAT) | 14% | تلقائي على كل فاتورة |
| خصم وإضافة — مقاولات | 2% | عند الدفع للمورد |
| خصم وإضافة — استشارات | 10% | عند الدفع للمورد |
| خصم وإضافة — إيجار | 10% | عند الدفع |
| ضريبة دخل موظفين | شرائح 2024 | محاسبة رواتب |
| ضريبة دخل شركات | 22.5% | سنوي |

---

## الخطوة القادمة: WebSocket Layer

بعد اكتمال Accounting Engine، الخطوة هي:

```python
# WebSocket للإشعارات المباشرة
@app.websocket("/ws/{tenant_id}/{user_id}")
async def websocket_endpoint(ws: WebSocket, tenant_id: str, user_id: str):
    await manager.connect(ws, tenant_id, user_id)
    # Live: stock alerts, invoice notifications, fleet tracking
```

ثم:
- Redis Pub/Sub للـ real-time events
- Celery للـ background tasks (monthly depreciation, payroll)
- AI Layer: توقع المبيعات، Smart Alerts
