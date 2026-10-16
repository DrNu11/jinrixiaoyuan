"""窗口内实时：登录 → 查寝任务 → 详情 → checkValidation → policy（不提交）"""
import json, os, sys, time, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, SIGN, Cpdaily

T0=time.time()
def log(m):
    print('[%.1fs] %s'%(time.time()-T0,m)); sys.stdout.flush()

def retry(fn, n=4, delay=2):
    for i in range(n):
        try:
            return fn()
        except Exception as e:
            log('  重试 %d/%d: %s'%(i+1,n,str(e)[:80]))
            time.sleep(delay)
    raise RuntimeError('retry exhausted')

user, pwd = os.environ['CPD_USER'], os.environ['CPD_PASS']
c = Cpdaily()
log('need_captcha=%s'%retry(lambda: c.need_captcha(user)))
log('登录中...')
assert retry(lambda: c.login(user,pwd), 3), 'login failed'
log('登录 OK cookies=%s'%[x.name for x in c.s.cookies])

lst = retry(lambda: c.list_attendance())
datas = lst.get('datas') or {}
uns = datas.get('unSignedTasks') or []
sgn = datas.get('signedTasks') or []
log('未签 %d / 已签 %d'%(len(uns),len(sgn)))
out={'list':lst}
for t in uns:
    d = retry(lambda: c.api(ATT+'/detailSignInstance', {'signWid':t.get('signWid'),'signInstanceWid':t.get('signInstanceWid')}))
    dd=d.get('datas') or {}
    log('任务 %s | isPhoto=%s isFaceIdentify=%s isNeedExtra=%s qrUuid=%r'%(
        t.get('taskName'),dd.get('isPhoto'),dd.get('isFaceIdentify'),dd.get('isNeedExtra'),dd.get('qrUuid')))
    print('detail:', json.dumps(dd,ensure_ascii=False)[:2500])
    out['detail']=d; out['task']=t
    places=dd.get('signPlaceSelected') or []
    log('围栏 %d 个: %s'%(len(places), [p.get('address') for p in places]))

dev=str(uuid.uuid4())
cv = retry(lambda: c.api(ATT+'/checkValidation', {'deviceId':dev,'qrUuid':''}))
log('checkValidation -> %s'%json.dumps(cv,ensure_ascii=False)[:400])
out['cv']=cv; out['cv_device']=dev

pol = retry(lambda: c.api(ATT+'/getUploadPolicy', {'fileType':1}))
log('policy -> %s'%json.dumps(pol,ensure_ascii=False)[:250])
out['policy']=pol
json.dump(out, open('live.json','w'), ensure_ascii=False, indent=1)
log('已存 live.json')
