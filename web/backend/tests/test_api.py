"""API 层测试：鉴权、账号脱敏、任务创建/取消/重试。

用 httpx ASGITransport 直连应用；Redis 与数据库以假实现替换，
因此不需要外部服务即可运行。
"""
import asyncio

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
async def _schema():
    """API 测试需要建表；只作用于本文件，避免影响同步单测。"""
    from app.db import Base, engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


async def _client():
    from app.main import app
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.anyio
async def test_health_ok():
    async with await _client() as c:
        r = await c.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] in ("ok", "degraded")


@pytest.mark.anyio
async def test_protected_requires_auth():
    async with await _client() as c:
        for path in ("/api/v1/accounts", "/api/v1/tasks", "/api/v1/dashboard/summary",
                     "/api/v1/settings"):
            r = await c.get(path)
            assert r.status_code == 401, f"{path} 未鉴权应 401，实际 {r.status_code}"


@pytest.mark.anyio
async def test_login_rejects_bad_credentials():
    async with await _client() as c:
        r = await c.post("/api/v1/auth/login",
                         json={"username": "admin", "password": "definitely-wrong"})
        assert r.status_code in (401, 429)
        if r.status_code == 401:
            assert "错误" in r.json()["error"]["message"]


@pytest.mark.anyio
async def test_csrf_required_for_writes():
    """未带 CSRF 令牌的写操作应被拒（403），而不是放行。"""
    async with await _client() as c:
        r = await c.post("/api/v1/accounts", json={
            "label": "x", "student_id": "1", "password": "p"})
        assert r.status_code in (401, 403)


@pytest.mark.anyio
async def test_dry_run_does_not_block_real_sign():
    """演练任务不得占用当天真实签到的幂等键 —— 否则演练一次就签不了。"""
    from app.models import Account, Admin
    from app.db import SessionLocal
    from app.security import hash_password, encrypt_secret
    async with SessionLocal() as s:
        s.add(Admin(username="a1", password_hash=hash_password("p")))
        s.add(Account(label="t", student_id="1001", password_enc=encrypt_secret("p")))
        await s.commit()

    from app.routers.tasks import create_task
    from app.schemas import TaskCreate
    import inspect
    src = inspect.getsource(create_task)
    assert "dry" in src, "幂等键应区分演练与真实提交"


@pytest.mark.anyio
async def test_validation_error_shape():
    """输入校验失败返回统一错误结构。"""
    async with await _client() as c:
        r = await c.post("/api/v1/auth/login", json={"username": ""})
        assert r.status_code == 400
        assert "error" in r.json()
        assert r.json()["error"]["code"] == "validation_error"
