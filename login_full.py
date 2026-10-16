"""一次跑完：IAP 登录（自动过图形验证码）→ 票据交换 → 落 MOD_AUTH_CAS。

为什么需要它：iap_login.py 的两步模式要人工看图输码；本脚本用 ddddocr
自动识别 generateCaptcha 的图，支持多轮重试，并把每一步的服务端原话打出来。

关键设计：
  - 验证码与 _lt 绑定，所以每轮都重新 bootstrap（新 _lt）+ 取新图 + 识别 + 立即提交
  - 密码形态可选 rsa / plain：用来判定服务端「先校验证码还是先校密码」
      · rsa   → 登录页 chunk-common.js 原文：password = "{rsa}" + JSEncrypt(pwd)
      · plain → ceajs/cea 与全部 Python/Go 实现的做法（明文）
  - 只做登录与票据交换，不碰任何业务接口

用法:
  CPD_USER=学号 CPD_PASS=密码 .venv/bin/python login_full.py [轮数] [rsa|plain]
"""
import json
import os
import sys

import requests

from iap_login import IAPLogin, NeedCaptcha, encrypt_password

requests.packages.urllib3.disable_warnings()

BASE = 'https://hezevc.campusphere.net'


def ocr_factory():
    import ddddocr
    inst = ddddocr.DdddOcr(show_ad=False)
    def run(path):
        with open(path, 'rb') as f:
            return inst.classification(f.read())
    return run


def one_round(c: IAPLogin, user, pwd, solve, mode, tag):
    """bootstrap → 取图 → OCR → doLogin。返回 (resultCode, json, captcha)"""
    sec = c.bootstrap()
    c._lt = sec['_lt']
    p = c.fetch_captcha(save_to=f'captcha_{tag}.png')
    code = solve(p)
    payload = {
        'username': user,
        'password': encrypt_password(pwd) if mode == 'rsa' else pwd,
        'rememberMe': 'false',
        'lt': sec['_lt'],
        'deviceId': c.device_id,
        'fingerprintId': c.fingerprint_id,
        'captcha': code,
    }
    headers = {
        'X-Requested-With': 'XMLHttpRequest',
        'deviceId': c.device_id,
        'fingerprintId': c.fingerprint_id,
        'Content-Type': 'application/x-www-form-urlencoded',
        'Referer': c.cas_login_url,
    }
    r = c.session.post(c.DO_LOGIN, data=payload, headers=headers,
                       verify=False, timeout=20)
    try:
        j = r.json()
    except Exception:
        j = {'_raw': r.text[:400]}
    print(f'  [{tag}/{mode}] captcha={code!r} needCaptcha(lt)={sec.get("needCaptcha")!r} '
          f'→ HTTP {r.status_code} resultCode={j.get("resultCode")!r} '
          f'needCaptcha={j.get("needCaptcha")!r}')
    if not j.get('resultCode') and j.get('_raw'):
        print(f'        raw: {j["_raw"]}')
    return j.get('resultCode'), j, code


def exchange_ticket(s, j):
    """REDIRECT: 跟随 url，并走两遍 H5 入口，落 MOD_AUTH_CAS"""
    if j.get('url'):
        u = j['url']
        print(f'  → GET {u[:110]}')
        r = s.get(u, verify=False, timeout=20, allow_redirects=True,
                  headers={'User-Agent': 'Mozilla/5.0 (Linux; Android 13; wv) AppleWebKit/537.36'})
        print(f'    HTTP {r.status_code}  最终 {r.url[:110]}')
    for u in (f'{BASE}/wec-counselor-sign-apps/stu/mobileStudent/index.html',
              f'{BASE}/wec-portal-mobile/client/'):
        r = s.get(u, verify=False, timeout=20, allow_redirects=True,
                  headers={'User-Agent': 'Mozilla/5.0 (Linux; Android 13; wv) AppleWebKit/537.36'})
        print(f'  → 入口 HTTP {r.status_code}  {u.split("/")[-1]}')
    print('  cookies: ' + (', '.join(f'{c.name}(len={len(c.value)})' for c in s.cookies) or '(空)'))


def main():
    user = os.environ.get('CPD_USER')
    pwd = os.environ.get('CPD_PASS')
    if not (user and pwd):
        print(__doc__)
        sys.exit(1)
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    mode = sys.argv[2] if len(sys.argv) > 2 else 'rsa'

    print(f'== ddddocr 初始化（mode={mode}, 最多 {rounds} 轮）==')
    solve = ocr_factory()

    c = IAPLogin()
    print(f'  deviceId      = {c.device_id}')
    print(f'  fingerprintId = {c.fingerprint_id}\n')

    for i in range(1, rounds + 1):
        try:
            rc, j, code = one_round(c, user, pwd, solve, mode, f'{mode}{i}')
        except Exception as e:
            print(f'  [{mode}{i}] 轮内异常: {type(e).__name__}: {e}')
            continue
        if rc in ('REDIRECT', 'SUCCESS'):
            print('\n== 登录成功，开始票据交换 ==')
            exchange_ticket(c.session, j)
            c._save_state()
            print(f'\n  resultCode 原话: {json.dumps(j, ensure_ascii=False)[:400]}')
            print(f'  MOD_AUTH_CAS 在场: {any(x.name == "MOD_AUTH_CAS" for x in c.session.cookies)}')
            c.session.cookies.save(f'.iap_cookies_{mode}.txt', ignore_discard=True)
            print(f'  cookie 已存 .iap_cookies_{mode}.txt')
            return 0
        if rc in ('FAIL_UPNOTMATCH', 'FAIL_UPNULL'):
            print(f'  >>> 结论：服务端先/同时校账号密码，本次模式 {mode} 下密码未通过')
            break
    else:
        print('\n达到最大轮数仍未通过')
    return 1


if __name__ == '__main__':
    sys.exit(main())
