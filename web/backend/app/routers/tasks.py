"""任务路由：创建、查询、取消、重试。API 只入队，不执行。"""
import json
import os
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .. import audit
from ..config import get_settings
from ..db import get_session
from ..deps import csrf_protect, current_admin
from ..models import Account, Admin, Task, TaskLog
from ..runner import queue as q
from ..schemas import (CaptchaAnswer, OkResponse, TaskBatchCreate, TaskBatchItem,
                       TaskBatchOut, TaskCreate, TaskDetailOut, TaskListOut,
                       TaskLogOut, TaskOut)

router = APIRouter(prefix="/api/v1/tasks", tags=["tasks"],
                   dependencies=[Depends(csrf_protect)])
_s = get_settings()

# 与 Worker 子进程共享的仓库根：脚本 cwd 即仓库根，验证码文件按此路径读写
REPO_ROOT = os.environ.get("REPO_ROOT") or os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))


def _captcha_paths(task_uid: str) -> tuple[str, str]:
    """(拼图路径, 答案路径)。与 sign_final.py 的 _cap_web_paths 必须一致。"""
    return (os.path.join(REPO_ROOT, "cap", f"sheet_{task_uid}.jpg"),
            os.path.join(REPO_ROOT, f".captcha_answer_{task_uid}.json"))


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


async def _create_one(session: AsyncSession, account_id: int, dry_run: bool,
                      timeout_sec: int | None, max_retries: int | None,
                      idempotency_key: str | None = None):
    """建一条任务（不 commit、不入队）。返回 (task, acc, err)；err 非空表示失败。

    幂等：同账号 + 同业务日 + 同键只允许一条，命中已有记录时原样返回（算成功）。
    """
    acc = await session.get(Account, account_id)
    if not acc:
        return None, None, f"账号 {account_id} 不存在"
    if not acc.enabled:
        return None, acc, f"账号「{acc.label}」已停用"

    biz = date.today().isoformat()
    idem = idempotency_key or (f"{biz}-dry" if dry_run else biz)

    def _find():
        return select(Task).where(
            Task.account_id == acc.id, Task.task_type == "attendance",
            Task.biz_date == biz, Task.idempotency_key == idem)

    existing = (await session.execute(_find())).scalars().first()
    if existing:
        return existing, acc, ""

    import json
    task = Task(
        task_uid=str(uuid.uuid4()), account_id=acc.id, task_type="attendance",
        status="pending", dry_run=dry_run,
        params_summary=json.dumps({
            "label": acc.label, "fence": acc.fence_address,
            "dry_run": dry_run, "photo": acc.photo_path,
        }, ensure_ascii=False),
        timeout_sec=timeout_sec or _s.default_timeout,
        max_retries=max_retries if max_retries is not None else _s.default_retries,
        idempotency_key=idem, biz_date=biz)
    session.add(task)
    try:
        await session.flush()
    except IntegrityError:
        # 并发重复提交：回滚后取已存在的那条
        await session.rollback()
        dup = (await session.execute(_find())).scalars().first()
        if dup:
            return dup, acc, ""
        raise
    return task, acc, ""


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(payload: TaskCreate, request: Request,
                      session: AsyncSession = Depends(get_session),
                      admin: Admin = Depends(current_admin)):
    """创建任务并入队。同账号同日期同幂等键只允许一条，重复提交返回已有任务。"""
    task, acc, err = await _create_one(session, payload.account_id, payload.dry_run,
                                       payload.timeout_sec, payload.max_retries,
                                       payload.idempotency_key)
    if err:
        raise HTTPException(status.HTTP_404_NOT_FOUND if acc is None
                            else status.HTTP_400_BAD_REQUEST, err)
    await audit.record(session, actor=admin.username, action="task_create",
                       target=task.task_uid, detail=f"账号 {acc.id} dry_run={payload.dry_run}",
                       ip=request.client.host if request.client else "")
    await session.commit()

    await q.enqueue(task.task_uid)
    return _to_out(task, acc.label)


@router.post("/batch", response_model=TaskBatchOut, status_code=status.HTTP_201_CREATED)
async def create_tasks_batch(payload: TaskBatchCreate, request: Request,
                             session: AsyncSession = Depends(get_session),
                             admin: Admin = Depends(current_admin)):
    """批量创建：给多个账号各建一条任务并入队。逐账号独立成败，互不影响。"""
    items: list[TaskBatchItem] = []
    for aid in payload.account_ids:
        try:
            task, acc, err = await _create_one(session, aid, payload.dry_run,
                                               payload.timeout_sec, payload.max_retries)
        except Exception as e:                       # 单账号异常不拖垮整批
            await session.rollback()
            items.append(TaskBatchItem(account_id=aid, ok=False,
                                       message=f"创建异常：{str(e)[:120]}"))
            continue
        if err:
            items.append(TaskBatchItem(account_id=aid,
                                       account_label=acc.label if acc else "",
                                       ok=False, message=err))
        else:
            items.append(TaskBatchItem(account_id=aid, account_label=acc.label,
                                       ok=True, task_uid=task.task_uid))
    await audit.record(session, actor=admin.username, action="task_create_batch",
                       target=",".join(str(i) for i in payload.account_ids),
                       detail=f"批量 {len(payload.account_ids)} 账号 dry_run={payload.dry_run}",
                       ip=request.client.host if request.client else "")
    await session.commit()
    for it in items:
        if it.ok:
            await q.enqueue(it.task_uid)
    created = sum(1 for i in items if i.ok)
    return TaskBatchOut(items=items, created=created, failed=len(items) - created)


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


@router.get("/{task_uid}/captcha")
async def get_captcha(task_uid: str, _: Admin = Depends(current_admin)):
    """取该任务的验证码拼图。

    脚本出图后落在 cap/sheet_<uid>.jpg；文件不存在 = 当前不需要验证码。
    前端用 404 判断"没有待解验证码"，故这里不抛异常。
    """
    sheet, _ans = _captcha_paths(task_uid)
    if not os.path.isfile(sheet):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "当前没有待解的验证码")
    # 加 no-store：每次重出图文件名相同，避免浏览器拿旧图
    return FileResponse(sheet, media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})


@router.post("/{task_uid}/captcha", response_model=OkResponse)
async def submit_captcha(task_uid: str, payload: CaptchaAnswer, request: Request,
                         session: AsyncSession = Depends(get_session),
                         admin: Admin = Depends(current_admin)):
    """提交验证码格子号（如 "1 3 4"）。空串表示放弃，Worker 会尽快失败退出。

    实现方式是写一个答案文件，脚本每 2 秒轮询它。跨进程通信用文件而非 Redis，
    是为了让 sign_final.py 保持零外部依赖（命令行也能单独跑）。
    """
    t = (await session.execute(
        select(Task).where(Task.task_uid == task_uid))).scalar_one_or_none()
    if not t:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")
    if t.status not in ("pending", "running"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"任务已是终态（{t.status}）")

    _sheet, ans = _captcha_paths(task_uid)
    try:
        with open(ans, "w") as fh:
            json.dump({"tiles": (payload.tiles or "").strip()}, fh)
    except OSError as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                            f"写入验证码答案失败：{exc}")
    await audit.record(session, actor=admin.username, action="captcha_submit",
                       target=task_uid, detail=f"tiles={payload.tiles!r}",
                       ip=request.client.host if request.client else "")
    await session.commit()
    return OkResponse(message="已提交，等待验证" if payload.tiles.strip() else "已放弃")
