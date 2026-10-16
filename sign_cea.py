import json, os, sys, uuid, time, base64, hashlib
from urllib.parse import urlencode
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests
from pyDes import des, CBC, PAD_PKCS5
from cpdaily import ATT, Cpdaily
requests.packages.urllib3.disable_warnings()
def DES(s,key='XCE927=='):
    k=des(key,CBC,b'\x01\x02\x03\x04\x05\x06\x07\x08',pad=None,padmode=PAD_PKCS5)
    return base64.b64encode(k.encrypt(s)).decode()
APP='9.0.20'
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'login fail'
INST='153274'; WID='200514650'
dd=c.api(ATT+'/detailSignInstance',{'signWid':WID,'signInstanceWid':INST}).get('datas') or {}
places=dd.get('signPlaceSelected') or []
p=next((x for x in places if x.get('address')=='菏泽职业学院9号楼'), places[0])
lon,lat=float(p['longitude']),float(p['latitude'])
dev=str(uuid.uuid4())
form={'longitude':lon,'latitude':lat,'abnormalReason':'','uaIsCpadaily':True,
      'isMalposition':0,'signPhotoUrl':'','isNeedExtra':0,'position':p['address'],
      'signInstanceWid':INST,'extraFieldItems':None}
bodyString=base64.b64encode(json.dumps(form,separators=(',',':')).encode()).decode()
hashBody={'appVersion':APP,'bodyString':bodyString,'deviceId':dev,'lat':lat,'lon':lon,
          'model':'GM1910','systemName':'android','systemVersion':'11','userId':os.environ['CPD_USER']}
sign=hashlib.md5((urlencode(hashBody)+'&SASEoK4Pa5d4SssO').encode()).hexdigest()
extBody={k:v for k,v in hashBody.items() if k!='bodyString'}
post={'sign':sign,'version':'first_v3','calVersion':'firstv',**hashBody}
H={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest',
   'Cpdaily-Extension':DES(json.dumps(extBody)),
   'User-Agent':'Mozilla/5.0 (Linux; Android 11; GM1910) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/87.0.4280.101 Mobile Safari/537.36  cpdaily/%s wisedu/%s'%(APP,APP)}
print('--- ceajs 完整配方 (bodyString+sign md5+version+calVersion+Ext) ---')
r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(post),verify=False,timeout=20)
print(r.text[:300])
print()
print('--- 变体: 只加 body 的 sign/version/calVersion，头保持 extension/sign ---')
H2={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest','extension':'1','sign':'1'}
r2=c.s.post(ATT+'/submitSign',headers=H2,data=json.dumps(post),verify=False,timeout=20)
print(r2.text[:300])
