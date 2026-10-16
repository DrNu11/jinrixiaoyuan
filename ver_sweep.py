import json, os, sys, uuid, time, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests
from pyDes import des, CBC, PAD_PKCS5
from cpdaily import ATT, Cpdaily
requests.packages.urllib3.disable_warnings()
def DES(s,key='XCE927=='):
    k=des(key,CBC,b'\x01\x02\x03\x04\x05\x06\x07\x08',pad=None,padmode=PAD_PKCS5)
    return base64.b64encode(k.encrypt(s)).decode()
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'login fail'
uns=((c.list_attendance().get('datas') or {}).get('unSignedTasks')) or []
if not uns: print('!! 当前无未签任务，版本探测只能看错误码'); 
INST=uns[0]['signInstanceWid'] if uns else None
dd=c.api(ATT+'/detailSignInstance',{'signWid':uns[0].get('signWid'),'signInstanceWid':INST}).get('datas') or {}
places=dd.get('signPlaceSelected') or []
p=next((x for x in places if x.get('address')=='菏泽职业学院9号楼'), places[0] if places else {})
body={'signInstanceWid':INST,'longitude':p.get('longitude'),'latitude':p.get('latitude'),
      'position':p.get('address'),'isMalposition':0,'abnormalReason':'','signPhotoUrl':'',
      'ticket':'x','uaIsCpadaily':True,'isNeedExtra':0,'extraFieldItems':[]}
vers=['9.0.20','9.5.0','9.9.9','10.0.0','10.5.0','11.0.0','99.0.0','2024.1.1','9.0.20.1','v9.0.20']
for v in vers:
    ext={'lon':p.get('longitude'),'lat':p.get('latitude'),'model':'PCRT00','appVersion':v,
         'systemVersion':'11','systemName':'android','userId':os.environ['CPD_USER'],'deviceId':str(uuid.uuid4())}
    H={'extension':'1','sign':'1','CpdailyStandAlone':'0','Cpdaily-Extension':DES(json.dumps(ext)),
       'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest'}
    try:
        r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(body),verify=False,timeout=20)
        j=r.json(); print('%-10s -> code=%s msg=%s'%(v, j.get('code'), j.get('message')))
        if j.get('code') not in ('4',4): print('   >>> 版本关已过！'); break
    except Exception as e: print('%-10s EXC %s'%(v,str(e)[:60]))
    time.sleep(0.4)
