"""仪表盘：系统状态与今日统计。"""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_admin
from ..models import Account, Admin, Task
from ..runner import queue as q
from ..schemas import DashboardSummary
from .tasks import _to_out

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
async def summary(session: AsyncSession = Depends(get_session),
                  _: Admin = Depends(current_admin)):
    """汇总：依赖存活、今日任务、成功率、最近任务。"""
    today = date.today()
    day = func.date(Task.created_at) == today

    total = (await session.execute(
        select(func.count()).select_from(Task).where(day))).scalar_one()
    ok = (await session.execute(
        select(func.count()).select_from(Task).where(day, Task.status == "success"))).scalar_one()
    failed = (await session.execute(
        select(func.count()).select_from(Task).where(day, Task.status == "failed"))).scalar_one()
    running = (await session.execute(
        select(func.count()).select_from(Task).where(Task.status == "running"))).scalar_one()
    last_run = (await session.execute(
        select(func.max(Task.created_at)))).scalar_one()
    last_err = (await session.execute(
        select(Task.error_message).where(Task.status == "failed")
        .order_by(Task.created_at.desc()).limit(1))).scalar_one_or_none() or ""

    # 依赖探活
    db_ok = True
    try:
        await session.execute(select(1))
    except Exception:
        db_ok = False

    redis_ok, worker_alive = False, False
    try:
        r = q.get_redis()
        try:
            redis_ok = bool(await r.ping())
            hb = await r.get(q.WORKER_HB)
            worker_alive = bool(hb)
        finally:
            await r.aclose()
    except Exception:
        redis_ok = False

    rows = (await session.execute(
        select(Task, Account.label).join(Account, Task.account_id == Account.id)
        .order_by(Task.created_at.desc()).limit(8))).all()

    return DashboardSummary(
        worker_alive=worker_alive, db_ok=db_ok, redis_ok=redis_ok,
        today_total=total, today_success=ok, today_failed=failed,
        success_rate=round(ok / total, 4) if total else 0.0,
        last_run_at=last_run, running_count=running, last_error=last_err,
        recent_tasks=[_to_out(t, lbl) for t, lbl in rows])
