"""任务路由：创建、查询、取消、重试。API 只入队，不执行。"""
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .. import audit
from ..config import get_settings
from ..db import get_session
from ..deps import csrf_protect, current_admin
from ..models import Account, Admin, Task, TaskLog
from ..runner import queue as q
from ..schemas import (OkResponse, TaskCreate, TaskDetailOut, TaskListOut, TaskLogOut,
                       TaskOut)

router = APIRouter(prefix="/api/v1/tasks", tags=["tasks"],
                   dependencies=[Depends(csrf_protect)])
_s = get_settings()


def _to_out(t: Task, label: str = "") -> TaskOut:
    """ORM → DTO。params_summary 已是脱敏 JSON 字符串。"""
    import json
    try:
        params = json.loads(t.params_summary or "{}")
    except Exception:
        params = {}
    return TaskOut(
        id=t.id, task_uid=t.task_uid, account_id=t.account_id, account_label=label,
        task_type=t.task_type, status=t.status, dry_run=t.dry_run,
        current_step=t.current_step, params_summary=params,
        timeout_sec=t.timeout_sec, max_retries=t.max_retries, retry_count=t.retry_count,
        retry_of=t.retry_of, started_at=t.started_at, finished_at=t.finished_at,
        duration_ms=t.duration_ms, error_code=t.error_code, error_message=t.error_message,
        created_at=t.created_at)


@router.get("", response_model=TaskListOut)
async def list_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    account_id: int | None = None,
    since: date | None = None,
    until: date | None = None,
    search: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
    _: Admin = Depends(current_admin),
):
    """分页查询任务历史，支持状态/账号/日期/关键字筛选。"""
    stmt = select(Task, Account.label).join(Account, Task.account_id == Account.id)
    if status_filter:
        stmt = stmt.where(Task.status == status_filter)
    if account_id:
        stmt = stmt.where(Task.account_id == account_id)
    if since:
        stmt = stmt.where(func.date(Task.created_at) >= since)
    if until:
        stmt = stmt.where(func.date(Task.created_at) <= until)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(Task.task_uid.ilike(like) | Task.error_message.ilike(like))

    total = (await session.execute(
        select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await session.execute(
        stmt.order_by(Task.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size))).all()
    return TaskListOut(items=[_to_out(t, lbl) for t, lbl in rows],
                       total=total, page=page, page_size=page_size)


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(payload: TaskCreate, request: Request,
                      session: AsyncSession = Depends(get_session),
                      admin: Admin = Depends(current_admin)):
    """创建任务并入队。同账号同日期同幂等键只允许一条，重复提交返回已有任务。"""
    acc = await session.get(Account, payload.account_id)
    if not acc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "账号不存在")
    if not acc.enabled:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "账号已停用")

    biz = date.today().isoformat()
    # 演练与真实提交是两回事：演练不得占用当天真实签到的幂等键
    idem = payload.idempotency_key or (f"{biz}-dry" if payload.dry_run else biz)

    # 幂等：同账号 + 同业务日 + 同键，只允许一条任务（不论状态）
    # 失败的任务由「重试」生成新记录（键带 -rN 后缀），而不是重复创建
    existing = (await session.execute(select(Task).where(
        Task.account_id == acc.id, Task.task_type == "attendance",
        Task.biz_date == biz, Task.idempotency_key == idem))).scalars().first()
    if existing:
        return _to_out(existing, acc.label)

    import json
    task = Task(
        task_uid=str(uuid.uuid4()), account_id=acc.id, task_type="attendance",
        status="pending", dry_run=payload.dry_run,
        params_summary=json.dumps({
            "label": acc.label, "fence": acc.fence_address,
            "dry_run": payload.dry_run, "photo": acc.photo_path,
        }, ensure_ascii=False),
        timeout_sec=payload.timeout_sec or _s.default_timeout,
        max_retries=payload.max_retries if payload.max_retries is not None else _s.default_retries,
        idempotency_key=idem, biz_date=biz)
    session.add(task)
    try:
        await session.flush()
    except IntegrityError:
        # 并发重复提交：回滚后返回已存在的那条
        await session.rollback()
        dup = (await session.execute(select(Task).where(
            Task.account_id == acc.id, Task.task_type == "attendance",
            Task.biz_date == biz, Task.idempotency_key == idem))).scalars().first()
        if dup:
            return _to_out(dup, acc.label)
        raise
    await audit.record(session, actor=admin.username, action="task_create",
                       target=task.task_uid, detail=f"账号 {acc.id} dry_run={payload.dry_run}",
                       ip=request.client.host if request.client else "")
    await session.commit()

    await q.enqueue(task.task_uid)
    return _to_out(task, acc.label)


@router.get("/{task_uid}", response_model=TaskDetailOut)
async def get_task(task_uid: str, session: AsyncSession = Depends(get_session),
                   _: Admin = Depends(current_admin)):
    """任务详情，含已落库的日志（实时增量走 SSE）。"""
    row = (await session.execute(
        select(Task, Account.label).join(Account, Task.account_id == Account.id)
        .where(Task.task_uid == task_uid))).first()
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")
    t, label = row
    logs = (await session.execute(
        select(TaskLog).where(TaskLog.task_id == t.id)
        .order_by(TaskLog.seq).limit(2000))).scalars().all()
    out = _to_out(t, label)
    return TaskDetailOut(**out.model_dump(),
                         logs=[TaskLogOut(seq=l.seq, level=l.level, message=l.message,
                                          created_at=l.created_at) for l in logs])


@router.post("/{task_uid}/cancel", response_model=OkResponse)
async def cancel_task(task_uid: str, request: Request,
                      session: AsyncSession = Depends(get_session),
                      admin: Admin = Depends(current_admin)):
    """取消任务：置标志位，Worker 轮询到后终止子进程。"""
    t = (await session.execute(
        select(Task).where(Task.task_uid == task_uid))).scalar_one_or_none()
    if not t:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")
    if t.status not in ("pending", "running"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"任务已是终态（{t.status}）")
    r = q.get_redis()
    try:
        await r.set(q.cancel_key(task_uid), "1", ex=3600)
    finally:
        await r.aclose()
    await audit.record(session, actor=admin.username, action="task_cancel", target=task_uid,
                       ip=request.client.host if request.client else "")
    await session.commit()
    return OkResponse(message="取消指令已下发")


@router.post("/{task_uid}/retry", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def retry_task(task_uid: str, request: Request,
                     session: AsyncSession = Depends(get_session),
                     admin: Admin = Depends(current_admin)):
    """重试：新建一条任务记录，不覆盖原记录。"""
    old = (await session.execute(
        select(Task).where(Task.task_uid == task_uid))).scalar_one_or_none()
    if not old:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")
    if old.retry_count >= old.max_retries and old.max_retries >= 0:
        # 允许手动重试，但计数继续累加，便于审计
        pass
    acc = await session.get(Account, old.account_id)
    if not acc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "账号不存在")
    import json
    task = Task(
        task_uid=str(uuid.uuid4()), account_id=old.account_id, task_type=old.task_type,
        status="pending", dry_run=old.dry_run, params_summary=old.params_summary,
        timeout_sec=old.timeout_sec, max_retries=old.max_retries,
        retry_count=old.retry_count + 1, retry_of=old.task_uid,
        # 幂等键必须唯一：同一任务可被多次重试，故加短随机后缀避免撞唯一约束
        idempotency_key=f"{old.idempotency_key}-r{old.retry_count + 1}-{uuid.uuid4().hex[:8]}",
        biz_date=old.biz_date)
    session.add(task)
    await session.flush()
    await audit.record(session, actor=admin.username, action="task_retry",
                       target=task.task_uid, detail=f"重试自 {task_uid}",
                       ip=request.client.host if request.client else "")
    await session.commit()
    await q.enqueue(task.task_uid)
    return _to_out(task, acc.label)
