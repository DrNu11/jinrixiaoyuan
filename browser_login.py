"""用真实 Chrome 走登录，拦截 /iap/* 请求与响应 —— 用于拿到服务端对本次账号的原话。

与 capture_login.py 的差别：
  1. 它会**自动识别并填写图形验证码**（ddddocr），所以能真正走完一次登录；
  2. 同时抓**响应体**（resultCode / needCaptcha），而不仅是请求体；
  3. 打印页面 toast 文案（"用户名密码错误" 之类）。

用途：判定当前阻塞到底是
  (a) 密码/账号不对（服务端返回 FAIL_UPNOTMATCH）
  (b) 我们的加密实现不对（浏览器能过、Python 不能）
  (c) 验证码识别不对（CAPTCHA_NOTMATCH）

用法: CPD_USER=学号 CPD_PASS=密码 .venv/bin/python browser_login.py
"""
import base64
import os
import sys

from playwright.sync_api import sync_playwright

USER = os.environ.get('CPD_USER')
PWD = os.environ.get('CPD_PASS')
if not (USER and PWD):
    print(__doc__)
    sys.exit(1)

LOGIN_URL = 'https://hezevc.campusphere.net/wec-portal-mobile/client/'
CAMPUS = 'https://hezevc.campusphere.net'

reqs = []
resps = []


def on_request(req):
    if '/iap/doLogin' in req.url or '/iap/security/lt' in req.url:
        from urllib.parse import parse_qs
        pd = req.post_data or ''
        try:
            q = {k: v[0] for k, v in parse_qs(pd).items()}
        except Exception:
            q = {}
        if 'password' in q:
            q['password'] = q['password'][:5] + f'…<{len(q["password"])} chars>'
        reqs.append((req.method, req.url.split('campusphere.net')[-1][:60], q,
                     {k: v for k, v in req.headers.items()
                      if k.lower() in ('content-type', 'deviceid', 'fingerprintid',
                                       'x-requested-with')}))


def on_response(resp):
    if '/iap/' in resp.url:
        try:
            body = resp.text()[:300]
        except Exception:
            body = '<binary>'
        resps.append((resp.status, resp.url.split('campusphere.net')[-1][:60], body))


def run():
    import ddddocr
    ocr = ddddocr.DdddOcr(show_ad=False)

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel='chrome', headless=True)
        except Exception as e:
            print(f'[!] channel=chrome 启动失败({e})，改用内置 chromium')
            browser = p.chromium.launch(headless=True)

        ctx = browser.new_context(
            user_agent=('Mozilla/5.0 (Linux; Android 13; wv) AppleWebKit/537.36 '
                        '(KHTML, like Gecko) Version/4.0 Chrome/120.0.0.0 Mobile Safari/537.36'),
            viewport={'width': 412, 'height': 915}, ignore_https_errors=True)
        page = ctx.new_page()
        page.on('request', on_request)
        page.on('response', on_response)

        print('打开登录页 …')
        page.goto(LOGIN_URL, wait_until='networkidle', timeout=60000)
        print('最终 URL:', page.url)
        page.wait_for_selector('input', timeout=20000)

        # 枚举输入框，便于定位
        info = page.evaluate("""() => [...document.querySelectorAll('input')].map(
            (i, k) => ({k, type: i.type, ph: i.placeholder, cls: i.className.slice(0,40)}))""")
        for i in info:
            print(f'  input[{i["k"]}] type={i["type"]} placeholder={i["ph"]!r}')

        boxes = page.query_selector_all('input')
        for b in boxes:
            t = (b.get_attribute('placeholder') or '') + (b.get_attribute('type') or '')
            if '密码' in (b.get_attribute('placeholder') or '') or b.get_attribute('type') == 'password':
                b.fill(PWD)
            elif '验证码' in t:
                pass
            else:
                b.fill(USER)

        # ---- 提交（第一枪：服务端首次往往直接要求验证码）----
        def submit():
            btn = (page.query_selector('button')
                   or page.query_selector('[class*=btn]'))
            if btn:
                btn.click()
            else:
                page.keyboard.press('Enter')

        print('点击登录 …')
        submit()
        page.wait_for_timeout(6000)
        print('页面文案:', page.inner_text('body')[:300].replace('\n', ' | '))

        def grab_captcha():
            return page.evaluate("""async () => {
                const img = [...document.querySelectorAll('img')].find(
                    i => (i.src||'').includes('generateCaptcha'));
                if (!img) return null;
                const r = await fetch(img.src, {credentials: 'include'});
                const blob = await r.blob();
                return await new Promise(res => {const fr = new FileReader();
                    fr.onload = () => res(fr.result.split(',')[1]); fr.readAsDataURL(blob);});
            }""")

        b64 = grab_captcha()
        if not b64:
            print('  服务端未要求验证码，登录流程结束')
            print('登录后 URL:', page.url)
            ctx.storage_state(path='.browser_state.json')
            browser.close()
            return

        # 验证码输入框此刻才出现，重新枚举
        print('  出现验证码，枚举输入框…')
        for i in page.evaluate("""() => [...document.querySelectorAll('input')].map(
                (x, k) => ({k, type: x.type, ph: x.placeholder}))"""):
            print(f'    input[{i["k"]}] type={i["type"]} ph={i["ph"]!r}')

        for attempt in range(1, 5):
            b64 = grab_captcha()
            if not b64:
                break
            code = ocr.classification(base64.b64decode(b64))
            with open('captcha_browser.png', 'wb') as f:
                f.write(base64.b64decode(b64))
            cir = page.query_selector('input[placeholder*="验证码"]')
            if not cir:
                print('  [!] 没有验证码输入框，停止'); break
            cir.fill(code)
            print(f'  [第{attempt}次] OCR={code!r} 提交…')
            submit()
            page.wait_for_timeout(6000)
            txt = page.inner_text('body')[:200].replace('\n', ' | ')
            print(f'    页面文案: {txt}')
            print(f'    当前 URL: {page.url}')
            if '/iap/login/' not in page.url:
                print('    >>> 已离开登录页，登录成功')
                break
            if '验证码' not in txt and '密码' not in txt:
                break

        ctx.storage_state(path='.browser_state.json')
        browser.close()


run()

print('\n' + '=' * 78)
print('浏览器发出的 /iap/doLogin 请求（password 已截断）')
print('=' * 78)
for meth, u, q, h in reqs:
    print(f'  {meth} {u}')
    print(f'    body: {q}')
    print(f'    hdrs: {h}')

print('\n' + '=' * 78)
print('拦截到的 /iap/* 响应（仅 doLogin / security/lt）')
print('=' * 78)
for st, u, b in resps:
    if 'doLogin' not in u and 'security/lt' not in u:
        continue
    print(f'  HTTP {st}  {u}')
    print(f'      {b}')
