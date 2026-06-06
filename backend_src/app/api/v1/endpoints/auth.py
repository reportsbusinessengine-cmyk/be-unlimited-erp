"""
Auth API — Login / Logout / Refresh / Register
================================================
POST /auth/login      → access_token + refresh_token (httpOnly cookie)
POST /auth/refresh    → new access_token
POST /auth/logout     → revoke refresh_token
GET  /auth/me         → current user profile
POST /auth/register   → create new tenant + admin user (onboarding)
"""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, EmailStr, field_validator
import re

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
    tenant_slug: str        # which company

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    user: dict

class RegisterRequest(BaseModel):
    company_name: str
    company_slug: str
    sector: str
    admin_name: str
    admin_email: EmailStr
    admin_username: str
    admin_password: str

    @field_validator("admin_password")
    @classmethod
    def password_strength(cls, v):
        if len(v) < 8:
            raise ValueError("كلمة المرور يجب أن تكون 8 أحرف على الأقل")
        if not re.search(r"[A-Z]", v):
            raise ValueError("كلمة المرور يجب أن تحتوي على حرف كبير")
        if not re.search(r"\d", v):
            raise ValueError("كلمة المرور يجب أن تحتوي على رقم")
        return v

    @field_validator("company_slug")
    @classmethod
    def slug_format(cls, v):
        if not re.match(r"^[a-z0-9-]+$", v):
            raise ValueError("الـ slug يجب أن يحتوي على أحرف صغيرة وأرقام وشرطة فقط")
        return v


# ── Login ─────────────────────────────────────────────────
@router.post("/login", response_model=LoginResponse)
async def login(
    request: Request,
    body: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    # 1. Find tenant
    tenant = await db.scalar(select(Tenant).where(Tenant.slug == body.tenant_slug, Tenant.is_active == True))
    if not tenant:
        raise HTTPException(status_code=404, detail="الشركة غير موجودة أو غير مفعّلة")

    # 2. Find user within tenant
    user = await db.scalar(
        select(User).where(
            User.tenant_id == tenant.id,
            User.username == body.username,
            User.is_active == True
        )
    )

    # 3. Brute-force protection: check lock
    now = datetime.now(timezone.utc)
    if user and user.locked_until and user.locked_until > now:
        mins = int((user.locked_until - now).seconds / 60)
        raise HTTPException(status_code=429, detail=f"الحساب مقفل. حاول بعد {mins} دقيقة")

    # 4. Verify password
    if not user or not verify_password(body.password, user.hashed_password):
        if user:
            user.failed_attempts = (user.failed_attempts or 0) + 1
            if user.failed_attempts >= 5:
                from datetime import timedelta
                user.locked_until = now + timedelta(minutes=30)
            await db.commit()
        # Generic error — don't reveal which field is wrong
        raise HTTPException(status_code=401, detail="اسم المستخدم أو كلمة المرور غير صحيحة")

    # 5. Reset failed attempts
    user.failed_attempts = 0
    user.locked_until = None
    user.last_login = now

    # 6. Create tokens
    token_data = {
        "sub": user.id,
        "tenant": tenant.id,
        "tenant_slug": tenant.slug,
        "role": user.role,
        "username": user.username,
    }
    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(user.id, tenant.id)

    # 7. Store refresh token hash in DB
    from hashlib import sha256
    token_hash = sha256(refresh_token.encode()).hexdigest()
    from datetime import timedelta
    rt = RefreshToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        device_info=request.headers.get("User-Agent", "")[:499],
    )
    db.add(rt)

    # 8. Audit log
    log = AuditLog(
        tenant_id=tenant.id, user_id=user.id,
        action="LOGIN", module="auth", entity_type="User",
        entity_id=user.id, ip_address=request.client.host if request.client else None
    )
    db.add(log)
    await db.commit()

    # 9. Set refresh token as httpOnly cookie
    response.set_cookie(
        key="refresh_token", value=refresh_token,
        httponly=True, secure=True, samesite="strict",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/api/v1/auth/refresh",
    )

    return LoginResponse(
        access_token=access_token,
        user={
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
            "tenant_id": tenant.id,
            "tenant_name": tenant.name,
            "tenant_slug": tenant.slug,
            "plan": tenant.plan,
        }
    )


# ── Refresh Token ──────────────────────────────────────────
@router.post("/refresh")
async def refresh_token(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("refresh_token")
    if not token:
        raise HTTPException(status_code=401, detail="لا يوجد refresh token")

    payload = decode_token(token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="نوع التوكن غير صحيح")

    # Verify token not revoked
    from hashlib import sha256
    token_hash = sha256(token.encode()).hexdigest()
    rt = await db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked == False
        )
    )
    if not rt:
        raise HTTPException(status_code=401, detail="التوكن ملغي أو غير موجود")

    # Get user
    user = await db.get(User, payload["sub"])
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="المستخدم غير نشط")

    new_token = create_access_token({
        "sub": user.id, "tenant": payload["tenant"],
        "role": user.role, "username": user.username,
    })
    return {"access_token": new_token, "token_type": "bearer"}


# ── Logout ─────────────────────────────────────────────────
@router.post("/logout")
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("refresh_token")
    if token:
        from hashlib import sha256
        token_hash = sha256(token.encode()).hexdigest()
        rt = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
        if rt:
            rt.revoked = True
            await db.commit()
    response.delete_cookie("refresh_token", path="/api/v1/auth/refresh")
    return {"message": "تم تسجيل الخروج بنجاح"}


# ── Me ─────────────────────────────────────────────────────
@router.get("/me")
async def get_me(
    payload: dict = Depends(get_current_user_payload),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(User, payload["sub"])
    if not user:
        raise HTTPException(status_code=404, detail="المستخدم غير موجود")
    tenant = await db.get(Tenant, user.tenant_id)
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "last_login": user.last_login,
        "tenant": {"id": tenant.id, "name": tenant.name, "slug": tenant.slug, "plan": tenant.plan},
    }


# ── Register (Onboarding new company) ─────────────────────
@router.post("/register", status_code=201)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    # Check slug unique
    existing = await db.scalar(select(Tenant).where(Tenant.slug == body.company_slug))
    if existing:
        raise HTTPException(status_code=409, detail="هذا الـ slug مستخدم مسبقاً")

    # Create tenant
    tenant = Tenant(
        name=body.company_name,
        slug=body.company_slug,
        sector=body.sector,
        plan="trial",
    )
    db.add(tenant)
    await db.flush()   # get tenant.id

    # Create admin user with HASHED password
    admin = User(
        tenant_id=tenant.id,
        username=body.admin_username,
        email=body.admin_email,
        full_name=body.admin_name,
        hashed_password=hash_password(body.admin_password),   # ← bcrypt hash
        role="admin",
    )
    db.add(admin)
    await db.commit()

    return {
        "message": "تم إنشاء الحساب بنجاح. يمكنك الآن تسجيل الدخول.",
        "tenant_slug": tenant.slug,
        "username": admin.username,
    }
