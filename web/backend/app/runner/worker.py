"""独立 Worker：消费队列、执行任务、写状态与日志。

启动： python -m app.runner.worker
生命周期： SIGTERM/SIGINT 时置停止位，等当前任务收尾后退出（优雅关闭）。
"""
import asyncio
import json
import os
import signal
import time
from datetime import datetime, timezone

from sqlalchemy import select

from ..config import get_settings
from ..db import SessionLocal
from ..models import Account, Task, TaskLog
from ..security import decrypt_secret
from . import queue as q
from .adapter import run_sign

_stopping = False
_settings = get_settings()

# 单任务日志累计上限，超出后只记一条截断提示
_log_bytes: dict[str, int] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _handle_signal(signum, _frame):
    """优雅关闭：只置标志，不打断进行中的任务。"""
    global _stopping
    _stopping = True
    print(f"[worker] 收到信号 {signum}，等待当前任务结束…", flush=True)


async def _write_log(task_id: int, seq: int, level: str, message: str) -> None:
    """落库一条日志。超过上限则只保留截断提示。"""
    key = str(task_id)
    used = _log_bytes.get(key, 0)
    if used > _settings.max_task_log_bytes:
        return
    _log_bytes[key] = used + len(message.encode("utf-8"))
    async with SessionLocal() as s:
        s.add(TaskLog(task_id=task_id, seq=seq, level=level, message=message))
        await s.commit()


async def _set_status(task_id: int, **fields) -> None:
    """更新任务字段。"""
    async with SessionLocal() as s:
        t = await s.get(Task, task_id)
        if not t:
            return
        for k, v in fields.items():
            setattr(t, k, v)
        await s.commit()


async def _is_cancelled(task_uid: str) -> bool:
    """查询取消标志位。"""
    r = q.get_redis()
    try:
        return bool(await r.exists(q.cancel_key(task_uid)))
    finally:
        await r.aclose()


async def execute(task_uid: str) -> None:
    """执行一个任务：置 running → 调适配器 → 置终态。"""
    async with SessionLocal() as s:
        task = (await s.execute(
            select(Task).where(Task.task_uid == task_uid))).scalar_one_or_none()
        if not task:
            return
        account = await s.get(Account, task.account_id)
        if not account:
            await _set_status(task.id, status="failed", error_code="account_missing",
                              error_message="账号不存在", finished_at=_now())
            return
        try:
            password = decrypt_secret(account.password_enc)
        except Exception as exc:
            await _set_status(task.id, status="failed", error_code="credential_broken",
                              error_message=f"凭据无法解密：{exc}", finished_at=_now())
            return
        task_id, timeout = task.id, task.timeout_sec
        dry = task.dry_run
        student_id = account.student_id
        fence, lon, lat = account.fence_address, account.longitude, account.latitude
        photo, dev, label = account.photo_path, account.device_id, account.label

    started = _now()
    await _set_status(task_id, status="running", started_at=started, current_step="启动中")
    await q.publish_log(task_uid, {"type": "status", "status": "running",
                                   "step": "启动中", "ts": started.isoformat()})

    seq = 0
    ok, err_code, err_msg, step = False, "", "", ""
    cancel_check = lambda: asyncio.get_event_loop().create_task(_is_cancelled(task_uid))  # noqa: E731

    # 用同步谓词包装异步取消查询：适配器每 0.5s 调一次
    cancelled_flag = {"v": False}

    async def _poll_cancel():
        while not _stopping:
            cancelled_flag["v"] = await _is_cancelled(task_uid)
            await asyncio.sleep(0.5)

    poller = asyncio.create_task(_poll_cancel())
    try:
        async for ev in run_sign(student_id=student_id, password=password,
                                 dry_run=dry, timeout=timeout,
                                 position=fence, longitude=lon, latitude=lat,
                                 photo=photo, device_id=dev, label=label,
                                 task_uid=task_uid,
                                 should_cancel=lambda: cancelled_flag["v"] or _stopping):
            if ev["type"] == "captcha":
                # 脚本已出图并在等网页提交格子号；把目标名推到前端弹面板
                step = "等待验证码：%s" % ev["target"]
                await _set_status(task_id, current_step=step)
                await q.publish_log(task_uid, {"type": "captcha", "target": ev["target"],
                                               "step": step})
            elif ev["type"] == "step":
                step = ev["step"]
                await _set_status(task_id, current_step=step)
                await q.publish_log(task_uid, {"type": "step", "step": step})
            elif ev["type"] == "log":
                seq += 1
                await _write_log(task_id, seq, ev["level"], ev["message"])
                await q.publish_log(task_uid, {"type": "log", "seq": seq,
                                               "level": ev["level"],
                                               "message": ev["message"]})
            elif ev["type"] == "done":
                ok = ev["ok"]
                err_code = ev.get("error_code", "")
                err_msg = ev.get("error_message", "")
    finally:
        poller.cancel()

    finished = _now()
    duration = int((finished - started).total_seconds() * 1000)
    if cancelled_flag["v"]:
        status, err_code = "cancelled", "cancelled"
        err_msg = err_msg or "任务被取消"
    else:
        status = "success" if ok else "failed"

    await _set_status(task_id, status=status, finished_at=finished, duration_ms=duration,
                      error_code=err_code, error_message=err_msg,
                      current_step=step or "结束")
    await q.publish_log(task_uid, {"type": "done", "status": status, "ok": ok,
                                   "error_code": err_code, "error_message": err_msg,
                                   "duration_ms": duration,
                                   "ts": finished.isoformat()})


async def main() -> None:
    """主循环：读 Stream → 执行 → 续读。"""
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    r = q.get_redis()
    last_id = "$"
    print("[worker] 就绪，等待任务…", flush=True)
    try:
        while not _stopping:
            try:
                # 心跳：前端据此判断 Worker 是否存活
                await r.set(q.WORKER_HB, str(int(time.time())), ex=60)
                resp = await r.xread({q.QUEUE_KEY: last_id}, block=3000, count=1)
                if not resp:
                    continue
                for _stream, entries in resp:
                    for entry_id, fields in entries:
                        last_id = entry_id
                        uid = fields.get("task_uid")
                        if uid:
                            await execute(uid)
            except Exception as exc:            # 队列异常不应让 Worker 退出
                print(f"[worker] 循环异常：{exc}", flush=True)
                await asyncio.sleep(2)
    finally:
        await r.aclose()
        print("[worker] 已退出", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
