"""
Approval Matrix Engine — محرك الموافقات
=========================================
الفرق بين ERP عادي و Enterprise ERP.

أمثلة:
  فاتورة > 100,000  → يحتاج مدير مالي
  خصم > 15%         → يحتاج مدير مبيعات
  PO > 50,000        → يحتاج 3 موافقات
  رواتب              → HR ثم Finance

خطوات:
  1. تعريف Rules لكل نوع مستند
  2. عند إنشاء المستند → يخلق Approval Request
  3. كل Approver يوافق أو يرفض
  4. لو كل الموافقات اكتملت → يُنفَّذ التلقائي
  5. WebSocket يُعلم الجميع فوراً
"""

import uuid
import json
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Optional, List, Dict, Any
from enum import Enum

from sqlalchemy import (
    String, Boolean, DateTime, Numeric, Integer,
    Text, ForeignKey, JSON, Index
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query

from app.db.session import Base, get_db
from app.core.permissions import require_permission, get_current_user_payload
from app.events.event_bus import Events, publish_event

logger = __import__('logging').getLogger(__name__)


def gen_uuid(): return str(uuid.uuid4())


# ══════════════════════════════════════════════════════════
#  ENUMS
# ══════════════════════════════════════════════════════════

class ApprovalStatus(str, Enum):
    PENDING   = "pending"
    APPROVED  = "approved"
    REJECTED  = "rejected"
    ESCALATED = "escalated"
    CANCELLED = "cancelled"
    EXPIRED   = "expired"

class ApprovalConditionType(str, Enum):
    AMOUNT_GT   = "amount_gt"    # مبلغ أكبر من
    AMOUNT_LTE  = "amount_lte"   # مبلغ أقل أو يساوي
    DISCOUNT_GT = "discount_gt"  # خصم أكبر من %
    ALWAYS      = "always"       # دايماً يحتاج موافقة
    BRANCH      = "branch"       # فرع معين
    DEPT        = "department"   # قسم معين


# ══════════════════════════════════════════════════════════
#  DATABASE MODELS
# ══════════════════════════════════════════════════════════

class ApprovalRule(Base):
    """قاعدة موافقة — يعرّفها الـ Admin"""
    __tablename__ = "approval_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[Optional[str]] = mapped_column(Text)

    # نوع المستند
    document_type: Mapped[str] = mapped_column(String(50))
    # sale_invoice | purchase_order | payroll | expense | leave | discount

    # شرط التطبيق
    condition_type: Mapped[str] = mapped_column(String(30), default=ApprovalConditionType.ALWAYS)
    condition_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))

    # ترتيب الموافقات (steps)
    steps: Mapped[dict] = mapped_column(JSON, default=list)
    # [
    #   {"step": 1, "role": "manager",   "timeout_hours": 24, "label": "مدير"},
    #   {"step": 2, "role": "accountant","timeout_hours": 48, "label": "محاسب"},
    # ]

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    requests: Mapped[List["ApprovalRequest"]] = relationship(back_populates="rule")


class ApprovalRequest(Base):
    """طلب موافقة — يُنشأ تلقائياً عند كل مستند يستوفي الشروط"""
    __tablename__ = "approval_requests"
    __table_args__ = (
        Index("ix_ar_tenant_status", "tenant_id", "status"),
        Index("ix_ar_document", "document_type", "document_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    rule_id: Mapped[str] = mapped_column(ForeignKey("approval_rules.id"))

    # المستند المرتبط
    document_type: Mapped[str] = mapped_column(String(50))
    document_id: Mapped[str] = mapped_column(String(36))
    document_number: Mapped[str] = mapped_column(String(100))
    document_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2))
    document_data: Mapped[dict] = mapped_column(JSON, default=dict)

    # الحالة الكلية
    status: Mapped[str] = mapped_column(String(20), default=ApprovalStatus.PENDING)
    current_step: Mapped[int] = mapped_column(Integer, default=1)
    total_steps: Mapped[int] = mapped_column(Integer, default=1)

    # طالب الموافقة
    requested_by: Mapped[str] = mapped_column(String(36))
    requested_by_name: Mapped[str] = mapped_column(String(200), default="")
    notes: Mapped[Optional[str]] = mapped_column(Text)

    # التواريخ
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    rule: Mapped["ApprovalRule"] = relationship(back_populates="requests")
    actions: Mapped[List["ApprovalAction"]] = relationship(back_populates="request", cascade="all, delete-orphan")


class ApprovalAction(Base):
    """إجراء موافقة — كل خطوة يتخذها الـ Approver"""
    __tablename__ = "approval_actions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    request_id: Mapped[str] = mapped_column(ForeignKey("approval_requests.id"))
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    step: Mapped[int] = mapped_column(Integer)
    step_label: Mapped[str] = mapped_column(String(100), default="")

    approver_id: Mapped[Optional[str]] = mapped_column(String(36))
    approver_name: Mapped[str] = mapped_column(String(200), default="")
    approver_role: Mapped[str] = mapped_column(String(50), default="")

    action: Mapped[str] = mapped_column(String(20))  # approved | rejected | escalated
    comment: Mapped[Optional[str]] = mapped_column(Text)

    acted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    request: Mapped["ApprovalRequest"] = relationship(back_populates="actions")


# ══════════════════════════════════════════════════════════
#  APPROVAL ENGINE
# ══════════════════════════════════════════════════════════

class ApprovalEngine:
    """محرك معالجة الموافقات"""

    def __init__(self, db: AsyncSession, tenant_id: str):
        self.db = db
        self.tenant_id = tenant_id

    async def find_rule(self, doc_type: str, amount: Decimal = Decimal("0"),
                        discount_pct: Decimal = Decimal("0")) -> Optional[ApprovalRule]:
        """ابحث عن أول rule تنطبق على هذا المستند"""
        rules = await self.db.scalars(
            select(ApprovalRule).where(
                ApprovalRule.tenant_id == self.tenant_id,
                ApprovalRule.document_type == doc_type,
                ApprovalRule.is_active == True,
            ).order_by(ApprovalRule.priority.desc())
        )
        for rule in rules.all():
            if self._matches(rule, amount, discount_pct):
                return rule
        return None

    def _matches(self, rule: ApprovalRule, amount: Decimal, discount_pct: Decimal) -> bool:
        ct = rule.condition_type
        cv = rule.condition_value or Decimal("0")
        if ct == ApprovalConditionType.ALWAYS:      return True
        if ct == ApprovalConditionType.AMOUNT_GT:   return amount > cv
        if ct == ApprovalConditionType.AMOUNT_LTE:  return amount <= cv
        if ct == ApprovalConditionType.DISCOUNT_GT: return discount_pct > cv
        return False

    async def create_request(
        self,
        doc_type: str,
        doc_id: str,
        doc_number: str,
        doc_amount: Decimal,
        doc_data: dict,
        requested_by: str,
        requested_by_name: str,
        notes: Optional[str] = None,
    ) -> Optional["ApprovalRequest"]:
        """إنشاء طلب موافقة إذا كان هناك rule مناطبقة"""
        rule = await self.find_rule(doc_type, doc_amount)
        if not rule:
            return None   # لا يحتاج موافقة

        steps = rule.steps or []
        timeout_h = steps[0].get("timeout_hours", 24) if steps else 24

        req = ApprovalRequest(
            tenant_id=self.tenant_id,
            rule_id=rule.id,
            document_type=doc_type,
            document_id=doc_id,
            document_number=doc_number,
            document_amount=doc_amount,
            document_data=doc_data,
            status=ApprovalStatus.PENDING,
            current_step=1,
            total_steps=len(steps),
            requested_by=requested_by,
            requested_by_name=requested_by_name,
            notes=notes,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=timeout_h),
        )
        self.db.add(req)
        await self.db.flush()

        # إرسال إشعار للـ Approvers في الخطوة الأولى
        if steps:
            step1 = steps[0]
            event = Events.approval_requested(
                tenant_id=self.tenant_id,
                doc_type=doc_type,
                doc_number=doc_number,
                amount=float(doc_amount),
                requested_by=requested_by_name,
                approver_id=step1.get("user_id", ""),
            )
            # تحديث target_roles بدلاً من user_id لو مش محدد
            if not step1.get("user_id"):
                event.target_roles = [step1.get("role", "manager")]
                event.target_user_ids = []
            await publish_event(event)

        return req

    async def take_action(
        self,
        request_id: str,
        approver_id: str,
        approver_name: str,
        approver_role: str,
        action: str,      # "approved" | "rejected" | "escalated"
        comment: Optional[str] = None,
    ) -> Dict[str, Any]:
        """تنفيذ إجراء موافقة"""
        req = await self.db.scalar(
            select(ApprovalRequest).where(
                ApprovalRequest.id == request_id,
                ApprovalRequest.tenant_id == self.tenant_id,
                ApprovalRequest.status == ApprovalStatus.PENDING,
            )
        )
        if not req:
            raise ValueError("الطلب غير موجود أو مكتمل مسبقاً")

        rule = await self.db.get(ApprovalRule, req.rule_id)
        steps = rule.steps if rule else []
        current_step_data = next(
            (s for s in steps if s.get("step") == req.current_step), {}
        )

        # التحقق من الصلاحية
        required_role = current_step_data.get("role")
        if required_role and approver_role not in (required_role, "admin", "super_admin"):
            raise ValueError(f"هذه الخطوة تتطلب دور: {required_role}")

        # تسجيل الإجراء
        action_rec = ApprovalAction(
            request_id=req.id,
            tenant_id=self.tenant_id,
            step=req.current_step,
            step_label=current_step_data.get("label", f"خطوة {req.current_step}"),
            approver_id=approver_id,
            approver_name=approver_name,
            approver_role=approver_role,
            action=action,
            comment=comment,
        )
        self.db.add(action_rec)

        result = {}

        if action == "rejected":
            req.status = ApprovalStatus.REJECTED
            req.completed_at = datetime.now(timezone.utc)
            result = {"status": "rejected", "message": "تم رفض الطلب"}

            await publish_event(Events.approval_requested(
                tenant_id=self.tenant_id,
                doc_type=req.document_type,
                doc_number=req.document_number,
                amount=float(req.document_amount or 0),
                requested_by=req.requested_by_name,
                approver_id=req.requested_by,
            ))

        elif action == "approved":
            if req.current_step >= req.total_steps:
                # آخر خطوة → اعتماد نهائي
                req.status = ApprovalStatus.APPROVED
                req.completed_at = datetime.now(timezone.utc)
                result = {
                    "status": "fully_approved",
                    "message": "تمت الموافقة النهائية ✅",
                    "document_id": req.document_id,
                    "auto_post": True,
                }
                # نشر حدث اعتماد
                from app.events.event_bus import Event, EventType, EventSeverity
                await publish_event(Event(
                    event_type=EventType.APPROVAL_APPROVED,
                    tenant_id=self.tenant_id,
                    module="approvals",
                    severity=EventSeverity.SUCCESS,
                    title=f"موافقة نهائية — {req.document_number}",
                    message=f"تمت الموافقة على {req.document_type} {req.document_number}",
                    icon="✅",
                    payload={
                        "request_id": req.id,
                        "document_type": req.document_type,
                        "document_id": req.document_id,
                        "document_number": req.document_number,
                        "amount": float(req.document_amount or 0),
                    },
                    target_user_ids=[req.requested_by],
                ))
            else:
                # الانتقال للخطوة التالية
                req.current_step += 1
                next_step = next(
                    (s for s in steps if s.get("step") == req.current_step), {}
                )
                timeout_h = next_step.get("timeout_hours", 24)
                req.expires_at = datetime.now(timezone.utc) + timedelta(hours=timeout_h)
                result = {
                    "status": "next_step",
                    "step": req.current_step,
                    "message": f"انتقل للخطوة {req.current_step}: {next_step.get('label','')}",
                }
                # إشعار Approver الخطوة التالية
                from app.events.event_bus import Event, EventType, EventSeverity
                await publish_event(Event(
                    event_type=EventType.APPROVAL_REQUESTED,
                    tenant_id=self.tenant_id,
                    module="approvals",
                    severity=EventSeverity.WARNING,
                    title=f"طلب موافقة — خطوة {req.current_step}",
                    message=f"{req.document_number} — {req.document_amount:,.0f} جنيه",
                    icon="📋",
                    payload={"request_id": req.id, "step": req.current_step},
                    target_roles=[next_step.get("role", "manager")],
                ))

        elif action == "escalated":
            req.status = ApprovalStatus.ESCALATED
            result = {"status": "escalated", "message": "تم تصعيد الطلب للمسؤول الأعلى"}

        await self.db.flush()
        return result


# ══════════════════════════════════════════════════════════
#  API ENDPOINTS
# ══════════════════════════════════════════════════════════

router = APIRouter(prefix="/approvals", tags=["Approval Matrix"])


class RuleIn(BaseModel):
    name: str
    description: Optional[str] = None
    document_type: str
    condition_type: str = "always"
    condition_value: Optional[Decimal] = None
    steps: List[Dict[str, Any]] = []
    priority: int = 0


class ActionIn(BaseModel):
    action: str    # approved | rejected | escalated
    comment: Optional[str] = None


@router.get("/rules")
async def list_rules(
    doc_type: Optional[str] = Query(None),
    user: dict = Depends(require_permission("settings:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [ApprovalRule.tenant_id == tid, ApprovalRule.is_active == True]
    if doc_type: filters.append(ApprovalRule.document_type == doc_type)

    result = await db.scalars(select(ApprovalRule).where(and_(*filters)).order_by(ApprovalRule.priority.desc()))
    rules = result.all()
    return [{
        "id": r.id, "name": r.name, "document_type": r.document_type,
        "condition_type": r.condition_type,
        "condition_value": float(r.condition_value) if r.condition_value else None,
        "steps": r.steps, "priority": r.priority,
    } for r in rules]


@router.post("/rules", status_code=201)
async def create_rule(
    body: RuleIn,
    user: dict = Depends(require_permission("settings:create")),
    db: AsyncSession = Depends(get_db),
):
    rule = ApprovalRule(tenant_id=user["tenant_id"], **body.model_dump())
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return {"id": rule.id, "name": rule.name}


@router.get("/requests")
async def list_requests(
    status: Optional[str] = Query(None),
    doc_type: Optional[str] = Query(None),
    my_approvals: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(20),
    user: dict = Depends(require_permission("dashboard:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    filters = [ApprovalRequest.tenant_id == tid]
    if status:   filters.append(ApprovalRequest.status == status)
    if doc_type: filters.append(ApprovalRequest.document_type == doc_type)
    if my_approvals:
        filters.append(ApprovalRequest.requested_by == user["user_id"])

    from sqlalchemy import func as sqlfunc
    total = await db.scalar(select(sqlfunc.count()).where(and_(*filters)))
    result = await db.scalars(
        select(ApprovalRequest).where(and_(*filters))
        .order_by(ApprovalRequest.created_at.desc())
        .offset((page-1)*page_size).limit(page_size)
    )
    reqs = result.all()

    return {
        "total": total, "page": page,
        "data": [{
            "id": r.id, "document_type": r.document_type,
            "document_number": r.document_number,
            "document_amount": float(r.document_amount or 0),
            "status": r.status,
            "current_step": r.current_step,
            "total_steps": r.total_steps,
            "requested_by_name": r.requested_by_name,
            "created_at": r.created_at.isoformat(),
            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
        } for r in reqs],
    }


@router.get("/requests/pending-my-action")
async def pending_my_action(
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    """الطلبات التي تنتظر موافقتي أنا"""
    tid = payload["tenant"]
    role = payload.get("role", "viewer")

    # جلب الطلبات المعلقة
    result = await db.scalars(
        select(ApprovalRequest).where(
            ApprovalRequest.tenant_id == tid,
            ApprovalRequest.status == ApprovalStatus.PENDING,
        ).order_by(ApprovalRequest.created_at.asc())
    )
    pending = result.all()

    my_requests = []
    for req in pending:
        rule = await db.get(ApprovalRule, req.rule_id)
        if not rule: continue
        steps = rule.steps or []
        current_step_data = next(
            (s for s in steps if s.get("step") == req.current_step), {}
        )
        required_role = current_step_data.get("role")
        # تحقق إذا كان الدور الحالي مسؤول عن هذه الخطوة
        if required_role and (role == required_role or role in ("admin", "super_admin")):
            my_requests.append({
                "id": req.id,
                "document_type": req.document_type,
                "document_number": req.document_number,
                "document_amount": float(req.document_amount or 0),
                "step": req.current_step,
                "step_label": current_step_data.get("label", ""),
                "requested_by": req.requested_by_name,
                "notes": req.notes,
                "created_at": req.created_at.isoformat(),
                "expires_at": req.expires_at.isoformat() if req.expires_at else None,
                "is_urgent": req.expires_at and req.expires_at < datetime.now(timezone.utc) + timedelta(hours=2),
            })

    return {"count": len(my_requests), "requests": my_requests}


@router.post("/requests/{request_id}/action")
async def take_action(
    request_id: str,
    body: ActionIn,
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    if body.action not in ("approved", "rejected", "escalated"):
        raise HTTPException(400, "action يجب أن يكون: approved | rejected | escalated")

    engine = ApprovalEngine(db, payload["tenant"])
    try:
        result = await engine.take_action(
            request_id=request_id,
            approver_id=payload["sub"],
            approver_name=payload.get("username", ""),
            approver_role=payload.get("role", "viewer"),
            action=body.action,
            comment=body.comment,
        )
        await db.commit()
        return result
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/requests/{request_id}/history")
async def request_history(
    request_id: str,
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    req = await db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == request_id,
            ApprovalRequest.tenant_id == payload["tenant"],
        )
    )
    if not req: raise HTTPException(404, "الطلب غير موجود")

    actions = await db.scalars(
        select(ApprovalAction).where(ApprovalAction.request_id == request_id)
        .order_by(ApprovalAction.acted_at)
    )

    return {
        "request": {
            "id": req.id, "document_type": req.document_type,
            "document_number": req.document_number,
            "amount": float(req.document_amount or 0),
            "status": req.status,
            "steps": req.total_steps,
            "requested_by": req.requested_by_name,
        },
        "history": [{
            "step": a.step, "step_label": a.step_label,
            "approver": a.approver_name, "role": a.approver_role,
            "action": a.action, "comment": a.comment,
            "acted_at": a.acted_at.isoformat(),
        } for a in actions.all()],
    }


@router.get("/stats")
async def approval_stats(
    user: dict = Depends(require_permission("dashboard:read")),
    db: AsyncSession = Depends(get_db),
):
    tid = user["tenant_id"]
    from sqlalchemy import func as sqlfunc

    async def count(status): return await db.scalar(
        select(sqlfunc.count()).where(
            ApprovalRequest.tenant_id == tid,
            ApprovalRequest.status == status
        )
    ) or 0

    pending   = await count(ApprovalStatus.PENDING)
    approved  = await count(ApprovalStatus.APPROVED)
    rejected  = await count(ApprovalStatus.REJECTED)
    escalated = await count(ApprovalStatus.ESCALATED)

    # متوسط وقت الموافقة
    return {
        "pending": pending, "approved": approved,
        "rejected": rejected, "escalated": escalated,
        "total": pending + approved + rejected + escalated,
        "approval_rate": round(approved / (approved + rejected) * 100, 1)
                         if (approved + rejected) > 0 else 0,
    }
