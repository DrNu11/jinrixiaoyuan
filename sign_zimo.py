import json, os, sys, time, uuid, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests
from pyDes import des, CBC, PAD_PKCS5
from cpdaily import ATT, Cpdaily
requests.packages.urllib3.disable_warnings()
TICKET=sys.argv[1]
def DES(s,key='XCE927=='):
    k=des(key,CBC,b'\x01\x02\x03\x04\x05\x06\x07\x08',pad=None,padmode=PAD_PKCS5)
    return base64.b64encode(k.encrypt(s)).decode()
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'login fail'
uns=((c.list_attendance().get('datas') or {}).get('unSignedTasks')) or []
t=uns[0]; INST=t['signInstanceWid']
dd=c.api(ATT+'/detailSignInstance',{'signWid':t.get('signWid'),'signInstanceWid':INST}).get('datas') or {}
places=dd.get('signPlaceSelected') or []
p=next((x for x in places if x.get('address')=='菏泽职业学院9号楼'), places[0])
pol=c.api(ATT+'/getUploadPolicy',{'fileType':1}); pd=pol.get('datas') or {}
photo=''
if pd.get('host') and pd.get('formData'):
    form=dict(pd['formData'])
    with open('myphoto.jpg','rb') as f:
        r=requests.post(pd['host'],data=form,files={'file':('myphoto.jpg',f,'image/jpeg')},verify=False,timeout=30)
    if r.status_code in (200,204): photo=pd['host'].rstrip('/')+'/'+form.get('key','')
body={'signInstanceWid':INST,'longitude':p.get('longitude'),'latitude':p.get('latitude'),
      'position':p.get('address'),'isMalposition':0,'abnormalReason':'',
      'signPhotoUrl':photo,'ticket':TICKET,'uaIsCpadaily':True,'isNeedExtra':0,'extraFieldItems':[]}

for ver in ['9.0.20','8.0.8','8.1.10']:
  for ua in ['Mozilla/5.0 (Linux; Android 4.4.4; PCRT00 Build/KTU84P) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/33.0.0.0 Mobile Safari/537.36 okhttp/3.8.1',
             'Mozilla/5.0 (Linux; Android 11; GM1910) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/87.0.4280.101 Mobile Safari/537.36 cpdaily/%s'%ver]:
    ext={'lon':p.get('longitude'),'lat':p.get('latitude'),'model':'PCRT00','appVersion':ver,
         'systemVersion':'4.4.4','systemName':'android','userId':os.environ['CPD_USER'],
         'deviceId':str(uuid.uuid4())}
    H={'User-Agent':ua,'CpdailyStandAlone':'0','extension':'1',
       'Cpdaily-Extension':DES(json.dumps(ext)),
       'Content-Type':'application/json; charset=utf-8','Accept-Encoding':'gzip'}
    try:
        r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(body),verify=False,timeout=25)
        print('ver=%-7s ua=%-6s -> %s'%(ver,'okhttp' if 'okhttp' in ua else 'cpdaily', r.text[:200]))
        if '"code":"0"' in r.text or '"code":0' in r.text or 'SUCCESS' in r.text:
            json.dump({'headers':H,'body':body,'resp':r.text},open('sign_result.json','w'),ensure_ascii=False,indent=1)
            print('>>> 成功'); sys.exit(0)
    except Exception as e:
        print('ver=%s EXC %s'%(ver,str(e)[:80]))
    time.sleep(0.5)
