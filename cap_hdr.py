"""Python 登录 → cookie 注入真浏览器 → 打开查寝 H5 → 抓全部请求头"""
import json, os, sys, time
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import Cpdaily
from playwright.sync_api import sync_playwright

c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'login fail'
ck=[{'name':x.name,'value':x.value,'domain':'hezevc.campusphere.net','path':'/'} for x in c.s.cookies]
print('注入 cookie:', [x['name'] for x in ck])

PAGE='https://hezevc.campusphere.net/wec-counselor-attendance-apps/student/mobileStudent/index.html'
seen=[]
def on_req(r):
    if '/student/attendance/' in r.url or 'captcha-open-api' in r.url or '/stu/' in r.url:
        seen.append({'m':r.method,'u':r.url.split('campusphere.net')[-1][:80],
                     'h':dict(r.headers),'d':(r.post_data or '')[:400]})
NOISE={'accept-encoding','accept-language','accept','referer','sec-fetch-mode','sec-fetch-site',
 'sec-fetch-dest','sec-ch-ua','sec-ch-ua-mobile','sec-ch-ua-platform','connection','content-length',
 'host','origin','pragma','cache-control','upgrade-insecure-requests','if-none-match','if-modified-since'}
with sync_playwright() as p:
    try: b=p.chromium.launch(channel='chrome', headless=True)
    except Exception: b=p.chromium.launch(headless=True)
    ctx=b.new_context(user_agent=('Mozilla/5.0 (Linux; Android 13; wv) AppleWebKit/537.36 '
        '(KHTML, like Gecko) Version/4.0 Chrome/120.0 Mobile Safari/537.36'),
        viewport={'width':412,'height':915}, ignore_https_errors=True)
    ctx.add_cookies(ck)
    pg=ctx.new_page(); pg.on('request', on_req)
    try: pg.goto(PAGE, wait_until='networkidle', timeout=45000)
    except Exception as e: print('nav:',str(e)[:90])
    time.sleep(6)
    print('page url:', pg.url[:110])
    print('cookies now:', [x['name'] for x in ctx.cookies()])
    print('=== 抓到 %d 条 ==='%len(seen))
    for s in seen:
        print('%s %s'%(s['m'],s['u']))
        print('   H:', json.dumps({k:v for k,v in s['h'].items() if k.lower() not in NOISE},ensure_ascii=False)[:420])
        if s['d']: print('   D:', s['d'][:200])
    json.dump(seen,open('captured_headers.json','w'),ensure_ascii=False,indent=1)
    b.close()
