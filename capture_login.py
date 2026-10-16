"""用真实浏览器走一遍登录，拦截 /iap/doLogin 请求，拿到逐字段真值。

目的：区分「我的加密实现错了」还是「密码错了」——
      两者在服务端都返回 FAIL_UPNOTMATCH，无法从响应区分，必须拿真值对照。

不打印密码明文。
"""
import json
import os
import sys
from urllib.parse import parse_qs

from playwright.sync_api import sync_playwright

USER = os.environ.get('CPD_USER')
PWD = os.environ.get('CPD_PASS')
if not (USER and PWD):
    print('用法: CPD_USER=学号 CPD_PASS=密码 python capture_login.py')
    sys.exit(1)

LOGIN_URL = 'https://hezevc.campusphere.net/wec-portal-mobile/client/'
captured = {}


def on_request(req):
    if '/iap/doLogin' in req.url or '/iap/security/lt' in req.url:
        entry = {'url': req.url, 'method': req.method,
                 'headers': dict(req.headers), 'post_data': req.post_data}
        captured[req.url.split('/')[-1].split('?')[0]] = entry


with sync_playwright() as p:
    try:
        browser = p.chromium.launch(channel='chrome', headless=True)
    except Exception:
        browser = p.chromium.launch(headless=True)
    ctx = browser.new_context(
        user_agent=('Mozilla/5.0 (Linux; Android 13; wv) AppleWebKit/537.36 '
                    '(KHTML, like Gecko) Version/4.0 Chrome/120.0 Mobile Safari/537.36'),
        viewport={'width': 412, 'height': 915}, ignore_https_errors=True)
    page = ctx.new_page()
    page.on('request', on_request)

    print('打开登录页...')
    page.goto(LOGIN_URL, wait_until='networkidle', timeout=60000)
    print('最终 URL:', page.url)
    try:
        page.wait_for_selector('input', timeout=20000)
    except Exception as e:
        print('[!] 没等到输入框:', e)
        print(page.content()[:1500])
        browser.close()
        sys.exit(1)

    inputs = page.query_selector_all('input')
    print(f'找到 {len(inputs)} 个输入框')
    if len(inputs) >= 2:
        inputs[0].fill(USER)
        inputs[1].fill(PWD)
    else:
        print('[!] 输入框数量不足')
        browser.close()
        sys.exit(1)

    btn = (page.query_selector('button') or page.query_selector('.btn')
           or page.query_selector('[class*=btn]'))
    print('点击登录...')
    if btn:
        btn.click()
    else:
        page.keyboard.press('Enter')
    page.wait_for_timeout(6000)

    body_text = page.inner_text('body')[:500]
    print('页面反馈:', body_text.replace('\n', ' | ')[:300])
    browser.close()

# ---- 输出捕获到的请求 ----
print('\n' + '=' * 78)
print('捕获到的请求')
print('=' * 78)
for name, e in captured.items():
    print(f'\n### {e["method"]} {e["url"]}')
    print('  --- 关键 headers ---')
    for k in ('deviceid', 'fingerprintid', 'content-type', 'origin', 'referer',
              'x-requested-with', 'cookie'):
        for hk, hv in e['headers'].items():
            if hk.lower() == k:
                v = hv if k != 'cookie' else '<len %d>' % len(hv)
                print(f'    {hk}: {v}')
    print('  --- body ---')
    pd = e['post_data']
    if pd and 'doLogin' in e['url']:
        try:
            q = parse_qs(pd)
            for k, v in q.items():
                val = v[0]
                if k == 'password':
                    print(f'    password = {val[:5]!r} + <{len(val)-5} chars>')
                else:
                    print(f'    {k} = {val!r}')
        except Exception:
            print('   ', pd[:400])
    else:
        print('   ', (pd or '')[:300])
