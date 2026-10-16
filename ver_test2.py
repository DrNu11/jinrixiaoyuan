import json,os,sys,uuid,base64
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from pyDes import des, CBC, PAD_PKCS5
from cpdaily import ATT, Cpdaily
def DES(s,key='XCE927=='):
    k=des(key,CBC,b'\x01\x02\x03\x04\x05\x06\x07\x08',pad=None,padmode=PAD_PKCS5)
    return base64.b64encode(k.encrypt(s)).decode()
UA=('Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 '
    '(KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24')
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
dd=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':'153274'}).get('datas') or {}
pl=dd.get('signPlaceSelected') or [{}]
p=next((x for x in pl if x.get('address')=='菏泽职业学院9号楼'), pl[0])
dev=str(uuid.uuid4())
body={'signInstanceWid':'153274','longitude':p.get('longitude'),'latitude':p.get('latitude'),
 'position':p.get('address'),'isMalposition':0,'abnormalReason':'','signPhotoUrl':'','ticket':'x',
 'uaIsCpadaily':True,'isNeedExtra':0,'extraFieldItems':[]}
ext={'lon':p.get('longitude'),'lat':p.get('latitude'),'model':'iPhone','appVersion':'9.9.24',
     'systemVersion':'18.7','systemName':'ios','userId':os.environ['CPD_USER'],'deviceId':dev}
E=DES(json.dumps(ext))
base={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest','User-Agent':UA}
import hashlib
from urllib.parse import urlencode
bs=base64.b64encode(json.dumps({**body,'bodyString':None},separators=(',',':')).encode()).decode()
hb={'appVersion':'9.9.24','bodyString':bs,'deviceId':dev,'lat':body['latitude'],'lon':body['longitude'],
    'model':'iPhone','systemName':'ios','systemVersion':'18.7','userId':os.environ['CPD_USER']}
sg=hashlib.md5((urlencode(hb)+'&SASEoK4Pa5d4SssO').encode()).hexdigest()
post={'sign':sg,'version':'first_v3','calVersion':'firstv',**hb}
tests=[
 ('ceajs+UA',          {'sign':sg,'version':'first_v3','calVersion':'firstv','Cpdaily-Extension':E}),
 ('UA+Ext',            {'extension':'1','sign':'1','Cpdaily-Extension':E}),
 ('UA+CpdailyInfo',    {'extension':'1','sign':'1','CpdailyInfo':E}),
 ('UA+两端',           {'extension':'1','sign':'1','Cpdaily-Extension':E,'CpdailyInfo':E}),
 ('UA+全套(mobile风格)',{'extension':'1','sign':'1','CpdailyInfo':E,'deviceType':'2',
                        'CpdailyClientType':'CPDAILY','CpdailyStandAlone':'0',
                        'tenantId':'1020481510696504','CacheTimeValue':'0'}),
 ('UA+全套+wisDev',    {'extension':'1','sign':'1','CpdailyInfo':E,'deviceType':'2',
                        'CpdailyClientType':'CPDAILY','CpdailyStandAlone':'0',
                        'tenantId':'1020481510696504','CacheTimeValue':'0','wisDeviceId':'enc.app.aeb.v1.'+dev}),
 ('UA+ext:real',       {'extension':E,'sign':'1'}),
]
for name,extra in tests:
    H=dict(base); H.update(extra)
    try:
        payload = post if name.startswith('ceajs') else body
        r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(payload),verify=False,timeout=20)
        t=r.text[:200]
        print('%-22s -> %s'%(name,t))
        if '"code":"0"' in t or 'SUCCESS' in t: print('   >>> 成功!'); break
    except Exception as e: print('%-22s EXC %s'%(name,str(e)[:60]))
