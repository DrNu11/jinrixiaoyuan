"""任务队列：Redis Stream 入队 + pub/sub 日志通道。"""
import json

import redis.asyncio as aioredis

from ..config import get_settings

QUEUE_KEY = "cpd:tasks"
CANCEL_PREFIX = "cpd:cancel:"
LOG_PREFIX = "cpd:log:"
WORKER_HB = "cpd:worker:heartbeat"


def get_redis() -> aioredis.Redis:
    """同步客户端工厂（连接串来自配置）。"""
    return aioredis.from_url(get_settings().redis_url, decode_responses=True)


async def enqueue(task_uid: str) -> None:
    """把任务 uid 投进队列。"""
    r = get_redis()
    try:
        await r.xadd(QUEUE_KEY, {"task_uid": task_uid})
    finally:
        await r.aclose()


async def publish_log(task_uid: str, payload: dict) -> None:
    """发布一条日志/状态事件，SSE 端订阅同名频道。"""
    r = get_redis()
    try:
        await r.publish(LOG_PREFIX + task_uid, json.dumps(payload, ensure_ascii=False))
    finally:
        await r.aclose()


def cancel_key(task_uid: str) -> str:
    """取消标志位 key。"""
    return CANCEL_PREFIX + task_uid
