from datetime import datetime, timezone, timedelta
from hashlib import sha256
import re

from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, EmailStr, field_validator

from app.db.session import get_db
from app.models.all_models import User, Tenant, RefreshToken, AuditLog
from app.core.security import (
    verify_password, hash_password,
    create_access_token, create_refresh_token, decode_token,
    get_current_user_payload
)
from app.core.config import settings

router = APIRouter(prefix="/auth", tags=["Authentication"])

# ── Schemas ────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str
    tenant_slug: str

class SelectCompanyRequest(BaseModel):
    company_id: str

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    user: dict

# ── Login ─────────────────────────────────────────────────
@router.post("/login", response_model=LoginResponse)
async def login(request: Request, body: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    tenant = await db.scalar(select(Tenant).where(Tenant.slug == body.tenant_slug, Tenant.is_active == True))
    if not tenant:
        raise HTTPException(status_code=404, detail="الشركة غير موجودة أو غير مفعّلة")

    user = await db.scalar(select(User).where(User.tenant_id == tenant.id, User.username == body.username, User.is_active == True))

    now = datetime.now(timezone.utc)
    if user and user.locked_until and user.locked_until > now:
        mins = int((user.locked_until - now).seconds / 60)
        raise HTTPException(status_code=429, detail=f"الحساب مقفل. حاول بعد {mins} دقيقة")

    if not user or not verify_password(body.password, user.hashed_password):
        if user:
            user.failed_attempts = (user.failed_attempts or 0) + 1
            if user.failed_attempts >= 5:
                user.locked_until = now + timedelta(minutes=30)
            await db.commit()
        raise HTTPException(status_code=401, detail="اسم المستخدم أو كلمة المرور غير صحيحة")

    user.failed_attempts = 0
    user.locked_until = None
    user.last_login = now

    access_token = create_access_token({"sub": user.id, "tenant": tenant.id, "tenant_slug": tenant.slug, "role": user.role, "username": user.username})
    refresh_token = create_refresh_token(user.id, tenant.id)

    rt = RefreshToken(
        user_id=user.id,
        token_hash=sha256(refresh_token.encode()).hexdigest(),
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        device_info=request.headers.get("User-Agent", "")[:499],
    )
    db.add(rt)
    
    log = AuditLog(tenant_id=tenant.id, user_id=user.id, action="LOGIN", module="auth", entity_type="User", entity_id=user.id, ip_address=request.client.host if request.client else None)
    db.add(log)
    await db.commit()

    response.set_cookie(
        key="refresh_token", value=refresh_token,
        httponly=True, secure=True, samesite="strict",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/"
    )

    return LoginResponse(access_token=access_token, user={
        "id": user.id, "username": user.username, "full_name": user.full_name,
        "role": user.role, "tenant_id": tenant.id, "tenant_name": tenant.name,
        "tenant_slug": tenant.slug, "plan": tenant.plan
    })

# ── Select Company ───────────────────────────────────────
@router.post("/select-company")
async def select_company(body: SelectCompanyRequest, payload: dict = Depends(get_current_user_payload)):
    # هذه الدالة ستستقبل الطلب من الفرونت-إند (App.jsx)
    return {"message": "تم تحديد الشركة بنجاح", "company_id": body.company_id}

# ── Refresh Token ──────────────────────────────────────────
@router.post("/refresh")
async def refresh_token(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("refresh_token")
    if not token: raise HTTPException(status_code=401, detail="لا يوجد refresh token")
    
    payload = decode_token(token)
    if payload.get("type") != "refresh": raise HTTPException(status_code=401, detail="نوع التوكن غير صحيح")

    token_hash = sha256(token.encode()).hexdigest()
    rt = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash, RefreshToken.revoked == False))
    if not rt: raise HTTPException(status_code=401, detail="التوكن ملغي أو غير موجود")

    user = await db.get(User, payload["sub"])
    if not user or not user.is_active: raise HTTPException(status_code=401, detail="المستخدم غير نشط")

    new_token = create_access_token({"sub": user.id, "tenant": payload["tenant"], "role": user.role, "username": user.username})
    return {"access_token": new_token, "token_type": "bearer"}

# ── Logout ─────────────────────────────────────────────────
@router.post("/logout")
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("refresh_token")
    if token:
        token_hash = sha256(token.encode()).hexdigest()
        rt = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
        if rt:
            rt.revoked = True
            await db.commit()
    response.delete_cookie("refresh_token", path="/")
    return {"message": "تم تسجيل الخروج بنجاح"}