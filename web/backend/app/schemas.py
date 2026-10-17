"""请求/响应 DTO。不直接序列化 ORM 模型，凭据字段永不回传。"""
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

TaskStatus = Literal["pending", "running", "success", "failed", "cancelled"]


# ------------------------------------------------------------------ 认证

class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class MeResponse(BaseModel):
    username: str
    created_at: datetime | None = None
    last_login_at: datetime | None = None


# ------------------------------------------------------------------ 账号

class AccountCreate(BaseModel):
    label: str = Field(min_length=1, max_length=64)
    student_id: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)
    tenant_id: str = Field(default="", max_length=64)
    fence_address: str = Field(default="", max_length=128)
    longitude: str = Field(default="", max_length=32)
    latitude: str = Field(default="", max_length=32)
    device_id: str = Field(default="", max_length=64)
    photo_path: str = Field(default="myphoto.jpg", max_length=255)
    enabled: bool = True


class AccountUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=64)
    # 留空表示不修改密码
    password: str | None = Field(default=None, max_length=256)
    tenant_id: str | None = Field(default=None, max_length=64)
    fence_address: str | None = Field(default=None, max_length=128)
    longitude: str | None = Field(default=None, max_length=32)
    latitude: str | None = Field(default=None, max_length=32)
    device_id: str | None = Field(default=None, max_length=64)
    photo_path: str | None = Field(default=None, max_length=255)
    enabled: bool | None = None


class AccountOut(BaseModel):
    """账号对外视图：只有脱敏摘要，没有密码、没有 Cookie。"""
    id: int
    label: str
    student_id_masked: str          # 已打码，如 20******91
    tenant_id: str
    fence_address: str
    longitude: str
    latitude: str
    device_id: str                  # 完整设备号（非凭据，供表单沿用）
    device_id_tail: str             # 设备号后 4 位
    photo_path: str
    enabled: bool
    has_password: bool
    created_at: datetime
    updated_at: datetime


class AccountTestResult(BaseModel):
    ok: bool
    message: str


# ------------------------------------------------------------------ 任务

class TaskCreate(BaseModel):
    account_id: int
    dry_run: bool = False
    timeout_sec: int | None = Field(default=None, ge=10, le=1800)
    max_retries: int | None = Field(default=None, ge=0, le=5)
    # 幂等键：不传则用当天日期，同一天重复提交返回同一条任务
    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("idempotency_key")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if isinstance(v, str) else v


class TaskBatchCreate(BaseModel):
    """批量创建：给多个账号各建一条任务。"""
    account_ids: list[int] = Field(min_length=1, max_length=50)
    dry_run: bool = False
    timeout_sec: int | None = Field(default=None, ge=10, le=1800)
    max_retries: int | None = Field(default=None, ge=0, le=5)


class TaskBatchItem(BaseModel):
    """批量创建的单条结果。failed 时 task_uid 为空。"""
    account_id: int
    account_label: str = ""
    ok: bool
    task_uid: str = ""
    message: str = ""


class TaskBatchOut(BaseModel):
    items: list[TaskBatchItem]
    created: int
    failed: int


class CaptchaAnswer(BaseModel):
    """网页提交的验证码格子号。空串表示放弃（让 Worker 尽快失败退出）。"""
    tiles: str = Field(default="", max_length=64)


class TaskOut(BaseModel):
    id: int
    task_uid: str
    account_id: int
    account_label: str
    task_type: str
    status: TaskStatus
    dry_run: bool
    current_step: str
    params_summary: dict[str, Any]
    timeout_sec: int
    max_retries: int
    retry_count: int
    retry_of: str | None
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    error_code: str
    error_message: str
    created_at: datetime


class TaskLogOut(BaseModel):
    seq: int
    level: str
    message: str
    created_at: datetime


class TaskDetailOut(TaskOut):
    logs: list[TaskLogOut] = []


class TaskListOut(BaseModel):
    items: list[TaskOut]
    total: int
    page: int
    page_size: int


# ------------------------------------------------------------------ 仪表盘

class DashboardSummary(BaseModel):
    worker_alive: bool
    db_ok: bool
    redis_ok: bool
    today_total: int
    today_success: int
    today_failed: int
    success_rate: float
    last_run_at: datetime | None
    running_count: int
    last_error: str
    recent_tasks: list[TaskOut]


# ------------------------------------------------------------------ 设置

class SettingsOut(BaseModel):
    default_timeout: int
    default_retries: int
    log_retention_days: int
    max_task_log_bytes: int
    production: bool


class SettingsUpdate(BaseModel):
    default_timeout: int | None = Field(default=None, ge=10, le=1800)
    default_retries: int | None = Field(default=None, ge=0, le=5)
    log_retention_days: int | None = Field(default=None, ge=1, le=365)


# ------------------------------------------------------------------ 通用

class ErrorBody(BaseModel):
    code: str
    message: str
    detail: Any = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class OkResponse(BaseModel):
    ok: bool = True
    message: str = ""
