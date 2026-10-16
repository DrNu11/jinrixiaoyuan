"""应用配置：全部来自环境变量，不硬编码任何密钥。"""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 数据库
    database_url: str = "postgresql+asyncpg://cpdaily:cpdaily@postgres:5432/cpdaily"
    # Redis
    redis_url: str = "redis://redis:6379/0"
    # 会话签名密钥（生产必须覆盖）
    secret_key: str = "dev-only-change-me"
    # 凭据字段加密密钥，32 字节 base64（生产必须覆盖）
    credential_key: str = ""
    # 首次启动的管理员（仅用于初始化，初始化后应清空）
    bootstrap_admin_user: str = "admin"
    bootstrap_admin_password: str = ""
    # 会话有效期（秒）
    session_ttl: int = 12 * 3600
    # 任务默认值
    default_timeout: int = 180
    default_retries: int = 0
    # 日志保留天数
    log_retention_days: int = 14
    # 单任务日志上限（字节）
    max_task_log_bytes: int = 2 * 1024 * 1024
    # 允许的前端来源（CSRF / CORS）
    allowed_origin: str = "http://localhost:5173"
    # 是否生产模式（影响 Cookie Secure 等）
    production: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
