"""
WebSocket Connection Manager
==============================
يدير كل اتصالات WebSocket في النظام.

كل Client يتصل بـ:
  ws://api/ws/{tenant_id}/{user_id}?token={access_token}

الـ Manager يتحكم في:
  - قبول / رفض الاتصال (JWT verification)
  - توجيه الرسائل للـ tenants الصحيحة
  - فلترة حسب الدور (role-based)
  - Heartbeat للكشف عن الاتصالات المقطوعة
  - Graceful disconnect
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set
from dataclasses import dataclass, field

from fastapi import WebSocket, WebSocketDisconnect, status
from starlette.websockets import WebSocketState

from app.events.event_bus import Event, EventSeverity

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════
#  CONNECTED CLIENT
# ══════════════════════════════════════════════════════════

@dataclass
class ConnectedClient:
    websocket: WebSocket
    tenant_id: str
    user_id: str
    role: str
    username: str
    connected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_ping: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    subscriptions: Set[str] = field(default_factory=set)  # event types to listen for
    device_info: str = ""
    is_alive: bool = True

    @property
    def connection_key(self) -> str:
        return f"{self.tenant_id}:{self.user_id}"

    async def send(self, data: dict):
        """إرسال رسالة للـ client"""
        try:
            if self.websocket.client_state == WebSocketState.CONNECTED:
                await self.websocket.send_json(data)
                return True
        except Exception as e:
            logger.warning(f"Send failed for {self.user_id}: {e}")
            self.is_alive = False
        return False

    async def ping(self):
        """فحص أن الاتصال ما زال حياً"""
        sent = await self.send({"type": "ping", "ts": datetime.now(timezone.utc).isoformat()})
        if sent:
            self.last_ping = datetime.now(timezone.utc)
        return sent


# ══════════════════════════════════════════════════════════
#  WEBSOCKET MANAGER
# ══════════════════════════════════════════════════════════

class WebSocketManager:
    """
    المدير الرئيسي لكل اتصالات WebSocket
    Thread-safe, Multi-tenant, Role-aware
    """

    def __init__(self):
        # tenant_id → list of connected clients
        self._connections: Dict[str, List[ConnectedClient]] = {}
        self._lock = asyncio.Lock()

    # ── Connect ─────────────────────────────────────────
    async def connect(self, client: ConnectedClient):
        async with self._lock:
            if client.tenant_id not in self._connections:
                self._connections[client.tenant_id] = []
            self._connections[client.tenant_id].append(client)

        logger.info(
            f"WS Connected: {client.username} ({client.role}) "
            f"@ tenant:{client.tenant_id} "
            f"[total: {self.tenant_connection_count(client.tenant_id)}]"
        )

        # إرسال رسالة ترحيب
        await client.send({
            "type": "connected",
            "user_id": client.user_id,
            "username": client.username,
            "role": client.role,
            "tenant_id": client.tenant_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": f"مرحباً {client.username}! الاتصال المباشر نشط 🟢",
        })

    # ── Disconnect ──────────────────────────────────────
    async def disconnect(self, client: ConnectedClient):
        async with self._lock:
            if client.tenant_id in self._connections:
                self._connections[client.tenant_id] = [
                    c for c in self._connections[client.tenant_id]
                    if c.user_id != client.user_id
                ]
                if not self._connections[client.tenant_id]:
                    del self._connections[client.tenant_id]

        logger.info(f"WS Disconnected: {client.username} @ {client.tenant_id}")

    # ── Send to One User ─────────────────────────────────
    async def send_to_user(self, tenant_id: str, user_id: str, data: dict):
        clients = self._connections.get(tenant_id, [])
        for client in clients:
            if client.user_id == user_id:
                await client.send(data)

    # ── Broadcast to Tenant ──────────────────────────────
    async def broadcast_to_tenant(self, tenant_id: str, data: dict, role_filter: Optional[List[str]] = None):
        """إرسال لكل متصلي tenant، مع فلتر اختياري بالدور"""
        clients = self._connections.get(tenant_id, [])
        dead_clients = []

        for client in clients:
            if role_filter and client.role not in role_filter:
                continue
            sent = await client.send(data)
            if not sent:
                dead_clients.append(client)

        # تنظيف الاتصالات الميتة
        for dead in dead_clients:
            await self.disconnect(dead)

    # ── Route Event ──────────────────────────────────────
    async def route_event(self, event: Event):
        """
        توجيه حدث للـ clients الصحيحين
        - لو target_user_ids محدد → أرسل لهم فقط
        - لو target_roles محدد → أرسل لأصحاب الأدوار دي
        - لو الاثنين فاضيين → أرسل للكل في الـ tenant
        """
        message = self._event_to_message(event)

        if event.target_user_ids:
            for user_id in event.target_user_ids:
                await self.send_to_user(event.tenant_id, user_id, message)
        elif event.target_roles:
            await self.broadcast_to_tenant(
                event.tenant_id, message,
                role_filter=event.target_roles
            )
        else:
            await self.broadcast_to_tenant(event.tenant_id, message)

    def _event_to_message(self, event: Event) -> dict:
        """تحويل Event لرسالة WebSocket"""
        severity_colors = {
            EventSeverity.INFO:     "#38a3ff",
            EventSeverity.SUCCESS:  "#00c896",
            EventSeverity.WARNING:  "#ffaa00",
            EventSeverity.ERROR:    "#ff3d5a",
            EventSeverity.CRITICAL: "#ff0044",
        }
        return {
            "type": "event",
            "event_id": event.event_id,
            "event_type": event.event_type,
            "module": event.module,
            "severity": event.severity,
            "color": severity_colors.get(event.severity, "#38a3ff"),
            "title": event.title,
            "message": event.message,
            "icon": event.icon,
            "payload": event.payload,
            "action_url": event.action_url,
            "timestamp": event.timestamp,
        }

    # ── Broadcast KPI Update ─────────────────────────────
    async def broadcast_kpi(self, tenant_id: str, kpis: dict):
        """تحديث KPIs المباشر — يُستدعى بعد كل عملية مهمة"""
        await self.broadcast_to_tenant(tenant_id, {
            "type": "kpi_update",
            "kpis": kpis,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    # ── Broadcast Fleet GPS ──────────────────────────────
    async def broadcast_fleet_positions(self, tenant_id: str, vehicles: list):
        """تحديث مواقع كل المركبات دفعة واحدة"""
        await self.broadcast_to_tenant(tenant_id, {
            "type": "fleet_positions",
            "vehicles": vehicles,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    # ── Broadcast Stock Update ───────────────────────────
    async def broadcast_stock_update(self, tenant_id: str, updates: list):
        """تحديث كميات المخزون مباشرة"""
        await self.broadcast_to_tenant(tenant_id, {
            "type": "stock_update",
            "updates": updates,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    # ── Stats ────────────────────────────────────────────
    def tenant_connection_count(self, tenant_id: str) -> int:
        return len(self._connections.get(tenant_id, []))

    def total_connections(self) -> int:
        return sum(len(clients) for clients in self._connections.values())

    def connected_tenants(self) -> List[str]:
        return list(self._connections.keys())

    def get_tenant_users(self, tenant_id: str) -> List[dict]:
        return [
            {
                "user_id": c.user_id,
                "username": c.username,
                "role": c.role,
                "connected_at": c.connected_at.isoformat(),
                "last_ping": c.last_ping.isoformat(),
            }
            for c in self._connections.get(tenant_id, [])
        ]

    # ── Heartbeat ────────────────────────────────────────
    async def heartbeat_loop(self, interval: int = 30):
        """دورة heartbeat — يفحص الاتصالات كل 30 ثانية"""
        while True:
            await asyncio.sleep(interval)
            dead_clients = []

            for tenant_id, clients in list(self._connections.items()):
                for client in clients:
                    alive = await client.ping()
                    if not alive:
                        dead_clients.append((tenant_id, client))

            for _, client in dead_clients:
                await self.disconnect(client)

            if dead_clients:
                logger.info(f"Heartbeat: removed {len(dead_clients)} dead connections")

    # ── System Broadcast ─────────────────────────────────
    async def system_broadcast(self, message: str, severity: str = "info"):
        """رسالة لكل المتصلين في كل الـ tenants"""
        for tenant_id in list(self._connections.keys()):
            await self.broadcast_to_tenant(tenant_id, {
                "type": "system",
                "severity": severity,
                "message": message,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })


# ── Singleton ──────────────────────────────────────────────
ws_manager = WebSocketManager()
