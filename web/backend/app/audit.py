"""审计日志写入。所有敏感操作都必须留痕。"""
from sqlalchemy.ext.asyncio import AsyncSession

from .models import AuditLog
from .security import redact


async def record(session: AsyncSession, *, actor: str, action: str,
                 target: str = "", detail: str = "", ip: str = "") -> None:
    """写入一条审计记录。detail 会先脱敏，避免密码/令牌进库。"""
    session.add(AuditLog(actor=actor, action=action, target=target,
                         detail=redact(detail), ip=ip))
    await session.flush()
