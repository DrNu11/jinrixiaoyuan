"""只跑 init_school()，把学校发现链路的全部字段打出来。
不登录、不提交任何签到、不触碰账号数据。
"""
import sys
from core import CpdailyClient

c = CpdailyClient.from_config()
c.on_log = lambda m: print(f'[LOG] {m}')

try:
    info = c.init_school()
except Exception as e:
    print(f'[FATAL] init_school 失败: {type(e).__name__}: {e}')
    sys.exit(1)

print()
print('=' * 70)
print('学校发现链路结果')
print('=' * 70)
print(f'  schoolName     = {c.school_name}')
print(f'  school_id      = {c.school_id}')
print(f'  campus_host    = {c.campus_host}')
print(f'  cas_login_url  = {c.cas_login_url}')
print(f'  login_host     = {c.login_host}')
print(f'  logged_in      = {c.logged_in}')
print()

# 关键验证：JRXY 会把 login_host + '/authserver/...' 拼起来用
print('JRXY 实际会请求的登录端点（拼接 login_host + 硬编码 /authserver 路径）：')
for p in ('/authserver/qrCode/get', '/authserver/qrCode/status',
          '/authserver/login?display=qrLogin'):
    print(f'  {c.login_host.rstrip("/")}{p}')
