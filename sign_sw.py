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
# 自检 DES 往返
print('DES roundtrip:', des('XCE927==',CBC,b'\x01\x02\x03\x04\x05\x06\x07\x08',pad=None,padmode=PAD_PKCS5)
      .decrypt(base64.b64decode(DES('{"a":1}'))) )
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
ext=lambda v:{'lon':p.get('longitude'),'lat':p.get('latitude'),'model':'PCRT00','appVersion':v,
   'systemVersion':'4.4.4','systemName':'android','userId':os.environ['CPD_USER'],'deviceId':str(uuid.uuid4())}
combos=[
 ('q version',   '?version=2.1.2.319', {'extension':'1','sign':'1'}),
 ('q appVersion','?appVersion=2.1.2.319',{'extension':'1','sign':'1'}),
 ('h version',   '', {'extension':'1','sign':'1','version':'2.1.2.319'}),
 ('h appVersion','', {'extension':'1','sign':'1','appVersion':'2.1.2.319'}),
 ('ext 2.1.2.319','',{'extension':'1','sign':'1','Cpdaily-Extension':DES(json.dumps(ext('2.1.2.319')))}),
 ('ext+ver hdr','',{'extension':'1','sign':'1','version':'2.1.2.319','Cpdaily-Extension':DES(json.dumps(ext('2.1.2.319')))}),
 ('all',         '?version=2.1.2.319',{'extension':'1','sign':'1','appVersion':'2.1.2.319','version':'2.1.2.319','CpdailyStandAlone':'0','Cpdaily-Extension':DES(json.dumps(ext('2.1.2.319')))}),
]
for name,q,H in combos:
    hh={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest'}; hh.update(H)
    try:
        r=c.s.post(ATT+'/submitSign'+q,headers=hh,data=json.dumps(body),verify=False,timeout=20)
        print('%-14s -> %s'%(name,r.text[:190]))
        if '"code":"0"' in r.text or 'SUCCESS' in r.text:
            json.dump({'q':q,'h':{k:v for k,v in H.items() if k!='Cpdaily-Extension'},'body':body,'resp':r.text},
                      open('sign_result.json','w'),ensure_ascii=False,indent=1); print('>>> 成功'); break
    except Exception as e: print('%-14s EXC %s'%(name,str(e)[:70]))
    time.sleep(0.4)
