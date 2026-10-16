import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'login fail'
r=c.list_attendance()
d=r.get('datas') or {}
print('code=%s message=%s'%(r.get('code'),r.get('message')))
print('unSignedTasks=%d  signedTasks=%d'%(len(d.get('unSignedTasks') or []),len(d.get('signedTasks') or [])))
for k in ('unSignedTasks','signedTasks','leaveTasks'):
    for t in (d.get(k) or []):
        print(' [%s] %s | inst=%s wid=%s stu=%s status=%s time=%s'%(
            k,t.get('taskName'),t.get('signInstanceWid'),t.get('signWid'),
            t.get('stuSignWid'),t.get('signStatus'),t.get('signTime')))
if not (d.get('unSignedTasks') or d.get('signedTasks')):
    print('--- 原始 ---'); print(json.dumps(r,ensure_ascii=False)[:900])
