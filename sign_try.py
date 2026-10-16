import json, os, sys, time, uuid, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests
from pyDes import des, CBC, PAD_PKCS5
from cpdaily import ATT, Cpdaily
requests.packages.urllib3.disable_warnings()
TICKET=sys.argv[1]; APP='9.0.20'
def DES(s,key='XCE927=='):
    k=des(key,CBC,b'\x01\x02\x03\x04\x05\x06\x07\x08',pad=None,padmode=PAD_PKCS5)
    return base64.b64encode(k.encrypt(s)).decode()
UA=('Mozilla/5.0 (Linux; Android 11; GM1910 Build/QKQ1.190716.003; wv) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Version/4.0 Chrome/87.0.4280.101 Mobile Safari/537.36 cpdaily/%s wisedu/%s'%(APP,APP))
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'login fail'
lst=c.list_attendance(); uns=(lst.get('datas') or {}).get('unSignedTasks') or []
t=uns[0]; INST=t['signInstanceWid']; WID=t.get('signWid')
dd=c.api(ATT+'/detailSignInstance',{'signWid':WID,'signInstanceWid':INST}).get('datas') or {}
places=dd.get('signPlaceSelected') or []
p=next((x for x in places if x.get('address')=='菏泽职业学院9号楼'), places[0])
pol=c.api(ATT+'/getUploadPolicy',{'fileType':1}); pd=pol.get('datas') or {}
photo=''
if pd.get('host') and pd.get('formData'):
    form=dict(pd['formData'])
    with open('myphoto.jpg','rb') as f:
        r=requests.post(pd['host'],data=form,files={'file':('myphoto.jpg',f,'image/jpeg')},verify=False,timeout=30)
    if r.status_code in (200,204): photo=pd['host'].rstrip('/')+'/'+form.get('key','')
print('inst=%s 围栏=%s photo=%s'%(INST,p.get('address'),bool(photo)))
body={'signInstanceWid':INST,'longitude':p.get('longitude'),'latitude':p.get('latitude'),
      'position':p.get('address'),'isMalposition':0,'abnormalReason':'',
      'signPhotoUrl':photo,'ticket':TICKET,'uaIsCpadaily':True,'isNeedExtra':0,'extraFieldItems':[]}
ext={'lon':p.get('longitude'),'lat':p.get('latitude'),'model':'GM1910','appVersion':APP,
     'systemVersion':'11','systemName':'android','userId':os.environ['CPD_USER'],
     'deviceId':str(uuid.uuid4())}
tries=[
 ('A 版本头', {'extension':'1','sign':'1','appVersion':APP,'calVersion':'firstv','version':'first_v3','CpdailyStandAlone':'0'}),
 ('B Ext',   {'extension':'1','sign':'1','Cpdaily-Extension':DES(json.dumps(ext))}),
 ('C A+B',   {'extension':'1','sign':'1','appVersion':APP,'calVersion':'firstv','version':'first_v3','CpdailyStandAlone':'0','Cpdaily-Extension':DES(json.dumps(ext))}),
 ('D 仅Ext+UA',{'extension':'1','sign':'1','Cpdaily-Extension':DES(json.dumps(ext)),'User-Agent':UA}),
]
for name,H in tries:
    hh={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest'}
    hh.update(H)
    try:
        r=c.s.post(ATT+'/submitSign',headers=hh,data=json.dumps(body),verify=False,timeout=25)
        print('%-12s -> %s'%(name, r.text[:220]))
        if '"code":"0"' in r.text or '"code":0' in r.text or 'SUCCESS' in r.text:
            print('>>> 命中:', name); json.dump({'h':{k:v for k,v in H.items() if k!='Cpdaily-Extension'},'body':body,'resp':r.text},
                  open('sign_result.json','w'),ensure_ascii=False,indent=1); break
    except Exception as e:
        print('%-12s EXC %s'%(name,str(e)[:90]))
    time.sleep(1)
