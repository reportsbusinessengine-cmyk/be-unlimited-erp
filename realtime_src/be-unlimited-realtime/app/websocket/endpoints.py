"""
WebSocket Endpoints
====================
GET /ws/{tenant_id}/{user_id}  → اتصال مباشر للمستخدم
GET /ws/admin                  → Super Admin يراقب كل الـ tenants
GET /ws/stats                  → إحصائيات الاتصالات (Super Admin)
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, HTTPException, Depends
from fastapi import status as http_status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.websocket.manager import WebSocketManager, ConnectedClient, ws_manager
from app.events.event_bus import EventBus, Event, get_event_bus
from app.core.security import decode_token
from app.db.session import get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["WebSocket"])


# ══════════════════════════════════════════════════════════
#  MAIN WEBSOCKET — مستخدم عادي
# ══════════════════════════════════════════════════════════

@router.websocket("/ws/{tenant_id}/{user_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    tenant_id: str,
    user_id: str,
    token: Optional[str] = Query(None),
):
    """
    الاتصال المباشر الرئيسي
    Client يتصل بـ: ws://api/ws/{tenant_id}/{user_id}?token=ACCESS_TOKEN
    """

    # 1. قبول الاتصال أولاً (لازم قبل أي تحقق)
    await websocket.accept()

    # 2. التحقق من الـ JWT Token
    if not token:
        await websocket.send_json({
            "type": "error",
            "code": "NO_TOKEN",
            "message": "لا يوجد token — الاتصال مرفوض",
        })
        await websocket.close(code=4001)
        return

    try:
        payload = decode_token(token)
    except Exception:
        await websocket.send_json({
            "type": "error",
            "code": "INVALID_TOKEN",
            "message": "Token غير صالح أو منتهي",
        })
        await websocket.close(code=4001)
        return

    # 3. التحقق أن المستخدم ينتمي لهذا الـ tenant
    if payload.get("tenant") != tenant_id or payload.get("sub") != user_id:
        await websocket.send_json({
            "type": "error",
            "code": "UNAUTHORIZED",
            "message": "غير مصرح بالوصول لهذا الـ tenant",
        })
        await websocket.close(code=4003)
        return

    # 4. إنشاء الـ Client object
    client = ConnectedClient(
        websocket=websocket,
        tenant_id=tenant_id,
        user_id=user_id,
        role=payload.get("role", "viewer"),
        username=payload.get("username", "مجهول"),
        device_info=websocket.headers.get("User-Agent", "")[:200],
    )

    # 5. تسجيل الاتصال
    await ws_manager.connect(client)

    # 6. بدء الاستماع لـ Redis والرسائل
    event_bus = get_event_bus()

    async def redis_listener():
        """يستمع لـ Redis ويوجه Events للـ client"""
        try:
            redis = event_bus._redis
            if not redis:
                return
            pubsub = redis.pubsub()
            channel = f"be_unlimited:{tenant_id}:events"
            await pubsub.subscribe(channel)

            async for message in pubsub.listen():
                if message["type"] == "message":
                    try:
                        event = Event.from_json(message["data"])
                        # فلترة: هل هذا المستخدم يجب أن يستقبل هذا الحدث؟
                        if _should_receive(client, event):
                            msg = ws_manager._event_to_message(event)
                            await client.send(msg)
                    except Exception as e:
                        logger.error(f"Redis listener error: {e}")
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Redis subscription error: {e}")

    async def client_listener():
        """يستمع لرسائل من الـ client (pong, subscribe, etc.)"""
        try:
            while True:
                data = await websocket.receive_text()
                await _handle_client_message(client, data)
        except WebSocketDisconnect:
            pass
        except Exception as e:
            logger.error(f"Client listener error: {e}")

    # 7. تشغيل المستمعين معاً
    redis_task = asyncio.create_task(redis_listener())
    client_task = asyncio.create_task(client_listener())

    try:
        done, pending = await asyncio.wait(
            [redis_task, client_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
    finally:
        await ws_manager.disconnect(client)
        try:
            await websocket.close()
        except Exception:
            pass


def _should_receive(client: ConnectedClient, event: Event) -> bool:
    """هل يجب أن يستقبل هذا الـ client هذا الـ event؟"""
    # لو محدد users معينين
    if event.target_user_ids:
        return client.user_id in event.target_user_ids

    # لو محدد roles معينة
    if event.target_roles:
        return client.role in event.target_roles or client.role in ("admin", "super_admin")

    # بث عام للكل
    return True


async def _handle_client_message(client: ConnectedClient, raw: str):
    """معالجة رسائل الـ client"""
    try:
        data = json.loads(raw)
        msg_type = data.get("type")

        if msg_type == "pong":
            client.last_ping = datetime.now(timezone.utc)
            client.is_alive = True

        elif msg_type == "subscribe":
            # المستخدم يريد الاشتراك في أنواع events محددة
            event_types = data.get("event_types", [])
            client.subscriptions.update(event_types)
            await client.send({
                "type": "subscribed",
                "event_types": list(client.subscriptions),
            })

        elif msg_type == "unsubscribe":
            event_types = data.get("event_types", [])
            client.subscriptions -= set(event_types)

        elif msg_type == "get_history":
            limit = min(data.get("limit", 20), 50)
            bus = get_event_bus()
            history = await bus.get_history(client.tenant_id, limit)
            await client.send({
                "type": "history",
                "events": [ws_manager._event_to_message(e) for e in history],
            })

        elif msg_type == "ping":
            await client.send({"type": "pong", "ts": datetime.now(timezone.utc).isoformat()})

    except json.JSONDecodeError:
        await client.send({"type": "error", "message": "رسالة غير صالحة (JSON error)"})
    except Exception as e:
        logger.error(f"Message handling error: {e}")


# ══════════════════════════════════════════════════════════
#  ADMIN WEBSOCKET — Super Admin
# ══════════════════════════════════════════════════════════

@router.websocket("/ws/admin/monitor")
async def admin_websocket(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
):
    """
    Super Admin يراقب كل الـ tenants في real-time
    يرى: اتصالات، أحداث، أخطاء، إحصائيات
    """
    await websocket.accept()

    if not token:
        await websocket.close(code=4001)
        return

    try:
        payload = decode_token(token)
        if payload.get("role") != "super_admin":
            await websocket.send_json({"type": "error", "message": "Super Admin فقط"})
            await websocket.close(code=4003)
            return
    except Exception:
        await websocket.close(code=4001)
        return

    try:
        while True:
            # إرسال stats كل 5 ثواني
            await websocket.send_json({
                "type": "system_stats",
                "total_connections": ws_manager.total_connections(),
                "connected_tenants": ws_manager.connected_tenants(),
                "tenants_detail": [
                    {
                        "tenant_id": tid,
                        "users": ws_manager.get_tenant_users(tid),
                        "count": ws_manager.tenant_connection_count(tid),
                    }
                    for tid in ws_manager.connected_tenants()
                ],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            await asyncio.sleep(5)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"Admin WS error: {e}")


# ══════════════════════════════════════════════════════════
#  HTTP ENDPOINTS — إحصائيات وإدارة
# ══════════════════════════════════════════════════════════

http_router = APIRouter(prefix="/ws-admin", tags=["WebSocket Admin"])


@http_router.get("/stats")
async def websocket_stats():
    """إحصائيات الاتصالات الحية"""
    return {
        "total_connections": ws_manager.total_connections(),
        "connected_tenants_count": len(ws_manager.connected_tenants()),
        "tenants": [
            {
                "tenant_id": tid,
                "connection_count": ws_manager.tenant_connection_count(tid),
                "users": ws_manager.get_tenant_users(tid),
            }
            for tid in ws_manager.connected_tenants()
        ],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@http_router.post("/broadcast/{tenant_id}")
async def broadcast_to_tenant(
    tenant_id: str,
    message: str = Query(...),
    severity: str = Query("info"),
):
    """إرسال رسالة لكل متصلي tenant — للإدارة والصيانة"""
    await ws_manager.broadcast_to_tenant(tenant_id, {
        "type": "admin_message",
        "message": message,
        "severity": severity,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    return {
        "sent_to": ws_manager.tenant_connection_count(tenant_id),
        "tenant_id": tenant_id,
    }


@http_router.post("/system-broadcast")
async def system_broadcast(message: str = Query(...), severity: str = Query("info")):
    """رسالة لكل المتصلين في كل الـ tenants"""
    await ws_manager.system_broadcast(message, severity)
    return {"sent_to": ws_manager.total_connections()}
