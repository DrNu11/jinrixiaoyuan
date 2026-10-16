import json,os,sys
sys.path.insert(0,'.')
from cpdaily import ATT, Cpdaily
UA=('Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 '
    '(KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24')
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
s=json.load(open('.sign_state.json'))
INST='153407'
dd=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':INST}).get('datas') or {}
pl=dd.get('signPlaceSelected') or []
print('可选围栏:')
for i,p in enumerate(pl): print('   [%d] %s  (%s,%s)'%(i,p.get('address'),p.get('longitude'),p.get('latitude')))
p=pl[0]
# 重新解一张票（旧票可能已失效/一次性）
import uuid
AK='62de2b14e26afe6487b2587e'; SC='62de32e3e26ac02f3d73f94b'; TID='1020481510696504'; UID='20251260291'
H={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest',
   'User-Agent':UA,'extension':'1','sign':'1'}
base={'signInstanceWid':INST,'longitude':p['longitude'],'latitude':p['latitude'],
      'position':p['address'],'isMalposition':0,'abnormalReason':'',
      'signPhotoUrl':s['photo'],'ticket':s.get('ticket',''),'uaIsCpadaily':False,
      'isNeedExtra':0,'extraFieldItems':[]}
def post(name,body):
    r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(body),verify=False,timeout=20)
    print('%-34s -> %s'%(name,r.text[:170]))
post('当前 body', base)
b=dict(base); b['deviceInfoExtVo']={}; post('+deviceInfoExtVo={}', b)
b=dict(base); b['isNeedExtra']=1; b['extraFieldItems']=[]; post('+isNeedExtra=1', b)
for i in range(min(len(pl),4)):
    b=dict(base); b['position']=pl[i]['address']; b['longitude']=pl[i]['longitude']; b['latitude']=pl[i]['latitude']
    post('围栏[%d] %s'%(i,pl[i]['address']), b)
