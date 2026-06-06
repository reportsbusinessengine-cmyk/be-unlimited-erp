"""
Monitoring & Observability — مراقبة النظام
==========================================
1. Prometheus Metrics   → استهلاك CPU، RAM، طلبات API
2. Grafana Dashboards   → رسوم بيانية مباشرة
3. Sentry               → تتبع الأخطاء
4. Custom Business KPIs → مؤشرات الأعمال
5. Health Checks        → فحص صحة الخوادم

يُفعَّل في main.py بإضافة middleware واحد
"""

import time
import logging
import traceback
from datetime import datetime, timezone
from typing import Optional, Dict, Any
from functools import wraps

from fastapi import FastAPI, Request, Response
from fastapi.responses import PlainTextResponse

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════
#  PROMETHEUS METRICS
# ══════════════════════════════════════════════════════════

class MetricsCollector:
    """
    جامع المقاييس — يسجل كل طلب API
    يدعم prometheus_client أو fallback بسيط
    """

    def __init__(self):
        self._using_prometheus = False
        self._fallback_metrics: Dict[str, Any] = {
            "requests_total": 0,
            "requests_by_endpoint": {},
            "requests_by_status": {},
            "response_times": [],
            "errors_total": 0,
            "ws_connections": 0,
            "active_tenants": set(),
        }
        self._init_prometheus()

    def _init_prometheus(self):
        try:
            from prometheus_client import (
                Counter, Histogram, Gauge, Summary,
                CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST
            )

            self.registry = CollectorRegistry()

            self.http_requests_total = Counter(
                "be_unlimited_http_requests_total",
                "Total HTTP requests",
                ["method", "endpoint", "status", "tenant"],
                registry=self.registry,
            )
            self.http_request_duration = Histogram(
                "be_unlimited_http_request_duration_seconds",
                "HTTP request duration",
                ["method", "endpoint"],
                buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
                registry=self.registry,
            )
            self.ws_connections_active = Gauge(
                "be_unlimited_ws_connections_active",
                "Active WebSocket connections",
                ["tenant"],
                registry=self.registry,
            )
            self.db_query_duration = Histogram(
                "be_unlimited_db_query_duration_seconds",
                "Database query duration",
                ["operation"],
                buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.5],
                registry=self.registry,
            )
            self.business_events_total = Counter(
                "be_unlimited_business_events_total",
                "Total business events",
                ["event_type", "tenant"],
                registry=self.registry,
            )
            self.invoices_total = Counter(
                "be_unlimited_invoices_created_total",
                "Total invoices created",
                ["type", "tenant"],
                registry=self.registry,
            )
            self.active_tenants_gauge = Gauge(
                "be_unlimited_active_tenants",
                "Number of active tenants",
                registry=self.registry,
            )

            self._generate_latest = generate_latest
            self._CONTENT_TYPE_LATEST = CONTENT_TYPE_LATEST
            self._using_prometheus = True
            logger.info("✅ Prometheus metrics initialized")

        except ImportError:
            logger.info("prometheus_client not installed — using fallback metrics")

    def record_request(self, method: str, endpoint: str, status: int,
                       duration: float, tenant: str = "unknown"):
        if self._using_prometheus:
            self.http_requests_total.labels(
                method=method, endpoint=endpoint,
                status=str(status), tenant=tenant
            ).inc()
            self.http_request_duration.labels(
                method=method, endpoint=endpoint
            ).observe(duration)
        else:
            self._fallback_metrics["requests_total"] += 1
            key = f"{method}:{endpoint}"
            self._fallback_metrics["requests_by_endpoint"][key] = \
                self._fallback_metrics["requests_by_endpoint"].get(key, 0) + 1
            self._fallback_metrics["response_times"].append(duration)
            if len(self._fallback_metrics["response_times"]) > 1000:
                self._fallback_metrics["response_times"] = \
                    self._fallback_metrics["response_times"][-500:]

    def record_error(self):
        if not self._using_prometheus:
            self._fallback_metrics["errors_total"] += 1

    def record_business_event(self, event_type: str, tenant: str):
        if self._using_prometheus:
            self.business_events_total.labels(
                event_type=event_type, tenant=tenant
            ).inc()

    def record_invoice(self, invoice_type: str, tenant: str):
        if self._using_prometheus:
            self.invoices_total.labels(type=invoice_type, tenant=tenant).inc()

    def set_ws_connections(self, tenant: str, count: int):
        if self._using_prometheus:
            self.ws_connections_active.labels(tenant=tenant).set(count)
        else:
            self._fallback_metrics["ws_connections"] = count

    def get_metrics_text(self) -> str:
        if self._using_prometheus:
            return self._generate_latest(self.registry).decode("utf-8")

        # Fallback metrics
        m = self._fallback_metrics
        rt = m["response_times"]
        avg_rt = sum(rt) / len(rt) if rt else 0
        return (
            f"# BE Unlimited ERP Metrics (fallback)\n"
            f"be_unlimited_requests_total {m['requests_total']}\n"
            f"be_unlimited_errors_total {m['errors_total']}\n"
            f"be_unlimited_avg_response_seconds {avg_rt:.4f}\n"
            f"be_unlimited_ws_connections {m['ws_connections']}\n"
        )


# ══════════════════════════════════════════════════════════
#  MONITORING MIDDLEWARE
# ══════════════════════════════════════════════════════════

class MonitoringMiddleware:
    def __init__(self, app, metrics: MetricsCollector):
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        status_code = 200

        async def send_wrapper(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message.get("status", 200)
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            status_code = 500
            self.metrics.record_error()
            raise exc
        finally:
            if scope["type"] == "http":
                duration = time.perf_counter() - start
                path = scope.get("path", "/")
                method = scope.get("method", "GET")

                # تبسيط المسارات (إزالة IDs)
                import re
                normalized = re.sub(r"/[0-9a-f-]{8,}(/|$)", "/{id}/", path)

                tenant = ""
                headers = dict(scope.get("headers", []))
                if b"x-tenant-id" in headers:
                    tenant = headers[b"x-tenant-id"].decode()

                self.metrics.record_request(method, normalized, status_code, duration, tenant)


# ══════════════════════════════════════════════════════════
#  SENTRY INTEGRATION
# ══════════════════════════════════════════════════════════

def init_sentry(dsn: Optional[str] = None, environment: str = "production"):
    """تفعيل Sentry لتتبع الأخطاء"""
    if not dsn:
        logger.info("Sentry DSN not configured — error tracking disabled")
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

        sentry_sdk.init(
            dsn=dsn,
            environment=environment,
            integrations=[
                FastApiIntegration(transaction_style="endpoint"),
                SqlalchemyIntegration(),
            ],
            traces_sample_rate=0.1,
            profiles_sample_rate=0.1,
            send_default_pii=False,
        )
        logger.info(f"✅ Sentry initialized (env: {environment})")
        return True
    except ImportError:
        logger.info("sentry-sdk not installed")
        return False


# ══════════════════════════════════════════════════════════
#  HEALTH CHECK SERVICE
# ══════════════════════════════════════════════════════════

class HealthCheckService:
    async def check_all(self, db=None) -> Dict[str, Any]:
        checks = {}

        # Database
        checks["database"] = await self._check_db(db)

        # Redis
        checks["redis"] = await self._check_redis()

        # Celery
        checks["celery"] = await self._check_celery()

        overall = "healthy" if all(
            c["status"] == "ok" for c in checks.values()
        ) else "degraded"

        return {
            "status": overall,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": "4.2.1",
            "checks": checks,
        }

    async def _check_db(self, db) -> Dict:
        if db is None:
            return {"status": "unknown"}
        try:
            from sqlalchemy import text
            await db.execute(text("SELECT 1"))
            return {"status": "ok", "latency_ms": 0}
        except Exception as e:
            return {"status": "error", "error": str(e)[:100]}

    async def _check_redis(self) -> Dict:
        try:
            from app.events.event_bus import get_event_bus
            bus = get_event_bus()
            if bus._redis:
                await bus._redis.ping()
                return {"status": "ok"}
            return {"status": "disconnected"}
        except Exception as e:
            return {"status": "error", "error": str(e)[:100]}

    async def _check_celery(self) -> Dict:
        try:
            from app.workers.background_workers import celery_app
            inspect = celery_app.control.inspect(timeout=2)
            active = inspect.active()
            return {"status": "ok" if active is not None else "no_workers"}
        except Exception:
            return {"status": "unknown"}


# ══════════════════════════════════════════════════════════
#  GRAFANA DASHBOARD CONFIG
# ══════════════════════════════════════════════════════════

GRAFANA_DASHBOARD = {
    "title": "BE Unlimited ERP — Operations Dashboard",
    "panels": [
        {"title": "HTTP Requests/s",       "query": "rate(be_unlimited_http_requests_total[5m])"},
        {"title": "Response Time P95",     "query": "histogram_quantile(0.95, be_unlimited_http_request_duration_seconds_bucket)"},
        {"title": "Error Rate",            "query": "rate(be_unlimited_http_requests_total{status=~'5..'}[5m])"},
        {"title": "Active WS Connections", "query": "sum(be_unlimited_ws_connections_active)"},
        {"title": "Business Events/min",   "query": "rate(be_unlimited_business_events_total[1m]) * 60"},
        {"title": "Invoices Created Today","query": "increase(be_unlimited_invoices_created_total[24h])"},
        {"title": "Active Tenants",        "query": "be_unlimited_active_tenants"},
        {"title": "DB Query P99",          "query": "histogram_quantile(0.99, be_unlimited_db_query_duration_seconds_bucket)"},
    ]
}


# ══════════════════════════════════════════════════════════
#  FASTAPI ROUTER
# ══════════════════════════════════════════════════════════

from fastapi import APIRouter, Depends
from app.db.session import get_db
from sqlalchemy.ext.asyncio import AsyncSession

monitoring_router = APIRouter(prefix="/monitoring", tags=["Monitoring & Observability"])
metrics_collector = MetricsCollector()
health_service    = HealthCheckService()


@monitoring_router.get("/metrics", response_class=PlainTextResponse)
async def prometheus_metrics():
    """Prometheus scrape endpoint — /monitoring/metrics"""
    return PlainTextResponse(
        content=metrics_collector.get_metrics_text(),
        media_type="text/plain; version=0.0.4",
    )


@monitoring_router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """فحص صحة النظام الكامل"""
    return await health_service.check_all(db)


@monitoring_router.get("/health/live")
async def liveness():
    """Kubernetes liveness probe"""
    return {"status": "alive", "ts": datetime.now(timezone.utc).isoformat()}


@monitoring_router.get("/health/ready")
async def readiness(db: AsyncSession = Depends(get_db)):
    """Kubernetes readiness probe"""
    result = await health_service.check_all(db)
    status_code = 200 if result["status"] == "healthy" else 503
    return Response(
        content=str(result),
        status_code=status_code,
        media_type="application/json",
    )


@monitoring_router.get("/stats")
async def system_stats():
    """إحصائيات النظام للـ Admin"""
    import psutil
    try:
        cpu = psutil.cpu_percent(interval=0.1)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        return {
            "cpu_pct": cpu,
            "memory_pct": mem.percent,
            "memory_used_gb": round(mem.used / 1024**3, 2),
            "memory_total_gb": round(mem.total / 1024**3, 2),
            "disk_pct": disk.percent,
            "disk_free_gb": round(disk.free / 1024**3, 2),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except ImportError:
        return {"message": "psutil not installed", "timestamp": datetime.now(timezone.utc).isoformat()}


@monitoring_router.get("/grafana-config")
async def grafana_config():
    """إعدادات Grafana Dashboard"""
    return GRAFANA_DASHBOARD
