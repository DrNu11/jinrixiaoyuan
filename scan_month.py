import json,os,sys,datetime
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
for delta in (0,1):
    d=datetime.date.today()-datetime.timedelta(days=30*delta)
    ym=d.strftime('%Y-%m')
    r=c.api(ATT+'/getStuSignInfosByWeekMonth',{'statisticYearMonth':ym})
    dd=r.get('datas') or {}
    rows=dd.get('rows') or []
    print('=== %s  code=%s rows=%d ==='%(ym,r.get('code'),len(rows)))
    for row in rows:
        for k in ('signedTasks','unSignedTasks','leaveTasks'):
            for t in (row.get(k) or []):
                print('  %s [%s] %s inst=%s status=%s'%(row.get('dayInMonth'),k,
                      t.get('taskName'),t.get('signInstanceWid'),t.get('signStatus')))
