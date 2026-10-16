"""安全原语测试：哈希、加解密、会话、脱敏。"""
import pytest

from app.security import (decrypt_secret, encrypt_secret, hash_password, issue_session,
                          redact, redact_mapping, verify_password, verify_session)


def test_password_hash_roundtrip():
    h = hash_password("s3cret!")
    assert h != "s3cret!"                    # 不能明文
    assert verify_password("s3cret!", h)
    assert not verify_password("wrong", h)


def test_credential_encrypt_roundtrip():
    blob = encrypt_secret("5201314@Zqs")
    assert "5201314" not in blob             # 密文里不能出现明文
    assert blob.startswith("v1:")
    assert decrypt_secret(blob) == "5201314@Zqs"


def test_decrypt_rejects_bad_format():
    with pytest.raises(ValueError):
        decrypt_secret("not-a-valid-blob")


def test_session_roundtrip_and_tamper():
    token = issue_session(1, "admin")
    assert verify_session(token) == (1, "admin")
    # 篡改签名必须失败
    body, _sig = token.split(".", 1)
    assert verify_session(body + ".deadbeef") is None
    assert verify_session("garbage") is None


def test_redact_masks_secrets():
    s = 'password=abc123 cookie=MOD_AUTH_CAS=xyz token: "abcdef"'
    out = redact(s)
    assert "abc123" not in out
    assert "xyz" not in out
    assert "abcdef" not in out


def test_redact_masks_long_ids():
    assert "20251260291" not in redact("学号 20251260291 已登录")


def test_redact_keeps_coordinates_readable():
    """经纬度不是敏感信息，且排查问题必须看得见，不能被长数字规则误伤。"""
    for t in ("经度 115.4857593387725",
              "lat=35.28727324839333 lon=115.48551769653469",
              "115.4857593387725,35.286599995552024"):
        assert "*" not in redact(t), f"坐标被误打码: {t}"


def test_redact_mapping_hides_sensitive_keys():
    out = redact_mapping({"username": "u", "password": "p", "nested": {"cookie": "c"}})
    assert out["password"] == "***"
    assert out["nested"]["cookie"] == "***"
    assert out["username"] == "u"
