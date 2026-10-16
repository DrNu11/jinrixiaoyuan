"""窗口内快速探测 —— 登录 + 读查寝任务 + 读详情，不提交"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, SIGN, Cpdaily

user, pwd = os.environ['CPD_USER'], os.environ['CPD_PASS']
c = Cpdaily()

t0 = time.time()
print('[%.1fs] 需要验证码: %s' % (time.time()-t0, c.need_captcha(user)))
print('[%.1fs] 登录中...' % (time.time()-t0))
ok = c.login(user, pwd)
print('[%.1fs] 登录: %s  cookies=%s' % (time.time()-t0, ok, [x.name for x in c.s.cookies]))
if not ok:
    sys.exit(2)

lst = c.list_attendance()
print('\n=== 查寝任务列表 ===')
print(json.dumps(lst, ensure_ascii=False, indent=1)[:2000])

datas = lst.get('datas') or {}
uns = datas.get('unSignedTasks') or []
sgn = datas.get('signedTasks') or []
print('\n未签 %d / 已签 %d' % (len(uns), len(sgn)))

out = {'list': lst, 'details': []}
for t in uns:
    d = c.api(ATT + '/detailSignInstance',
              {'signWid': t.get('signWid'), 'signInstanceWid': t.get('signInstanceWid')})
    print('\n=== 详情: %s ===' % t.get('taskName'))
    print(json.dumps(d, ensure_ascii=False, indent=1)[:3000])
    out['details'].append({'task': t, 'detail': d})

json.dump(out, open('window_probe.json', 'w'), ensure_ascii=False, indent=1)
print('\n已存 window_probe.json')
