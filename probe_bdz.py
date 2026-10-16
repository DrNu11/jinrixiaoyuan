import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily, BASE
c=Cpdaily()
ok=c.login('20251260284','Bdz@11270615')
print('登录:', 'OK' if ok else '失败')
if not ok: sys.exit(1)
r=c.list_attendance(); d=r.get('datas') or {}
print('任务: 未签%d 已签%d 请假%d'%(len(d.get('unSignedTasks') or []),len(d.get('signedTasks') or []),len(d.get('leaveTasks') or [])))
for k in ('unSignedTasks','signedTasks'):
    for t in (d.get(k) or []):
        print('  [%s] %s inst=%s signWid=%s'%(k,t.get('taskName'),t.get('signInstanceWid'),t.get('signWid')))
