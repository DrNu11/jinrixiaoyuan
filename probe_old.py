import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
for inst in ('152635','149352','150530'):
    d=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':inst})
    dd=d.get('datas') or {}
    if not dd: print('inst=%s -> %s'%(inst,json.dumps(d,ensure_ascii=False)[:150])); continue
    print('inst=%s  %s  status=%s  begin=%s end=%s  current=%s'%(
        inst, dd.get('taskName'), dd.get('signStatus'),
        dd.get('singleTaskBeginTime'), dd.get('singleTaskEndTime'), dd.get('currentTime')))
    for k in ('supplyBeginTime','supplyEndTime','isSupply','supplementBeginTime','canSupply'):
        if k in dd: print('    %s = %s'%(k,dd[k]))
