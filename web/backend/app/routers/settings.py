"""系统设置：读写非敏感配置项。"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import audit
from ..config import get_settings
from ..db import get_session
from ..deps import csrf_protect, current_admin
from ..models import Admin, Setting
from ..schemas import SettingsOut, SettingsUpdate

router = APIRouter(prefix="/api/v1/settings", tags=["settings"],
                   dependencies=[Depends(csrf_protect)])
_s = get_settings()


async def _read(session: AsyncSession, key: str, default: str) -> str:
    """读设置项，缺失时返回默认值。"""
    row = (await session.execute(select(Setting).where(Setting.key == key))).scalar_one_or_none()
    return row.value if row else default


async def _write(session: AsyncSession, key: str, value: str) -> None:
    """写设置项（存在则更新）。"""
    row = (await session.execute(select(Setting).where(Setting.key == key))).scalar_one_or_none()
    if row:
        row.value = value
    else:
        session.add(Setting(key=key, value=value))


@router.get("", response_model=SettingsOut)
async def get_settings_api(session: AsyncSession = Depends(get_session),
                           _: Admin = Depends(current_admin)):
    """返回当前设置（合并环境默认值）。"""
    return SettingsOut(
        default_timeout=int(await _read(session, "default_timeout", str(_s.default_timeout))),
        default_retries=int(await _read(session, "default_retries", str(_s.default_retries))),
        log_retention_days=int(await _read(session, "log_retention_days",
                                           str(_s.log_retention_days))),
        max_task_log_bytes=_s.max_task_log_bytes,
        production=_s.production)


@router.patch("", response_model=SettingsOut)
async def update_settings_api(payload: SettingsUpdate, request: Request,
                              session: AsyncSession = Depends(get_session),
                              admin: Admin = Depends(current_admin)):
    """更新设置。"""
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        if v is not None:
            await _write(session, k, str(v))
    await audit.record(session, actor=admin.username, action="settings_update",
                       detail=",".join(data.keys()),
                       ip=request.client.host if request.client else "")
    await session.commit()
    return await get_settings_api(session, admin)
