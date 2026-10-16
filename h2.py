import json,os,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
dd=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':'153274'}).get('datas') or {}
pl=dd.get('signPlaceSelected') or [{}]
p=next((x for x in pl if x.get('address')=='菏泽职业学院9号楼'), pl[0])
body={'signInstanceWid':'153274','longitude':p.get('longitude'),'latitude':p.get('latitude'),
 'position':p.get('address'),'isMalposition':0,'abnormalReason':'','signPhotoUrl':'','ticket':'x',
 'uaIsCpadaily':True,'isNeedExtra':0,'extraFieldItems':[]}
tests=[('h version=ts','',{'version':'1791900794405'}),
       ('q version=ts','?version=1791900794405',{}),
       ('h appVer+tenant','',{'appVersion':'9.0.20','tenantId':'1020481510696504'}),
       ('h X-App-Version','',{'X-App-Version':'9.0.20'}),
       ('h cpdailyVersion','',{'cpdailyVersion':'9.0.20'}),
       ('h version 9.9.9','',{'version':'9.9.9'}),
       ('h all-ish','',{'version':'9.0.20','appVersion':'9.0.20','CpdailyStandAlone':'0','tenantId':'1020481510696504'}),
      ]
for name,q,extra in tests:
    H={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest','extension':'1','sign':'1'}
    H.update(extra)
    try:
        r=c.s.post(ATT+'/submitSign'+q,headers=H,data=json.dumps(body),verify=False,timeout=15)
        print('%-18s -> %s'%(name,r.text[:130]))
    except Exception as e: print('%-18s EXC %s'%(name,str(e)[:60]))
