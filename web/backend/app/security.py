"""安全原语：密码哈希、凭据加密、会话签名、脱敏。

凭据加密使用 AES-256-GCM，密钥从环境变量 CREDENTIAL_KEY 读取（32 字节 base64）。
密文格式：v1:<nonce_b64>:<ct_b64>
"""
import base64
import hashlib
import hmac
import os
import re
import secrets
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import get_settings

_ph = PasswordHasher()

# ---------------------------------------------------------------- 密码哈希

def hash_password(raw: str) -> str:
    """Argon2id 哈希管理员密码。"""
    return _ph.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    """校验管理员密码，失败返回 False 而不是抛异常。"""
    try:
        return _ph.verify(hashed, raw)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


# ---------------------------------------------------------------- 凭据加密

def _cred_key() -> bytes:
    """读取并校验 32 字节凭据密钥。生产环境缺失时直接失败，避免降级成明文。"""
    s = get_settings()
    if not s.credential_key:
        if s.production:
            raise RuntimeError("CREDENTIAL_KEY 未配置，拒绝以明文保存凭据")
        # 开发环境用固定派生值，保证重启后能解开旧数据
        return hashlib.sha256(b"dev-credential-key").digest()
    raw = base64.b64decode(s.credential_key)
    if len(raw) != 32:
        raise RuntimeError("CREDENTIAL_KEY 必须是 32 字节的 base64")
    return raw


def encrypt_secret(plain: str) -> str:
    """加密凭据字段，返回 v1:<nonce>:<ct> 形式。"""
    nonce = os.urandom(12)
    ct = AESGCM(_cred_key()).encrypt(nonce, plain.encode("utf-8"), None)
    return "v1:%s:%s" % (base64.b64encode(nonce).decode(), base64.b64encode(ct).decode())


def decrypt_secret(blob: str) -> str:
    """解密凭据字段。格式不合法或密钥不匹配时抛 ValueError。"""
    try:
        ver, nonce_b64, ct_b64 = blob.split(":", 2)
    except ValueError as exc:
        raise ValueError("凭据密文格式非法") from exc
    if ver != "v1":
        raise ValueError("不支持的凭据密文版本")
    nonce = base64.b64decode(nonce_b64)
    ct = base64.b64decode(ct_b64)
    return AESGCM(_cred_key()).decrypt(nonce, ct, None).decode("utf-8")


# ---------------------------------------------------------------- 会话令牌

def issue_session(admin_id: int, username: str) -> str:
    """签发会话令牌：base64(payload).hmac。无状态，服务端不存 session。"""
    exp = int(time.time()) + get_settings().session_ttl
    payload = "%d|%s|%d|%s" % (admin_id, username, exp, secrets.token_hex(8))
    body = base64.urlsafe_b64encode(payload.encode()).decode()
    sig = hmac.new(get_settings().secret_key.encode(), body.encode(), hashlib.sha256).hexdigest()
    return "%s.%s" % (body, sig)


def verify_session(token: str) -> tuple[int, str] | None:
    """校验会话令牌，返回 (admin_id, username)；无效或过期返回 None。"""
    try:
        body, sig = token.split(".", 1)
    except ValueError:
        return None
    expect = hmac.new(get_settings().secret_key.encode(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expect):
        return None
    try:
        payload = base64.urlsafe_b64decode(body).decode()
        admin_id, username, exp, _ = payload.split("|", 3)
    except Exception:
        return None
    if int(exp) < int(time.time()):
        return None
    return int(admin_id), username


def new_csrf_token() -> str:
    """生成 CSRF 双提交令牌。"""
    return secrets.token_urlsafe(32)


# ---------------------------------------------------------------- 脱敏

# 命中即整体替换为 ***
_SECRET_KEYS = ("password", "passwd", "pwd", "cookie", "token", "secret",
                "authorization", "credential", "session")


def redact(text: str) -> str:
    """对任意文本做脱敏：手机号/学号样式的长数字、Cookie、token 一律打码。"""
    if not text:
        return text
    out = text
    # Cookie / Set-Cookie 头
    out = re.sub(r"(?i)(set-)?cookie\s*[:=]\s*[^\s;]+", r"\1cookie=***", out)
    # key=value 形式的敏感字段
    for k in _SECRET_KEYS:
        out = re.sub(r"(?i)(%s[\"']?\s*[:=]\s*[\"']?)([^\s,\"'&}]{2,})" % k,
                     r"\1***", out)
    # Bearer / Basic
    out = re.sub(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9\-._~+/=]+", r"\1 ***", out)
    # 长数字串（学号 / 手机号），保留前 2 后 2
    # 前后不能紧邻小数点或数字，否则会把经纬度也打码（坐标非敏感，且妨碍排查）
    out = re.sub(r"(?<![\d.])(\d{2})\d{6,}(\d{2})(?![\d.])", r"\1******\2", out)
    return out


def redact_mapping(data: dict) -> dict:
    """递归脱敏字典，敏感键直接整值为 ***。"""
    def walk(v):
        if isinstance(v, dict):
            return {k: ("***" if any(s in k.lower() for s in _SECRET_KEYS) else walk(x))
                    for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, str):
            return redact(v)
        return v
    return walk(data)
