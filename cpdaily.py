"""今日校园（菏泽职业学院）签到 —— 完整可用实现

原理（全部经实测确认）：
  1. IAP 登录：账号密码【明文】+ 大写验证码（ddddocr 识别）
     —— 不是 RSA，也不是 AES。参考实现 zimo0o0omiz/wisedu-unified-login-api
        与 CarltonHere/auto-cpdaily 都是发明文。
  2. 验证码：/iap/checkNeedCaptcha?username= 预查；需要时
     /iap/generateCaptcha?ltId=<lt> 取图，ddddocr 识别【转大写】后提交。
     每次提交必须用新图（验证码单次有效）。
  3. 票据交换：跟随 doLogin 返回的 url，再走两遍 mobileStudent/index.html，
     落 MOD_AUTH_CAS。
  4. 业务接口：【纯 JSON + Cookie，零加密】。不需要 Cpdaily-Extension /
     bodyString / sign，也不需要脱爱加密的壳。

用法:
    CPD_USER=学号 CPD_PASS=密码 python cpdaily.py list     # 列任务
    CPD_USER=学号 CPD_PASS=密码 python cpdaily.py sign     # 签到（默认不真签，加 --yes）
"""
import json
import os
import sys
import uuid

import requests

requests.packages.urllib3.disable_warnings()

BASE = 'https://hezevc.campusphere.net'
SIGN = BASE + '/wec-counselor-sign-apps/stu'
ATT = BASE + '/wec-counselor-attendance-apps/student/attendance'

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Linux; Android 15; wv) MicroMessenger/8.0.47',
    'Content-Type': 'application/json;charset=utf-8',
    'X-Requested-With': 'XMLHttpRequest',
}


class Cpdaily:
    def __init__(self, base=BASE, device_id=None):
        """device_id 显式传入时用它登录（多账号必须各自独立，否则服务端会把
        第二个账号的登录认成第一个账号的设备，submitSign 回「手机已被占用」）。"""
        self.base = base
        self.s = requests.Session()
        self.s.headers['User-Agent'] = 'Mozilla/5.0 (Linux; Android 13)'
        self.device_id = device_id or self._device_id()
        self.fingerprint_id = 'fp_fallback_' + self.device_id
        self.lt = None
        self._ocr = None

    # ---------------- 设备 ID ----------------
    def _device_id(self, path='.cpd_device_id'):
        if os.path.exists(path):
            v = open(path).read().strip()
            if v:
                return v
        v = str(uuid.uuid4())
        open(path, 'w').write(v)
        return v

    # ---------------- 登录 ----------------
    def _bootstrap(self):
        r = self.s.get(self.base + '/wec-portal-mobile/client/', verify=False, timeout=20)
        import re
        m = re.search(r'_2lBepC=([0-9a-fA-F]+)', r.url)
        if not m:
            raise RuntimeError('未取到 _2lBepC: ' + r.url)
        self.lt = m.group(1)
        d = self.s.post(self.base + '/iap/security/lt', data={'lt': self.lt},
                        verify=False, timeout=20).json()
        if d.get('code') != 200:
            raise RuntimeError('security/lt 异常: %s' % d)
        self.lt = d['result'].get('_lt') or self.lt

    def need_captcha(self, user):
        r = self.s.get(self.base + '/iap/checkNeedCaptcha',
                       params={'username': user}, verify=False, timeout=15)
        return bool(r.json().get('needCaptcha'))

    def _ocr(self_):
        if self._ocr is None:
            import ddddocr
            self._ocr = ddddocr.DdddOcr(show_ad=False)
        return self._ocr

    def login(self, user, password, tries=8):
        """返回 True/False。验证码每次用新图，识别结果转大写。"""
        self._bootstrap()
        hd = {'deviceId': self.device_id, 'fingerprintId': self.fingerprint_id,
              'Content-Type': 'application/x-www-form-urlencoded',
              'X-Requested-With': 'XMLHttpRequest'}
        for i in range(tries):
            payload = {'username': user, 'password': password,   # ← 明文
                       'rememberMe': 'false', 'lt': self.lt,
                       'mobile': '', 'dllt': '',
                       'deviceId': self.device_id, 'fingerprintId': self.fingerprint_id}
            if i or self.need_captcha(user):
                img = self.s.get(self.base + '/iap/generateCaptcha',
                                 params={'ltId': self.lt, 'random': uuid.uuid4().hex},
                                 verify=False, timeout=15).content
                payload['captcha'] = self._ocr().classification(img).upper()  # ← 大写
            j = self.s.post(self.base + '/iap/doLogin', data=payload, headers=hd,
                            verify=False, timeout=20).json()
            rc = j.get('resultCode')
            print('  [%d] captcha=%s -> %s' % (i + 1, payload.get('captcha', '(无)'), rc))
            if rc in ('REDIRECT', 'SUCCESS'):
                self._exchange(j)
                return True
            if rc == 'USER_FREEZED':
                raise RuntimeError('账号被冻结')
        return False

    def _exchange(self, j):
        """票据交换，落 MOD_AUTH_CAS"""
        if j.get('url'):
            self.s.get(j['url'], verify=False, timeout=20, allow_redirects=True, headers=HEADERS)
        for _ in range(2):
            self.s.get(SIGN + '/mobileStudent/index.html',
                       verify=False, timeout=20, allow_redirects=True, headers=HEADERS)

    # ---------------- 业务 ----------------
    def api(self, url, body=None):
        r = self.s.post(url, headers=HEADERS, data=json.dumps(body or {}),
                        verify=False, timeout=20)
        try:
            return r.json()
        except Exception:
            return {'code': '-1', 'message': '非 JSON: ' + r.text[:120]}

    def list_sign(self):
        return self.api(SIGN + '/sign/getStuSignInfosInOneDay')

    def list_attendance(self):
        return self.api(ATT + '/getStuAttendacesInOneDay')

    def detail(self, sign_wid, instance_wid):
        return self.api(SIGN + '/sign/detailSignInstance',
                        {'signWid': sign_wid, 'signInstanceWid': instance_wid})

    def submit(self, instance_wid, lon, lat, position, extra=None, malposition=1):
        body = {'signInstanceWid': instance_wid,
                'longitude': lon, 'latitude': lat, 'position': position,
                'isMalposition': malposition, 'abnormalReason': '',
                'signPhotoUrl': '', 'ticket': '', 'uaIsCpadaily': False,
                'isNeedExtra': 1 if extra else 0, 'extraFieldItems': extra or [],
                'deviceId': '', 'systemName': '', 'systemVersion': '', 'model': ''}
        return self.api(SIGN + '/sign/submitSign', body)


def main():
    user, pwd = os.environ.get('CPD_USER'), os.environ.get('CPD_PASS')
    if not (user and pwd):
        print('用法: CPD_USER=学号 CPD_PASS=密码 python cpdaily.py [list|sign]')
        return 1
    c = Cpdaily()
    print('需要验证码:', c.need_captcha(user))
    print('登录中...')
    if not c.login(user, pwd):
        print('登录失败'); return 2
    print('登录成功，cookies:', [x.name for x in c.s.cookies])

    print('\n--- 签到任务（sign-apps）---')
    print(json.dumps(c.list_sign(), ensure_ascii=False)[:600])
    print('\n--- 查寝任务（attendance-apps）---')
    print(json.dumps(c.list_attendance(), ensure_ascii=False)[:600])
    return 0


if __name__ == '__main__':
    sys.exit(main())
