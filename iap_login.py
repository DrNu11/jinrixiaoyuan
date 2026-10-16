"""菏泽职业学院 · 今日校园 IAP 登录模块

替换 JRXY-AutoSign-Reborn 中不适用的 CAS 扫码流程（core.py:244-303）。

依据（全部为实测，非推断）：
  - 登录页  https://hezevc.campusphere.net/iap/login/mobile.html
  - 加密算法 /iap/login/script/encrypt.js  （encryptPassword / encryptAES / getAesString）
  - 引导接口 POST /iap/security/lt  → {_encryptSalt, _lt, needCaptcha}
  - 登录接口 POST /iap/doLogin      → {resultCode:...}
  - 表单字段 /iap/login/js/chunk-common.js → form{username, password, captcha}

JRXY 原实现为什么会失败（实测）：
  - 它把 login_host + 硬编码 '/authserver/qrCode/get' 拼起来请求
  - 菏泽职业学院该路径返回 HTTP 502（无 authserver 后端）
  - 且 502 错误页 HTML 非空，绕过了 `if not qr_uuid` 检查，
    于是错误页被当成二维码图片保存下来，最后报「扫码超时」——
    一个指向错误方向的报错。
"""
import base64
import random
import re

import requests
import rsa
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

# ---------------------------------------------------------------------------
# 密码加密：RSA，不是 AES
#
# 依据 chunk-common.js 模块 72d6（登录 mixin）原文：
#     password: "{rsa}".concat(Object(o["e"])(this.form.password))
# 其中 o = e("90de")，其导出 e → w：
#     var w = function(t){
#         var n = "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDCpbRy...QIDAQAB";
#         var e = new JSEncrypt; e.setPublicKey(n); return e.encrypt(t);
#     }
# JSEncrypt.encrypt 用的是 RSAES-PKCS1-v1_5，输出 base64。
#
# 注意：encrypt.js 里的 AES（encryptPassword/getAesString）是遗留路径，
# 该登录页从未调用它 —— 全仓库 grep 只有定义、没有调用点。
# ---------------------------------------------------------------------------
RSA_PUBLIC_KEY_B64 = (
    'MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDCpbRy8ZoyQvRPpUDIXycglTwVDcYrLcv7P9HI4E7/'
    'TAPZiI3GN0ckTUVVWRvoo/re3uCOOJK+F+Ufh19XiRIdoPYCULsSyEjcLLiyAS09mVOzhAQco84E/'
    'lM24T7rRTVID7LIgWPewyN8Nd5vzHET4Q3qTthoL8n82BwC1iXuVQIDAQAB'
)


def _load_pubkey():
    return rsa.PublicKey.load_pkcs1_openssl_der(base64.b64decode(RSA_PUBLIC_KEY_B64))


def encrypt_password(password: str, encrypt_salt: str = None) -> str:
    """复刻登录页的密码字段：'{rsa}' + base64(RSA_PKCS1v15(password))

    encrypt_salt 参数仅为兼容旧签名保留，本页面不使用。
    """
    enc = rsa.encrypt(password.encode('utf-8'), _load_pubkey())
    return '{rsa}' + base64.b64encode(enc).decode()


# ---------------------------------------------------------------------------
# 以下 AES 实现对应 encrypt.js 的遗留路径，本登录页未使用，
# 保留以备其它 IAP 页面（部分学校仍在用 AES 方案）参考。
# ---------------------------------------------------------------------------
# 来自 encrypt.js 原文：
#   var $aes_chars = 'ABCDEFGHJKMNPQRSTWXYZabcdefhijkmnprstwxyz2345678';
AES_CHARS = 'ABCDEFGHJKMNPQRSTWXYZabcdefhijkmnprstwxyz2345678'


def random_string(n: int) -> str:
    """复刻 encrypt.js 的 randomString()"""
    return ''.join(random.choice(AES_CHARS) for _ in range(n))


def get_aes_string(data: str, key0: str, iv0: str) -> str:
    """复刻 encrypt.js 的 getAesString()：AES-CBC/Pkcs7 → base64"""
    key = key0.strip().encode('utf-8')
    iv = iv0.encode('utf-8')
    ct = AES.new(key, AES.MODE_CBC, iv).encrypt(pad(data.encode('utf-8'), 16))
    return base64.b64encode(ct).decode()


def encrypt_password_aes(password: str, encrypt_salt: str, iv: str = None) -> str:
    """遗留 AES 方案：明文前拼 64 位随机串，IV 为 16 位随机串"""
    if not encrypt_salt:
        return password
    return get_aes_string(random_string(64) + password,
                          encrypt_salt, iv or random_string(16))


def decrypt_selftest(b64: str, encrypt_salt: str, iv: str) -> str:
    """仅用于自检：用已知 IV 解回明文，验证 AES 实现正确。"""
    ct = base64.b64decode(b64)
    pt = unpad(AES.new(encrypt_salt.strip().encode(), AES.MODE_CBC,
                       iv.encode()).decrypt(ct), 16)
    return pt.decode('utf-8')


class NeedCaptcha(Exception):
    """服务端要求图形验证码"""


class IAPLogin:
    """菏泽职业学院 IAP 登录"""

    BASE = 'https://hezevc.campusphere.net'
    ENTRY = BASE + '/wec-portal-mobile/client/'
    SECURITY_LT = BASE + '/iap/security/lt'
    DO_LOGIN = BASE + '/iap/doLogin'
    CAPTCHA = BASE + '/iap/generateCaptcha'
    CHECK_CAPTCHA = BASE + '/iap/checkNeedCaptcha'

    def __init__(self, verify=False, device_id_file='.iap_device_id',
                 state_file='.iap_state.json'):
        self.verify = verify
        self.state_file = state_file
        self._lt = None
        self.cas_login_url = None
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Linux; Android 13; wv) AppleWebKit/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Origin': self.BASE,
            'Referer': self.BASE + '/iap/login/mobile.html',
        })
        self.device_id_file = device_id_file
        self.device_id = self._device_id()
        # fingerprintId: 复刻 aa07 模块的回退分支 "fp_fallback_" + deviceId
        # （真机上是 FingerprintJS 的 visitorId；库加载失败时客户端自己也用这个回退值）
        self.fingerprint_id = 'fp_fallback_' + self.device_id

    def _device_id(self) -> str:
        """复刻 aa07 模块的 deviceId：localStorage 里持久化的随机 UUID v4

        服务端无法据此绑定硬件——因为它本来就是客户端随机生成的。
        """
        import os
        import uuid
        if os.path.exists(self.device_id_file):
            v = open(self.device_id_file).read().strip()
            if v:
                return v
        v = str(uuid.uuid4())
        with open(self.device_id_file, 'w') as f:
            f.write(v)
        return v

    def check_need_captcha(self, username: str) -> bool:
        """服务端是否要求该账号输入验证码

        端点来自 zimo0o0omiz/wisedu-unified-login-api 的 IapLoginProcess.java:116：
            needcaptcha_url + "?username=" + username
        实测：正常账号返回 false；被反复试错标记的账号返回 true。
        **验证码检查发生在密码校验之前**，所以此项为 true 时无法登录。
        """
        r = self.session.get(self.CHECK_CAPTCHA, params={'username': username},
                             verify=self.verify, timeout=15)
        try:
            return bool(r.json().get('needCaptcha'))
        except Exception:
            return False

    def bootstrap(self) -> dict:
        """建立会话，取 login ticket 与加密盐

        实测（浏览器对照）：
          1. GET /wec-portal-mobile/client/  → 302 → /iap/login/mobile.html?_2lBepC=<TOKEN>
          2. **lt 就是 URL 里的 _2lBepC**，不是别的
          3. POST /iap/security/lt   body = lt=<TOKEN>   （form-urlencoded）
        """
        r = self.session.get(self.ENTRY, verify=self.verify, timeout=20)
        self.cas_login_url = r.url
        m = re.search(r'_2lBepC=([0-9a-fA-F]+)', r.url)
        if not m:
            raise RuntimeError(f'未能从登录页 URL 提取 _2lBepC: {r.url}')
        lt = m.group(1)

        r2 = self.session.post(self.SECURITY_LT, data={'lt': lt},
                               verify=self.verify, timeout=20)
        r2.raise_for_status()
        d = r2.json()
        if d.get('code') != 200:
            raise RuntimeError(f'security/lt 返回异常: {d}')
        info = d['result']
        info['_lt'] = info.get('_lt') or lt     # 以服务端返回为准，缺失则用 URL 的
        return info

    def fetch_captcha(self, lt: str = None, save_to: str = 'captcha.png') -> str:
        """下载验证码图片

        依据 chunk-common.js 原文：
            captchaSrc = "/iap/generateCaptcha?ltId=" + _lt + "&random=" + <32位随机串>
        """
        import random as _rd
        import string
        lt = lt or self._lt
        if not lt:
            raise RuntimeError('需要先 bootstrap() 取得 _lt')
        rand = ''.join(_rd.choice(string.ascii_letters + string.digits) for _ in range(32))
        r = self.session.get(f'{self.CAPTCHA}?ltId={lt}&random={rand}',
                             verify=self.verify, timeout=20,
                             headers={'Referer': self.cas_login_url or self.ENTRY})
        with open(save_to, 'wb') as f:
            f.write(r.content)
        return save_to

    def login(self, username: str, password: str, captcha: str = '') -> requests.Response:
        """复刻实测抓到的真实请求：

          headers: X-Requested-With / deviceId / fingerprintId
          body   : username, password({rsa}+...), rememberMe, lt,
                   deviceId, fingerprintId      ← device 两项 body 里也有一份
          Content-Type: application/x-www-form-urlencoded
        """
        sec = self.bootstrap()
        self._lt = sec['_lt']
        payload = {
            'username': username,
            'password': encrypt_password(password),
            'rememberMe': 'false',
            'lt': sec['_lt'],
            'deviceId': self.device_id,
            'fingerprintId': self.fingerprint_id,
        }
        if captcha:
            payload['captcha'] = captcha
        if sec.get('needCaptcha') and not captcha:
            raise NeedCaptcha('服务端要求验证码')

        headers = {
            'X-Requested-With': 'XMLHttpRequest',
            'deviceId': self.device_id,
            'fingerprintId': self.fingerprint_id,
            'Content-Type': 'application/x-www-form-urlencoded',
            'Referer': self.cas_login_url,
        }
        return self.session.post(self.DO_LOGIN, data=payload, headers=headers,
                                 verify=self.verify, timeout=20)

    def _save_state(self):
        """验证码绑定 _lt，取图与提交必须同一会话——中间落盘一次。"""
        import json
        json.dump({'lt': self._lt,
                   'cas_login_url': self.cas_login_url,
                   'device_id': self.device_id,
                   'fingerprint_id': self.fingerprint_id,
                   'cookies': self.session.cookies.get_dict()},
                  open(self.state_file, 'w'))

    def _load_state(self):
        import json
        d = json.load(open(self.state_file))
        self._lt = d['lt']
        self.cas_login_url = d['cas_login_url']
        self.device_id = d['device_id']
        self.fingerprint_id = d['fingerprint_id']
        self.session.cookies.update(d['cookies'])

    def login_prepared(self, username: str, password: str, captcha: str = ''):
        """用已 bootstrap 的会话提交（不再重新取 _lt，保证验证码绑定不失效）"""
        payload = {
            'username': username,
            'password': encrypt_password(password),
            'rememberMe': 'false',
            'lt': self._lt,
            'deviceId': self.device_id,
            'fingerprintId': self.fingerprint_id,
        }
        if captcha:
            payload['captcha'] = captcha
        headers = {
            'X-Requested-With': 'XMLHttpRequest',
            'deviceId': self.device_id,
            'fingerprintId': self.fingerprint_id,
            'Content-Type': 'application/x-www-form-urlencoded',
            'Referer': self.cas_login_url,
        }
        return self.session.post(self.DO_LOGIN, data=payload, headers=headers,
                                 verify=self.verify, timeout=20)

    @staticmethod
    def explain(result_code: str) -> str:
        """chunk-common.js 内置的 resultCode 字典"""
        return {
            'SUCCESS': '成功',
            'FAIL_UPNOTMATCH': '用户名密码不匹配',
            'FAIL_UPNULL': '用户名获取密码为空',
            'LT_NULL': 'LT为空',
            'LT_NOTMATCH': 'LT安全校验失败',
            'CAPTCHA_NOTMATCH': '验证码不匹配',
            'USER_FREEZED': '用户冻结',
            'USER_STOPPED': '用户停用',
            'CAMPUS_UNKOWNHOST': '公有云平台认证-校内认证集成提供域名无法解析',
            'CAMPUS_TIMEOUT': '校内认证集成连接/响应超时',
            'ERROR': '程序发生错误',
            'REDIRECT': '重定向',
            'NO_AUTH': '没有权限',
            'MOBILE_CAPTCHA_NOTMATCH': '手机验证码不匹配',
            'MOBILE_BINDING_ERROR': '手机号绑定异常',
            'ACCOUNT_ALREADY_BINDING_MOBILE': '该账户已绑定手机号',
            'UNDER_REVIEW': '账号审核中',
        }.get(result_code, f'（未收录的 resultCode: {result_code}）')


# --------------------------------------------------------------------------
if __name__ == '__main__':
    import sys

    # ---- 验证码两步模式：step1 取图，step2 带码提交（同一会话）----
    if len(sys.argv) > 1 and sys.argv[1] == '--step1':
        import os
        c = IAPLogin()
        sec = c.bootstrap()
        c._lt = sec['_lt']
        c._save_state()
        p = c.fetch_captcha()
        print(f'  _lt     = {c._lt}')
        print(f'  验证码  = {os.path.abspath(p)}')
        print('  下一步: python iap_login.py --step2 <验证码>')
        sys.exit(0)

    if len(sys.argv) > 2 and sys.argv[1] == '--step2':
        import os
        code = sys.argv[2]
        c = IAPLogin()
        c._load_state()
        user = os.environ.get('CPD_USER')
        pwd = os.environ.get('CPD_PASS')
        resp = c.login_prepared(user, pwd, code)
        print(f'  POST /iap/doLogin -> HTTP {resp.status_code}')
        print(f'  响应: {resp.text[:800]}')
        try:
            rc = resp.json().get('resultCode')
            print(f'  resultCode = {rc}  →  {IAPLogin.explain(rc)}')
        except Exception:
            pass
        print(f'  cookies: {list(c.session.cookies.keys())}')
        sys.exit(0)

    # 自检：验证加密实现能正确往返（不涉及任何账号）
    print('== RSA 公钥加载自检 ==')
    pk = _load_pubkey()
    print(f'  密钥位数 : {pk.n.bit_length()} bit')
    print(f'  指数 e   : {pk.e}')
    pw = 'MyTestPassword123'
    enc = encrypt_password(pw)
    print(f'  明文     : {pw}')
    print(f'  密文字段 : {enc[:70]}...')
    print(f'  前缀     : {enc[:5]!r}  -> {"正确" if enc.startswith("{rsa}") else "错误"}')
    b64part = enc[5:]
    raw = base64.b64decode(b64part)
    print(f'  密文长度 : {len(raw)} 字节（RSA-1024 应为 128）')
    print(f'  base64合法: {b64part == base64.b64encode(raw).decode()}')

    # 凭据来源：命令行参数 > 环境变量（推荐，不进 shell history）
    #   CPD_USER=学号 CPD_PASS=密码 python iap_login.py
    args = sys.argv[1:]
    if len(args) == 2:
        user, pwd = args
        captcha = ''
    else:
        import os
        user = os.environ.get('CPD_USER')
        pwd = os.environ.get('CPD_PASS')
        captcha = os.environ.get('CPD_CAPTCHA', '')

    if user and pwd:
        print('\n== 实际登录 ==')
        print(f'  学号: {user[:4]}{"*" * max(0, len(user) - 4)}  密码: {"*" * len(pwd)}'
              + (f'  验证码: {captcha}' if captcha else ''))
        c = IAPLogin()
        # 先查服务端是否要求验证码（验证码检查发生在密码校验之前，为 true 则登录无解）
        nc = c.check_need_captcha(user)
        print(f'  checkNeedCaptcha = {nc}'
              + ('   ← 服务端要求验证码（验证码先于密码校验，必须先过这关）' if nc else '   ← 无需验证码'))
        try:
            resp = c.login(user, pwd, captcha)
        except NeedCaptcha:
            resp = None
        if resp is not None:
            print(f'\n  cas_login_url = {c.cas_login_url}')
            print(f'  deviceId      = {c.device_id}')
            print(f'  fingerprintId = {c.fingerprint_id}')
            print(f'  POST /iap/doLogin -> HTTP {resp.status_code}')
            print(f'  响应: {resp.text[:600]}')
            try:
                j = resp.json()
                rc = j.get('resultCode')
                print(f'  resultCode    = {rc}  →  {IAPLogin.explain(rc)}')
                print(f'  needCaptcha   = {j.get("needCaptcha")}')
            except Exception:
                j = {}
            print(f'  cookies: {list(c.session.cookies.keys())}')

        # 需要验证码：取图并落盘，交给人眼识别
        if resp is not None and j.get('needCaptcha') and not captcha:
            print('\n  [!] 服务端要求图形验证码')
            p = c.fetch_captcha()
            print(f'  验证码图片已保存: {p}')
            print('  打开图片看字符，然后重跑并带上 CPD_CAPTCHA=xxxx')
            sys.exit(3)
    else:
        print('\n（未提供凭据，仅做自检。用法：CPD_USER=学号 CPD_PASS=密码 python iap_login.py）')
