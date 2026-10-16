"""复现 JRXY 的登录第一步，抓真实 HTTP 响应。
不登录、不提交签到、不使用任何账号。
"""
import time, traceback
from core import CpdailyClient

c = CpdailyClient.from_config()
c.on_log = lambda m: print(f'[LOG] {m}')
c.init_school()

print()
print('=' * 70)
print('复现 get_qr_image()：JRXY 登录第一步')
print('=' * 70)

# 步骤 1：访问 cas_login_url（真实登录页）
print(f'\n[1] GET {c.cas_login_url}')
r = c.session.get(c.cas_login_url, verify=False, timeout=15)
print(f'    -> HTTP {r.status_code}  ({len(r.content)} bytes)')
print(f'    -> 最终 URL: {r.url}')

# 步骤 2：JRXY 拼出的二维码端点
url = c.login_host.rstrip('/') + '/authserver/qrCode/get?ts=' + str(int(time.time()*1000))
print(f'\n[2] GET {url}')
print('    （这是 JRXY 硬编码 /authserver 拼出来的地址）')
r2 = c.session.get(url, verify=False, timeout=15)
print(f'    -> HTTP {r2.status_code}  ({len(r2.content)} bytes)')
print(f'    -> Content-Type: {r2.headers.get("Content-Type")}')
body = r2.text.strip()
print(f'    -> body 前 200 字符: {body[:200]!r}')

# 步骤 3：走完完整函数，看最终抛什么
print('\n[3] 调用真正的 get_qr_image()')
try:
    uuid, img = c.get_qr_image()
    print(f'    -> 没抛异常！uuid={uuid!r} img={len(img)} bytes')
    print('    -> 注意：这意味着它把错误页当成了二维码图片')
except Exception as e:
    print(f'    -> 抛出: {type(e).__name__}: {e}')
