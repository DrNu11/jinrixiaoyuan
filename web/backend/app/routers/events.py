"""实时日志通道：SSE。断线由前端自动重连，服务端按 task_uid 订阅 Redis 频道。"""
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import SessionLocal, get_session
from ..deps import current_admin
from ..models import Admin, Task
from ..runner import queue as q

router = APIRouter(prefix="/api/v1/tasks", tags=["events"])

# 单连接最长存活时间（秒），到时正常关闭让前端重连，避免长连接泄漏
MAX_STREAM_SECONDS = 600
# 心跳间隔（秒），用于穿透中间代理的空闲超时
HEARTBEAT_SECONDS = 15


@router.get("/{task_uid}/events")
async def task_events(task_uid: str, request: Request,
                      session: AsyncSession = Depends(get_session),
                      _: Admin = Depends(current_admin)):
    """订阅某任务的实时事件流。"""
    exists = (await session.execute(
        select(Task.id).where(Task.task_uid == task_uid))).scalar_one_or_none()
    if not exists:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "任务不存在")

    async def gen():
        """先补一条快照，再转发 Redis 增量；带心跳与总时长上限。"""
        r = q.get_redis()
        pubsub = r.pubsub()
        await pubsub.subscribe(q.LOG_PREFIX + task_uid)
        started = asyncio.get_event_loop().time()
        try:
            # 首帧快照：让刷新页面的客户端立刻拿到当前状态
            async with SessionLocal() as s:
                t = (await s.execute(select(Task).where(Task.task_uid == task_uid))).scalar_one()
                snap = {"type": "snapshot", "status": t.status, "step": t.current_step,
                        "error_code": t.error_code, "error_message": t.error_message}
            yield f"data: {json.dumps(snap, ensure_ascii=False)}\n\n"

            while True:
                if await request.is_disconnected():
                    break
                loop_now = asyncio.get_event_loop().time()
                if loop_now - started > MAX_STREAM_SECONDS:
                    yield "event: bye\ndata: {}\n\n"
                    break
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg and msg.get("data"):
                    payload = msg["data"]
                    if isinstance(payload, bytes):
                        payload = payload.decode("utf-8", "replace")
                    yield f"data: {payload}\n\n"
                else:
                    # 心跳：注释帧，前端忽略
                    yield ": ping\n\n"
                await asyncio.sleep(0.05)
        finally:
            await pubsub.unsubscribe(q.LOG_PREFIX + task_uid)
            await pubsub.aclose()
            await r.aclose()

    return StreamingResponse(gen(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",       # 让 Nginx/Caddy 不缓冲 SSE
        "Connection": "keep-alive",
    })
