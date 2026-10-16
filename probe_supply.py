import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
d=(c.list_attendance().get('datas') or {})
print('今日任务: 未签%d 已签%d 请假%d 登记%d'%(len(d.get('unSignedTasks') or []),
      len(d.get('signedTasks') or []),len(d.get('leaveTasks') or []),len(d.get('registerLeaveTasks') or [])))
print('--- 补签时间窗 ---')
r=c.api(ATT+'/getSupplyTimeSlot',{})
print(json.dumps(r,ensure_ascii=False)[:500])
print('--- 本月记录(看有无可补签) ---')
import datetime
ym=datetime.date.today().strftime('%Y-%m')
r2=c.api(ATT+'/getStuSignInfosByWeekMonth',{'statisticYearMonth':ym})
dd=r2.get('datas') or {}
rows=dd.get('rows') or []
print('code=%s rows=%d'%(r2.get('code'),len(rows)))
for row in rows[-5:]:
    for t in (row.get('signedTasks') or [])+(row.get('unSignedTasks') or []):
        print('  %s %s status=%s'%(row.get('dayInMonth'),t.get('taskName'),t.get('signStatus')))
