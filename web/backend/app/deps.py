"""FastAPI 依赖：认证、CSRF、限流。"""
import time
from collections import defaultdict, deque

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import get_session
from .models import Admin
from .security import verify_session

SESSION_COOKIE = "cpd_session"
CSRF_COOKIE = "cpd_csrf"

# 简易内存限流：key -> 时间戳队列。单实例足够；多实例应换 Redis。
_hits: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(key: str, limit: int, window: int) -> None:
    """滑动窗口限流，超限抛 429。"""
    now = time.time()
    q = _hits[key]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "请求过于频繁，请稍后再试")
    q.append(now)


async def current_admin(
    session: AsyncSession = Depends(get_session),
    cpd_session: str | None = Cookie(default=None),
) -> Admin:
    """解析会话 Cookie，返回当前管理员；未登录抛 401。"""
    if not cpd_session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "未登录")
    parsed = verify_session(cpd_session)
    if not parsed:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "会话已过期，请重新登录")
    admin_id, _ = parsed
    admin = (await session.execute(select(Admin).where(Admin.id == admin_id))).scalar_one_or_none()
    if not admin:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "会话无效")
    return admin


async def csrf_protect(
    request: Request,
    x_csrf_token: str | None = Header(default=None),
    cpd_csrf: str | None = Cookie(default=None),
) -> None:
    """双提交 Cookie 校验：写操作必须带与 Cookie 一致的 X-CSRF-Token。"""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    if not cpd_csrf or not x_csrf_token or x_csrf_token != cpd_csrf:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF 校验失败")
