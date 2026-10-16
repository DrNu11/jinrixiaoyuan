"""账号路由。响应一律脱敏，密码只进不出。"""
import os
import re
import uuid

from fastapi import (APIRouter, Depends, File, HTTPException, Request, UploadFile,
                     status)
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import audit
from ..db import get_session
from ..deps import csrf_protect, current_admin
from ..models import Account, Admin
from ..schemas import (AccountCreate, AccountOut, AccountTestResult, AccountUpdate,
                       OkResponse)
from ..security import encrypt_secret

router = APIRouter(prefix="/api/v1/accounts", tags=["accounts"],
                   dependencies=[Depends(csrf_protect)])

# 与 Worker 共享的仓库根：上传的照片放这里，脚本以仓库根为 cwd
REPO_ROOT = os.environ.get("REPO_ROOT") or os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))


def _mask_student(sid: str) -> str:
    """学号打码：保留前 2 后 2。"""
    if len(sid) <= 4:
        return "*" * len(sid)
    return f"{sid[:2]}{'*' * (len(sid) - 4)}{sid[-2:]}"


def _to_out(a: Account) -> AccountOut:
    """ORM → 脱敏 DTO。"""
    return AccountOut(
        id=a.id, label=a.label, student_id_masked=_mask_student(a.student_id),
        tenant_id=a.tenant_id, fence_address=a.fence_address,
        longitude=a.longitude, latitude=a.latitude,
        device_id=a.device_id,
        device_id_tail=a.device_id[-4:] if a.device_id else "",
        photo_path=a.photo_path, enabled=a.enabled,
        has_password=bool(a.password_enc),
        created_at=a.created_at, updated_at=a.updated_at)


ALLOWED_IMAGE = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAX_PHOTO_BYTES = 8 * 1024 * 1024


@router.post("/photo")
async def upload_photo(file: UploadFile = File(...),
                       _: Admin = Depends(current_admin)):
    """上传打卡照片。

    存到仓库根的 uploads/ 下（与 Worker 共享的目录），返回**相对仓库根**的路径，
    这样脚本以仓库根为 cwd 时能直接找到。只接受图片，限 8MB。
    """
    if file.content_type not in ALLOWED_IMAGE:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"只支持 JPG / PNG / WebP，收到 {file.content_type}")
    data = await file.read()
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "图片不能超过 8MB")
    if len(data) < 64:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "文件内容为空或损坏")

    up_dir = os.path.join(REPO_ROOT, "uploads")
    os.makedirs(up_dir, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ALLOWED_IMAGE[file.content_type]}"
    with open(os.path.join(up_dir, name), "wb") as fh:
        fh.write(data)
    # 返回相对仓库根的路径：脚本 cwd 即仓库根
    return {"path": f"uploads/{name}", "bytes": len(data)}


@router.get("/photo/{name}")
async def preview_photo(name: str, _: Admin = Depends(current_admin)):
    """按文件名回读已上传照片，供界面预览。文件名做白名单校验，防目录穿越。"""
    if not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", name):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "文件名非法")
    path = os.path.join(REPO_ROOT, "uploads", name)
    if not os.path.isfile(path):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "照片不存在")
    return FileResponse(path)


@router.get("", response_model=list[AccountOut])
async def list_accounts(session: AsyncSession = Depends(get_session),
                        _: Admin = Depends(current_admin)):
    """列出全部账号（脱敏）。"""
    rows = (await session.execute(select(Account).order_by(Account.id))).scalars().all()
    return [_to_out(a) for a in rows]


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
async def create_account(payload: AccountCreate, request: Request,
                         session: AsyncSession = Depends(get_session),
                         admin: Admin = Depends(current_admin)):
    """新增账号。密码立即加密入库。"""
    dup = (await session.execute(
        select(Account).where(Account.student_id == payload.student_id))).scalar_one_or_none()
    if dup:
        raise HTTPException(status.HTTP_409_CONFLICT, "该学号已存在")
    acc = Account(
        label=payload.label, student_id=payload.student_id,
        password_enc=encrypt_secret(payload.password),      # 只存密文
        tenant_id=payload.tenant_id, fence_address=payload.fence_address,
        longitude=payload.longitude, latitude=payload.latitude,
        device_id=payload.device_id, photo_path=payload.photo_path,
        enabled=payload.enabled)
    session.add(acc)
    await session.flush()
    await audit.record(session, actor=admin.username, action="account_create",
                       target=str(acc.id), detail=f"学号 {payload.student_id}",
                       ip=request.client.host if request.client else "")
    await session.commit()
    return _to_out(acc)


@router.patch("/{account_id}", response_model=AccountOut)
async def update_account(account_id: int, payload: AccountUpdate, request: Request,
                         session: AsyncSession = Depends(get_session),
                         admin: Admin = Depends(current_admin)):
    """更新账号。password 留空表示不改密码。"""
    acc = await session.get(Account, account_id)
    if not acc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "账号不存在")
    data = payload.model_dump(exclude_unset=True)
    if data.pop("password", None):
        acc.password_enc = encrypt_secret(payload.password or "")
    for k, v in data.items():
        if v is not None:
            setattr(acc, k, v)
    await audit.record(session, actor=admin.username, action="account_update",
                       target=str(account_id), detail=",".join(data.keys()),
                       ip=request.client.host if request.client else "")
    await session.commit()
    return _to_out(acc)


@router.delete("/{account_id}", response_model=OkResponse)
async def delete_account(account_id: int, request: Request,
                         session: AsyncSession = Depends(get_session),
                         admin: Admin = Depends(current_admin)):
    """删除账号（级联删除其任务）。"""
    acc = await session.get(Account, account_id)
    if not acc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "账号不存在")
    await session.delete(acc)
    await audit.record(session, actor=admin.username, action="account_delete",
                       target=str(account_id),
                       ip=request.client.host if request.client else "")
    await session.commit()
    return OkResponse(message="已删除")


@router.post("/{account_id}/test", response_model=AccountTestResult)
async def test_account(account_id: int, session: AsyncSession = Depends(get_session),
                       _: Admin = Depends(current_admin)):
    """连接测试：用 dry-run 跑一次登录，验证凭据是否可用。"""
    acc = await session.get(Account, account_id)
    if not acc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "账号不存在")
    from ..runner.adapter import run_sign
    from ..security import decrypt_secret
    try:
        password = decrypt_secret(acc.password_enc)
    except Exception:
        return AccountTestResult(ok=False, message="凭据无法解密，请重新设置密码")
    step = ""
    async for ev in run_sign(student_id=acc.student_id, password=password,
                             dry_run=True, timeout=60):
        if ev["type"] == "step":
            step = ev["step"]
        if ev["type"] == "done":
            if ev["ok"]:
                return AccountTestResult(ok=True, message=f"连接成功（{step}）")
            return AccountTestResult(ok=False, message=ev.get("error_message") or "连接失败")
    return AccountTestResult(ok=False, message="测试未完成")
