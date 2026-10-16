import json,os,sys
sys.path.insert(0,'.')
from cpdaily import ATT, Cpdaily
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
INST='153407'
dd=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':INST}).get('datas') or {}
print('=== detail 关键字段 ===')
for k in ('taskName','isPhoto','isFaceIdentify','isNeedExtra','isMalposition','signStatus',
          'signMode','isLate','qrCodeRcvdUsers','isNeedExtraInfo','extraFieldItems',
          'signPlaceSelected','attendanceType','isUnusual','hasFace'):
    if k in dd:
        v=dd[k]
        if k=='signPlaceSelected': v=[{kk:x.get(kk) for kk in ('address','longitude','latitude')} for x in (v or [])]
        print('  %-20s %s'%(k, json.dumps(v,ensure_ascii=False)[:260]))
print('=== detail 全部 key ===')
print(' ', ', '.join(dd.keys()))
