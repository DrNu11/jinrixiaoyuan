import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
UA=('Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 '
    '(KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24')
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
dd=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':'153274'}).get('datas') or {}
pl=dd.get('signPlaceSelected') or [{}]
p=next((x for x in pl if x.get('address')=='菏泽职业学院9号楼'), pl[0])
body={'signInstanceWid':'153274','longitude':p.get('longitude'),'latitude':p.get('latitude'),
 'position':p.get('address'),'isMalposition':0,'abnormalReason':'','signPhotoUrl':'','ticket':'x',
 'uaIsCpadaily':True,'isNeedExtra':0,'extraFieldItems':[]}
print('=== 只用真机 UA，不加 extension/sign ===')
H={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest','User-Agent':UA}
r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(body),verify=False,timeout=20)
print(r.text[:300])
print()
print('=== 真机 UA + extension/sign ===')
H2=dict(H); H2.update({'extension':'1','sign':'1'})
r2=c.s.post(ATT+'/submitSign',headers=H2,data=json.dumps(body),verify=False,timeout=20)
print(r2.text[:300])
