"""
شجرة الحسابات الافتراضية — مصممة للشركات المصرية
تتوافق مع:
- معايير المحاسبة المصرية
- متطلبات هيئة الضرائب المصرية
- متطلبات الفاتورة الإلكترونية

تُنشأ تلقائياً عند تسجيل شركة جديدة.
"""

from typing import List, Dict, Any

DEFAULT_CHART_OF_ACCOUNTS: List[Dict[str, Any]] = [

    # ══════════════════════════════════════════════════════
    #  1 — الأصول (ASSETS)
    # ══════════════════════════════════════════════════════
    {"code": "1000", "name_ar": "الأصول",                    "name_en": "Assets",              "type": "asset",    "is_posting": False, "level": 1},

    # الأصول المتداولة
    {"code": "1100", "name_ar": "الأصول المتداولة",          "name_en": "Current Assets",       "type": "asset",    "is_posting": False, "level": 2, "parent": "1000"},
    {"code": "1110", "name_ar": "الصندوق",                   "name_en": "Cash on Hand",         "type": "asset",    "category": "cash",        "level": 3, "parent": "1100"},
    {"code": "1120", "name_ar": "البنك — الحساب الجاري",     "name_en": "Bank — Current",       "type": "asset",    "category": "bank",        "level": 3, "parent": "1100"},
    {"code": "1121", "name_ar": "البنك — حساب التوفير",      "name_en": "Bank — Savings",       "type": "asset",    "category": "bank",        "level": 3, "parent": "1100"},
    {"code": "1130", "name_ar": "العملاء / ذمم مدينة",       "name_en": "Accounts Receivable",  "type": "asset",    "category": "receivable",  "level": 3, "parent": "1100"},
    {"code": "1131", "name_ar": "أوراق القبض",                "name_en": "Notes Receivable",     "type": "asset",    "category": "receivable",  "level": 3, "parent": "1100"},
    {"code": "1140", "name_ar": "المخزون",                   "name_en": "Inventory",            "type": "asset",    "category": "inventory",   "level": 3, "parent": "1100"},
    {"code": "1141", "name_ar": "مواد خام",                  "name_en": "Raw Materials",        "type": "asset",    "category": "inventory",   "level": 3, "parent": "1100"},
    {"code": "1142", "name_ar": "إنتاج تحت التشغيل",         "name_en": "Work In Progress",     "type": "asset",    "category": "inventory",   "level": 3, "parent": "1100"},
    {"code": "1143", "name_ar": "منتجات تامة",               "name_en": "Finished Goods",       "type": "asset",    "category": "inventory",   "level": 3, "parent": "1100"},
    {"code": "1150", "name_ar": "مصروفات مدفوعة مقدماً",     "name_en": "Prepaid Expenses",     "type": "asset",    "level": 3, "parent": "1100"},
    {"code": "1160", "name_ar": "ضريبة القيمة المضافة — مسترد","name_en": "VAT Receivable",     "type": "asset",    "category": "tax_payable", "level": 3, "parent": "1100"},
    {"code": "1170", "name_ar": "سلف الموظفين",              "name_en": "Employee Advances",    "type": "asset",    "level": 3, "parent": "1100"},
    {"code": "1180", "name_ar": "مدينون متنوعون",            "name_en": "Other Receivables",    "type": "asset",    "level": 3, "parent": "1100"},

    # الأصول الثابتة
    {"code": "1200", "name_ar": "الأصول الثابتة",            "name_en": "Fixed Assets",         "type": "asset",    "is_posting": False, "level": 2, "parent": "1000"},
    {"code": "1210", "name_ar": "أراضي",                     "name_en": "Land",                 "type": "asset",    "category": "fixed_asset", "level": 3, "parent": "1200"},
    {"code": "1220", "name_ar": "مباني",                     "name_en": "Buildings",            "type": "asset",    "category": "fixed_asset", "level": 3, "parent": "1200"},
    {"code": "1221", "name_ar": "مجمع اهتلاك المباني",       "name_en": "Acc. Dep. Buildings",  "type": "asset",    "level": 3, "parent": "1200"},
    {"code": "1230", "name_ar": "آلات ومعدات",               "name_en": "Machinery & Equipment","type": "asset",    "category": "fixed_asset", "level": 3, "parent": "1200"},
    {"code": "1231", "name_ar": "مجمع اهتلاك الآلات",        "name_en": "Acc. Dep. Machinery",  "type": "asset",    "level": 3, "parent": "1200"},
    {"code": "1240", "name_ar": "سيارات ومركبات",            "name_en": "Vehicles",             "type": "asset",    "category": "fixed_asset", "level": 3, "parent": "1200"},
    {"code": "1241", "name_ar": "مجمع اهتلاك السيارات",      "name_en": "Acc. Dep. Vehicles",   "type": "asset",    "level": 3, "parent": "1200"},
    {"code": "1250", "name_ar": "أجهزة وحاسبات",            "name_en": "IT Equipment",         "type": "asset",    "category": "fixed_asset", "level": 3, "parent": "1200"},
    {"code": "1251", "name_ar": "مجمع اهتلاك الأجهزة",       "name_en": "Acc. Dep. IT Equip",   "type": "asset",    "level": 3, "parent": "1200"},
    {"code": "1260", "name_ar": "أصول غير ملموسة",           "name_en": "Intangible Assets",    "type": "asset",    "level": 3, "parent": "1200"},

    # ══════════════════════════════════════════════════════
    #  2 — الخصوم (LIABILITIES)
    # ══════════════════════════════════════════════════════
    {"code": "2000", "name_ar": "الخصوم",                    "name_en": "Liabilities",          "type": "liability","is_posting": False, "level": 1},

    # الخصوم المتداولة
    {"code": "2100", "name_ar": "الخصوم المتداولة",          "name_en": "Current Liabilities",  "type": "liability","is_posting": False, "level": 2, "parent": "2000"},
    {"code": "2110", "name_ar": "الموردون / ذمم دائنة",      "name_en": "Accounts Payable",     "type": "liability","category": "payable",     "level": 3, "parent": "2100"},
    {"code": "2111", "name_ar": "أوراق الدفع",               "name_en": "Notes Payable",        "type": "liability","category": "payable",     "level": 3, "parent": "2100"},
    {"code": "2120", "name_ar": "ضريبة القيمة المضافة — محصلة","name_en": "VAT Payable",       "type": "liability","category": "tax_payable", "level": 3, "parent": "2100"},
    {"code": "2121", "name_ar": "ضريبة الدخل المستحقة",      "name_en": "Income Tax Payable",   "type": "liability","category": "tax_payable", "level": 3, "parent": "2100"},
    {"code": "2122", "name_ar": "ضريبة الخصم والإضافة",      "name_en": "Withholding Tax",      "type": "liability","category": "tax_payable", "level": 3, "parent": "2100"},
    {"code": "2130", "name_ar": "رواتب مستحقة",              "name_en": "Accrued Salaries",     "type": "liability","level": 3, "parent": "2100"},
    {"code": "2131", "name_ar": "تأمينات اجتماعية مستحقة",  "name_en": "Social Insurance",     "type": "liability","level": 3, "parent": "2100"},
    {"code": "2140", "name_ar": "دائنون متنوعون",            "name_en": "Other Payables",       "type": "liability","level": 3, "parent": "2100"},
    {"code": "2150", "name_ar": "إيرادات مقدمة",             "name_en": "Deferred Revenue",     "type": "liability","level": 3, "parent": "2100"},
    {"code": "2160", "name_ar": "قروض قصيرة الأجل",          "name_en": "Short-term Loans",     "type": "liability","level": 3, "parent": "2100"},

    # الخصوم طويلة الأجل
    {"code": "2200", "name_ar": "الخصوم طويلة الأجل",        "name_en": "Long-term Liabilities","type": "liability","is_posting": False, "level": 2, "parent": "2000"},
    {"code": "2210", "name_ar": "قروض بنكية طويلة الأجل",    "name_en": "Long-term Bank Loans", "type": "liability","level": 3, "parent": "2200"},
    {"code": "2220", "name_ar": "التزامات الإيجار التمويلي", "name_en": "Finance Lease Liab.", "type": "liability","level": 3, "parent": "2200"},

    # ══════════════════════════════════════════════════════
    #  3 — حقوق الملكية (EQUITY)
    # ══════════════════════════════════════════════════════
    {"code": "3000", "name_ar": "حقوق الملكية",              "name_en": "Equity",               "type": "equity",   "is_posting": False, "level": 1},
    {"code": "3100", "name_ar": "رأس المال المدفوع",          "name_en": "Paid-in Capital",      "type": "equity",   "category": "capital",          "level": 2, "parent": "3000"},
    {"code": "3200", "name_ar": "الاحتياطيات",               "name_en": "Reserves",             "type": "equity",   "level": 2, "parent": "3000"},
    {"code": "3210", "name_ar": "الاحتياطي القانوني",         "name_en": "Legal Reserve",        "type": "equity",   "level": 3, "parent": "3200"},
    {"code": "3300", "name_ar": "الأرباح المرحلة",            "name_en": "Retained Earnings",    "type": "equity",   "category": "retained_earnings", "level": 2, "parent": "3000"},
    {"code": "3400", "name_ar": "صافي ربح / خسارة السنة",    "name_en": "Net Income / Loss",    "type": "equity",   "level": 2, "parent": "3000"},

    # ══════════════════════════════════════════════════════
    #  4 — الإيرادات (REVENUE)
    # ══════════════════════════════════════════════════════
    {"code": "4000", "name_ar": "الإيرادات",                 "name_en": "Revenue",              "type": "revenue",  "is_posting": False, "level": 1},
    {"code": "4100", "name_ar": "إيرادات المبيعات",          "name_en": "Sales Revenue",        "type": "revenue",  "is_posting": False, "level": 2, "parent": "4000"},
    {"code": "4110", "name_ar": "مبيعات منتجات",             "name_en": "Product Sales",        "type": "revenue",  "category": "sales_revenue", "level": 3, "parent": "4100"},
    {"code": "4120", "name_ar": "مبيعات خدمات",              "name_en": "Service Revenue",      "type": "revenue",  "category": "sales_revenue", "level": 3, "parent": "4100"},
    {"code": "4130", "name_ar": "مردودات المبيعات",          "name_en": "Sales Returns",        "type": "revenue",  "level": 3, "parent": "4100"},
    {"code": "4140", "name_ar": "خصم مسموح به",              "name_en": "Sales Discounts",      "type": "revenue",  "level": 3, "parent": "4100"},
    {"code": "4200", "name_ar": "إيرادات أخرى",              "name_en": "Other Revenue",        "type": "revenue",  "is_posting": False, "level": 2, "parent": "4000"},
    {"code": "4210", "name_ar": "إيرادات فوائد بنكية",       "name_en": "Bank Interest Income", "type": "revenue",  "category": "other_revenue", "level": 3, "parent": "4200"},
    {"code": "4220", "name_ar": "إيرادات متنوعة",            "name_en": "Miscellaneous Income", "type": "revenue",  "category": "other_revenue", "level": 3, "parent": "4200"},
    {"code": "4230", "name_ar": "أرباح بيع أصول",            "name_en": "Gain on Asset Sale",   "type": "revenue",  "level": 3, "parent": "4200"},

    # ══════════════════════════════════════════════════════
    #  5 — المصروفات (EXPENSES)
    # ══════════════════════════════════════════════════════
    {"code": "5000", "name_ar": "المصروفات",                 "name_en": "Expenses",             "type": "expense",  "is_posting": False, "level": 1},

    # مصروفات التشغيل
    {"code": "5100", "name_ar": "مصروفات تشغيلية",           "name_en": "Operating Expenses",   "type": "expense",  "is_posting": False, "level": 2, "parent": "5000"},
    {"code": "5110", "name_ar": "الرواتب والأجور",            "name_en": "Salaries & Wages",     "type": "expense",  "category": "salary_expense",    "level": 3, "parent": "5100"},
    {"code": "5111", "name_ar": "مكافآت وحوافز",             "name_en": "Bonuses & Incentives", "type": "expense",  "category": "salary_expense",    "level": 3, "parent": "5100"},
    {"code": "5112", "name_ar": "تأمينات اجتماعية (حصة صاحب العمل)","name_en":"Social Insurance (Employer)","type":"expense","level":3,"parent":"5100"},
    {"code": "5120", "name_ar": "إيجار",                     "name_en": "Rent",                 "type": "expense",  "category": "operating_expense", "level": 3, "parent": "5100"},
    {"code": "5130", "name_ar": "كهرباء وماء وغاز",          "name_en": "Utilities",            "type": "expense",  "category": "operating_expense", "level": 3, "parent": "5100"},
    {"code": "5140", "name_ar": "مصروفات صيانة",             "name_en": "Maintenance",          "type": "expense",  "category": "operating_expense", "level": 3, "parent": "5100"},
    {"code": "5150", "name_ar": "مصروفات تسويق وإعلان",      "name_en": "Marketing & Advertising","type":"expense", "category": "operating_expense", "level": 3, "parent": "5100"},
    {"code": "5160", "name_ar": "مصروفات نقل وشحن",          "name_en": "Freight & Shipping",   "type": "expense",  "level": 3, "parent": "5100"},
    {"code": "5170", "name_ar": "مصروفات وقود",              "name_en": "Fuel Expenses",        "type": "expense",  "level": 3, "parent": "5100"},
    {"code": "5180", "name_ar": "مصروفات اتصالات",           "name_en": "Telecom Expenses",     "type": "expense",  "level": 3, "parent": "5100"},
    {"code": "5190", "name_ar": "مصروفات قرطاسية ومستلزمات","name_en": "Office Supplies",      "type": "expense",  "level": 3, "parent": "5100"},

    # اهتلاك
    {"code": "5200", "name_ar": "مصروفات الاهتلاك",          "name_en": "Depreciation",         "type": "expense",  "is_posting": False, "level": 2, "parent": "5000"},
    {"code": "5210", "name_ar": "اهتلاك المباني",             "name_en": "Dep. Buildings",       "type": "expense",  "category": "depreciation", "level": 3, "parent": "5200"},
    {"code": "5220", "name_ar": "اهتلاك الآلات والمعدات",    "name_en": "Dep. Machinery",       "type": "expense",  "category": "depreciation", "level": 3, "parent": "5200"},
    {"code": "5230", "name_ar": "اهتلاك السيارات",           "name_en": "Dep. Vehicles",        "type": "expense",  "category": "depreciation", "level": 3, "parent": "5200"},
    {"code": "5240", "name_ar": "اهتلاك الأجهزة والحاسبات", "name_en": "Dep. IT Equipment",    "type": "expense",  "category": "depreciation", "level": 3, "parent": "5200"},

    # مصروفات مالية
    {"code": "5300", "name_ar": "مصروفات مالية",             "name_en": "Financial Expenses",   "type": "expense",  "is_posting": False, "level": 2, "parent": "5000"},
    {"code": "5310", "name_ar": "فوائد بنكية",               "name_en": "Bank Interest Expense","type": "expense",  "level": 3, "parent": "5300"},
    {"code": "5320", "name_ar": "عمولات بنكية",              "name_en": "Bank Charges",         "type": "expense",  "level": 3, "parent": "5300"},
    {"code": "5330", "name_ar": "خسائر فروق عملة",           "name_en": "FX Losses",            "type": "expense",  "level": 3, "parent": "5300"},

    # ضرائب
    {"code": "5400", "name_ar": "مصروفات ضريبية",            "name_en": "Tax Expenses",         "type": "expense",  "is_posting": False, "level": 2, "parent": "5000"},
    {"code": "5410", "name_ar": "ضريبة دخل",                 "name_en": "Income Tax",           "type": "expense",  "category": "tax_expense", "level": 3, "parent": "5400"},

    # ══════════════════════════════════════════════════════
    #  6 — تكلفة المبيعات (COGS)
    # ══════════════════════════════════════════════════════
    {"code": "6000", "name_ar": "تكلفة المبيعات",            "name_en": "Cost of Goods Sold",   "type": "cogs",     "is_posting": False, "level": 1},
    {"code": "6100", "name_ar": "تكلفة البضاعة المباعة",     "name_en": "COGS — Merchandise",   "type": "cogs",     "level": 2, "parent": "6000"},
    {"code": "6200", "name_ar": "تكلفة الإنتاج",             "name_en": "Cost of Production",   "type": "cogs",     "level": 2, "parent": "6000"},
    {"code": "6210", "name_ar": "تكلفة المواد المستهلكة",    "name_en": "Materials Consumed",   "type": "cogs",     "level": 3, "parent": "6200"},
    {"code": "6220", "name_ar": "تكلفة العمالة المباشرة",    "name_en": "Direct Labor",         "type": "cogs",     "level": 3, "parent": "6200"},
    {"code": "6230", "name_ar": "تكاليف صناعية غير مباشرة", "name_en": "Manufacturing Overhead","type": "cogs",     "level": 3, "parent": "6200"},
]


def get_account_by_code(code: str) -> dict:
    """ابحث عن حساب بالكود"""
    return next((a for a in DEFAULT_CHART_OF_ACCOUNTS if a["code"] == code), None)


# ── Mapping مسمى للحسابات الأساسية ────────────────────────
# يُستخدم في الـ Auto-Posting Engine
SYSTEM_ACCOUNTS = {
    "cash":                  "1110",   # الصندوق
    "bank":                  "1120",   # البنك
    "receivable":            "1130",   # العملاء
    "inventory":             "1140",   # المخزون
    "vat_receivable":        "1160",   # ض.ق.م مسترد
    "payable":               "2110",   # الموردون
    "vat_payable":           "2120",   # ض.ق.م محصلة
    "withholding_tax":       "2122",   # خصم وإضافة
    "accrued_salaries":      "2130",   # رواتب مستحقة
    "social_insurance_liab": "2131",   # تأمينات مستحقة
    "sales_revenue":         "4110",   # إيرادات مبيعات
    "sales_returns":         "4130",   # مردودات
    "salaries_expense":      "5110",   # مصروف رواتب
    "social_insurance_exp":  "5112",   # تأمينات (حصة صاحب عمل)
    "cogs":                  "6100",   # تكلفة المبيعات
}
