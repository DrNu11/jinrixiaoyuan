"""ORM 模型。凭据字段一律存密文，绝不明文落库。"""
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, func,
)

# SQLite 下 BIGINT 主键不会自增，测试环境用 INTEGER 变体
BigIntPK = BigInteger().with_variant(Integer, "sqlite")
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Admin(Base):
    """管理员账号（本系统只有管理员，没有对外注册）。"""
    __tablename__ = "admin"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))  # Argon2
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Account(Base):
    """被托管的今日校园账号。凭据以 AES-GCM 密文保存。"""
    __tablename__ = "account"

    id: Mapped[int] = mapped_column(primary_key=True)
    # 显示用别名，不参与认证
    label: Mapped[str] = mapped_column(String(64))
    # 学号：非敏感，明文存（用于列表展示与去重）
    student_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # 密码密文（AES-GCM，格式见 security.py）
    password_enc: Mapped[str] = mapped_column(Text)
    # 学校租户标识
    tenant_id: Mapped[str] = mapped_column(String(64), default="")
    # 围栏地址（签到位置）
    fence_address: Mapped[str] = mapped_column(String(128), default="")
    longitude: Mapped[str] = mapped_column(String(32), default="")
    latitude: Mapped[str] = mapped_column(String(32), default="")
    # 设备标识：服务端校验账号↔设备绑定，须与真机一致
    device_id: Mapped[str] = mapped_column(String(64), default="")
    # 打卡照片路径（服务端本地文件）
    photo_path: Mapped[str] = mapped_column(String(255), default="myphoto.jpg")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    tasks: Mapped[list["Task"]] = relationship(back_populates="account")


class Task(Base):
    """一次任务执行记录。"""
    __tablename__ = "task"
    __table_args__ = (
        # 幂等：同一账号 + 同一业务日期 + 同一类型，只允许一条成功/进行中的记录
        UniqueConstraint("account_id", "task_type", "biz_date", "idempotency_key",
                         name="uq_task_idempotency"),
        Index("ix_task_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    task_uid: Mapped[str] = mapped_column(String(36), unique=True, index=True)  # 对外暴露的 UUID
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"), index=True)
    task_type: Mapped[str] = mapped_column(String(32), default="attendance")  # attendance / probe
    # 状态机：pending → running → success | failed | cancelled
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    # dry-run：只跑到提交前，不真正签到
    dry_run: Mapped[bool] = mapped_column(Boolean, default=False)
    # 参数摘要（脱敏后的 JSON，供前端展示）
    params_summary: Mapped[str] = mapped_column(Text, default="{}")
    # 当前步骤（供脉冲轨道显示）
    current_step: Mapped[str] = mapped_column(String(64), default="")
    timeout_sec: Mapped[int] = mapped_column(Integer, default=180)
    max_retries: Mapped[int] = mapped_column(Integer, default=0)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    retry_of: Mapped[str | None] = mapped_column(String(36), nullable=True)
    # 幂等键：默认用业务日期，重复提交返回同一条
    idempotency_key: Mapped[str] = mapped_column(String(64), default="")
    biz_date: Mapped[str] = mapped_column(String(10), default="")  # YYYY-MM-DD
    # 结果
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str] = mapped_column(String(64), default="")
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    account: Mapped[Account] = relationship(back_populates="tasks")
    logs: Mapped[list["TaskLog"]] = relationship(
        back_populates="task", cascade="all, delete-orphan")


class TaskLog(Base):
    """任务日志行。seq 保证前端按序拼接，避免旧响应覆盖新状态。"""
    __tablename__ = "task_log"
    __table_args__ = (Index("ix_tasklog_task_seq", "task_id", "seq"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    level: Mapped[str] = mapped_column(String(8), default="info")  # info/warn/error
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    task: Mapped[Task] = relationship(back_populates="logs")


class AuditLog(Base):
    """审计日志：登录、账号增删改、任务创建/取消/重试。"""
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64), index=True)
    target: Mapped[str] = mapped_column(String(128), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True)


class Setting(Base):
    """键值设置表。"""
    __tablename__ = "setting"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
