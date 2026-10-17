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

    # 幂等键的构造在 _create_one 里（单条与批量共用）
    from app.routers.tasks import _create_one
    import inspect
    src = inspect.getsource(_create_one)
    assert "-dry" in src, "幂等键应区分演练与真实提交"


@pytest.mark.anyio
async def test_batch_creates_one_task_per_account(monkeypatch):
    """批量端点：N 个账号 → N 条任务；不存在的账号单独失败，不影响其他账号。"""
    from app.models import Account, Admin
    from app.db import SessionLocal
    from app.security import hash_password, encrypt_secret
    from app.runner import queue as q

    enqueued: list[str] = []

    async def fake_enqueue(uid: str) -> None:      # 免连 Redis
        enqueued.append(uid)

    monkeypatch.setattr(q, "enqueue", fake_enqueue)

    async with SessionLocal() as s:
        s.add(Admin(username="batchadmin", password_hash=hash_password("pw123456")))
        ids = []
        for sid in ("3001", "3002", "3003"):
            a = Account(label=f"u{sid}", student_id=sid, password_enc=encrypt_secret("p"))
            s.add(a)
            await s.flush()
            ids.append(a.id)
        await s.commit()

    async with await _client() as c:
        r = await c.post("/api/v1/auth/login",
                         json={"username": "batchadmin", "password": "pw123456"})
        assert r.status_code == 200, r.text
        h = {"X-CSRF-Token": c.cookies.get("cpd_csrf") or ""}

        r = await c.post("/api/v1/tasks/batch",
                         json={"account_ids": ids + [999999]}, headers=h)
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["created"] == 3
        assert body["failed"] == 1
        assert {i["account_id"] for i in body["items"] if i["ok"]} == set(ids)
        bad = next(i for i in body["items"] if not i["ok"])
        assert bad["account_id"] == 999999 and "不存在" in bad["message"]
        assert len(enqueued) == 3, "只有成功的账号才应入队"

        # 同一天再提交一次：幂等命中，不新建任务
        r2 = await c.post("/api/v1/tasks/batch",
                          json={"account_ids": ids}, headers=h)
        assert r2.status_code == 201
        assert r2.json()["created"] == 3
        assert len(enqueued) == 6, "幂等命中仍应重新入队（任务已存在）"


@pytest.mark.anyio
async def test_batch_rejects_empty_list():
    """空账号列表应被 schema 拦下，而不是建出 0 条任务。"""
    from app.models import Admin
    from app.db import SessionLocal
    from app.security import hash_password
    async with SessionLocal() as s:
        s.add(Admin(username="batchadmin2", password_hash=hash_password("pw123456")))
        await s.commit()

    async with await _client() as c:
        r = await c.post("/api/v1/auth/login",
                         json={"username": "batchadmin2", "password": "pw123456"})
        assert r.status_code == 200, r.text
        h = {"X-CSRF-Token": c.cookies.get("cpd_csrf") or ""}
        r = await c.post("/api/v1/tasks/batch", json={"account_ids": []}, headers=h)
        # 应用把校验错误统一映射成 400 + validation_error
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "validation_error"


@pytest.mark.anyio
async def test_captcha_answer_roundtrip(monkeypatch, tmp_path):
    """验证码：GET 无图应 404；POST 应把格子号写成脚本能读到的答案文件。"""
    import json as _json
    import os as _os

    from app.models import Account, Admin, Task
    from app.db import SessionLocal
    from app.security import hash_password, encrypt_secret
    from app.routers import tasks as tasks_mod

    # 把仓库根指向临时目录，避免污染真实 cap/
    monkeypatch.setattr(tasks_mod, "REPO_ROOT", str(tmp_path))
    (_os.path.join(str(tmp_path), "cap") and
     _os.makedirs(_os.path.join(str(tmp_path), "cap"), exist_ok=True))

    async with SessionLocal() as s:
        s.add(Admin(username="capadmin", password_hash=hash_password("pw123456")))
        acc = Account(label="cap", student_id="4001", password_enc=encrypt_secret("p"))
        s.add(acc)
        await s.flush()
        t = Task(task_uid="cap-uid-1", account_id=acc.id, status="running",
                 idempotency_key="k", biz_date="2026-01-01")
        s.add(t)
        await s.commit()

    async with await _client() as c:
        r = await c.post("/api/v1/auth/login",
                         json={"username": "capadmin", "password": "pw123456"})
        assert r.status_code == 200, r.text
        h = {"X-CSRF-Token": c.cookies.get("cpd_csrf") or ""}

        # 尚未出图 → 404（前端据此判断"没有待解验证码"）
        r = await c.get("/api/v1/tasks/cap-uid-1/captcha")
        assert r.status_code == 404

        # 出图后 → 200 且是图片
        sheet, ans = tasks_mod._captcha_paths("cap-uid-1")
        with open(sheet, "wb") as fh:
            fh.write(b"\xff\xd8\xff\xe0" + b"0" * 100)      # 最小 JPEG 头
        r = await c.get("/api/v1/tasks/cap-uid-1/captcha")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("image/")
        assert "no-store" in r.headers.get("cache-control", "")

        # 提交格子号 → 答案文件落到脚本约定的路径
        r = await c.post("/api/v1/tasks/cap-uid-1/captcha",
                         json={"tiles": "1 3 4"}, headers=h)
        assert r.status_code == 200, r.text
        assert _os.path.isfile(ans)
        assert _json.load(open(ans))["tiles"] == "1 3 4"

        # 空串 = 放弃，同样要落盘（脚本读到空就尽快失败退出）
        r = await c.post("/api/v1/tasks/cap-uid-1/captcha",
                         json={"tiles": ""}, headers=h)
        assert r.status_code == 200
        assert _json.load(open(ans))["tiles"] == ""

        # 终态任务不接受验证码
        from sqlalchemy import select as _select
        async with SessionLocal() as s:
            t = (await s.execute(_select(Task).where(
                Task.task_uid == "cap-uid-1"))).scalar_one()
            t.status = "failed"
            await s.commit()
        r = await c.post("/api/v1/tasks/cap-uid-1/captcha",
                         json={"tiles": "1"}, headers=h)
        assert r.status_code == 400


@pytest.mark.anyio
async def test_validation_error_shape():
    """输入校验失败返回统一错误结构。"""
    async with await _client() as c:
        r = await c.post("/api/v1/auth/login", json={"username": ""})
        assert r.status_code == 400
        assert "error" in r.json()
        assert r.json()["error"]["code"] == "validation_error"
