"""认证路由：登录、登出、当前用户。"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import audit
from ..config import get_settings
from ..db import get_session
from ..deps import CSRF_COOKIE, SESSION_COOKIE, current_admin, rate_limit
from ..models import Admin
from ..schemas import LoginRequest, MeResponse, OkResponse
from ..security import issue_session, new_csrf_token, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_s = get_settings()


@router.post("/login", response_model=MeResponse)
async def login(payload: LoginRequest, request: Request, response: Response,
                session: AsyncSession = Depends(get_session)):
    """管理员登录。失败统一提示，不区分账号不存在与密码错误。"""
    ip = request.client.host if request.client else ""
    rate_limit(f"login:{ip}", limit=8, window=300)          # 防爆破

    admin = (await session.execute(
        select(Admin).where(Admin.username == payload.username))).scalar_one_or_none()
    if not admin or not verify_password(payload.password, admin.password_hash):
        await audit.record(session, actor=payload.username, action="login_failed", ip=ip)
        await session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "账号或密码错误")

    token = issue_session(admin.id, admin.username)
    csrf = new_csrf_token()
    secure = _s.production
    response.set_cookie(SESSION_COOKIE, token, httponly=True, secure=secure,
                        samesite="lax", max_age=_s.session_ttl, path="/")
    # CSRF 令牌必须可被前端 JS 读取，故非 HttpOnly
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, secure=secure,
                        samesite="lax", max_age=_s.session_ttl, path="/")

    admin.last_login_at = datetime.now(timezone.utc)
    await audit.record(session, actor=admin.username, action="login", ip=ip)
    await session.commit()
    return MeResponse(username=admin.username, created_at=admin.created_at,
                      last_login_at=admin.last_login_at)


@router.post("/logout", response_model=OkResponse)
async def logout(response: Response, admin: Admin = Depends(current_admin),
                 session: AsyncSession = Depends(get_session)):
    """安全退出：清 Cookie 并留痕。"""
    await audit.record(session, actor=admin.username, action="logout")
    await session.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return OkResponse(message="已退出")


@router.get("/me", response_model=MeResponse)
async def me(admin: Admin = Depends(current_admin)):
    """返回当前登录管理员。"""
    return MeResponse(username=admin.username, created_at=admin.created_at,
                      last_login_at=admin.last_login_at)
