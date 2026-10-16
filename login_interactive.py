"""交互式登录：取验证码 → 你用眼睛读 → 输入 → 完成登录并探业务接口。

为什么需要人眼：验证码有干扰线和字符粘连，程序化识别不可靠，
且这个账号已被反复试错标记，不能继续盲试。

用法（在服务器上）：
    /tmp/cpdvenv/bin/python login_interactive.py
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests
from iap_login import IAPLogin, encrypt_password, NeedCaptcha

requests.packages.urllib3.disable_warnings()

USER = os.environ.get('CPD_USER', '')
PWD = os.environ.get('CPD_PASS', '')
if not (USER and PWD):
    print('用法: CPD_USER=学号 CPD_PASS=密码 python login_interactive.py')
    sys.exit(1)


def main():
    c = IAPLogin()
    print('=' * 70)
    print('步骤 1：建立会话，取验证码')
    print('=' * 70)

    sec = c.bootstrap()
    c._lt = sec['_lt']
    c._save_state()
    p = c.fetch_captcha(save_to='/tmp/cpd/captcha_login.png')
    print(f'  lt           = {c._lt}')
    print(f'  验证码图片    = {p}')

    # 顺手做一个放大版，便于看清
    try:
        from PIL import Image
        im = Image.open(p)
        big = im.resize((im.width * 4, im.height * 4), Image.LANCZOS)
        big.save('/tmp/cpd/captcha_login_big.png')
        print(f'  放大版        = /tmp/cpd/captcha_login_big.png')
    except Exception:
        pass

    print()
    print('步骤 2：看图，输入验证码')
    print('  - 本地机器执行: scp ubuntu@<服务器IP>:{p} .  然后打开看')
    print('  - 或在服务器上: 用 docker cp / base64 传出来')
    print()
    code = input('  请输入验证码（4 位）: ').strip()
    if not code:
        print('  未输入，退出')
        sys.exit(2)

    print()
    print('=' * 70)
    print('步骤 3：提交登录')
    print('=' * 70)
    resp = c.login_prepared(USER, PWD, code)
    try:
        j = resp.json()
    except Exception:
        print(f'  非 JSON 响应: {resp.text[:400]}')
        sys.exit(3)

    rc = j.get('resultCode')
    print(f'  resultCode = {rc}  ->  {IAPLogin.explain(rc)}')
    print(f'  完整响应   = {json.dumps(j, ensure_ascii=False)[:400]}')

    if rc not in ('REDIRECT', 'SUCCESS'):
        print()
        print('  登录未通过。若是 CAPTCHA_NOTMATCH，说明码输错了，重跑一次即可。')
        print('  注意：每次重跑都会换一张新图，必须用最新那张。')
        sys.exit(4)

    print()
    print('=' * 70)
    print('步骤 4：票据交换')
    print('=' * 70)
    CAMPUS = 'https://hezevc.campusphere.net'
    ENTRY = CAMPUS + '/wec-portal-mobile/client/'
    SIGN_ENTRY = CAMPUS + '/wec-counselor-sign-apps/stu/mobileStudent/index.html'
    H = {'User-Agent': 'Mozilla/5.0 (Linux; Android 15; wv) MicroMessenger/8.0.47'}

    if j.get('url'):
        r = c.session.get(j['url'], verify=False, timeout=20, allow_redirects=True, headers=H)
        print(f'  REDIRECT url -> HTTP {r.status_code}  {r.url[:100]}')
    for u in (SIGN_ENTRY, ENTRY, SIGN_ENTRY):
        r = c.session.get(u, verify=False, timeout=20, allow_redirects=True, headers=H)
        print(f'  {u.split("/")[-3] if "/" in u else u}: HTTP {r.status_code}  cookies={list(c.session.cookies.keys())}')

    ck = ', '.join(f'{x.name}(len={len(x.value)})' for x in c.session.cookies)
    print(f'  最终 cookies: {ck or "(空)"}')
    if not any(x.name == 'MOD_AUTH_CAS' for x in c.session.cookies):
        print('  [!] 没拿到 MOD_AUTH_CAS，后面大概率失败')

    # 把会话落盘，供 probe_business.py 复用
    import pickle
    with open('/tmp/cpd/session.pkl', 'wb') as f:
        pickle.dump({'cookies': c.session.cookies.get_dict(),
                     'headers': dict(c.session.headers)}, f)
    print('  会话已存 /tmp/cpd/session.pkl')

    print()
    print('=' * 70)
    print('步骤 5：打业务接口（Loon 已证实的纯 JSON 通道）')
    print('=' * 70)
    from probe_business import LIST_SIGN, H_H5, DETAIL_SIGN
    r = c.session.post(LIST_SIGN, headers=H_H5, data='{}', verify=False, timeout=20)
    print(f'  POST getStuSignInfosInOneDay -> HTTP {r.status_code}')
    print(f'  body: {r.text[:1500]}')
    try:
        d = r.json()
        print(f'  code={d.get("code")!r}  message={d.get("message")!r}')
        ds = d.get('datas') or {}
        print(f'  datas 键: {list(ds.keys())[:15]}')
        for k in ('unSignedTasks', 'signedTasks', 'leaveTasks'):
            v = ds.get(k)
            if isinstance(v, list):
                print(f'    {k}: {len(v)} 条')
                for t in v[:5]:
                    print(f'      - {t.get("taskName")!r}')
    except Exception as e:
        print(f'  解析: {e}')


if __name__ == '__main__':
    main()
