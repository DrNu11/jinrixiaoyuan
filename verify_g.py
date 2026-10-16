import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
dd=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':'153274'}).get('datas') or {}
pl=dd.get('signPlaceSelected') or [{}]
p=next((x for x in pl if x.get('address')=='菏泽职业学院9号楼'), pl[0])
base={'signInstanceWid':'153274','longitude':p.get('longitude'),'latitude':p.get('latitude'),
      'position':p.get('address'),'isMalposition':0,'abnormalReason':'','signPhotoUrl':'',
      'ticket':'','isNeedExtra':0,'extraFieldItems':[]}
print('%-28s %s'%('body 变体','响应'))
print('-'*88)
for name,mut in [('uaIsCpadaily: true', {'uaIsCpadaily':True}),
                 ('uaIsCpadaily: false',{'uaIsCpadaily':False}),
                 ('uaIsCpadaily: 0',    {'uaIsCpadaily':0}),
                 ('不带该字段',          {})]:
    b=dict(base); b.update(mut)
    H={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest','extension':'1','sign':'1'}
    r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(b),verify=False,timeout=20)
    print('%-28s %s'%(name, r.text[:150]))
