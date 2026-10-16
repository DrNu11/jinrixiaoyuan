"""拿到 ticket 后立刻签到（带版本号）"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests
from cpdaily import ATT, Cpdaily
requests.packages.urllib3.disable_warnings()

TICKET=sys.argv[1]
APP='9.0.20'
UA=('Mozilla/5.0 (Linux; Android 11; GM1910 Build/QKQ1.190716.003; wv) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Version/4.0 Chrome/87.0.4280.101 Mobile Safari/537.36  '
    'cpdaily/%s wisedu/%s'%(APP,APP))
T0=time.time()
def log(m): print('[%.1fs] %s'%(time.time()-T0,m)); sys.stdout.flush()

c=Cpdaily()
assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']), 'login fail'
log('登录 OK')

lst=c.list_attendance(); d=lst.get('datas') or {}
uns=d.get('unSignedTasks') or []
log('未签 %d 已签 %d'%(len(uns),len(d.get('signedTasks') or [])))
if not uns: sys.exit('no unsigned task')
t=uns[0]; INST=t['signInstanceWid']; WID=t.get('signWid')
det=c.api(ATT+'/detailSignInstance',{'signWid':WID,'signInstanceWid':INST})
dd=det.get('datas') or {}; places=dd.get('signPlaceSelected') or []
p=next((x for x in places if x.get('address')=='菏泽职业学院9号楼'), places[0] if places else {})
log('围栏 %s'%p.get('address'))

pol=c.api(ATT+'/getUploadPolicy',{'fileType':1}); pd=pol.get('datas') or {}
photo=''
if pd.get('host') and pd.get('formData'):
    form=dict(pd['formData'])
    with open('myphoto.jpg','rb') as f:
        r=requests.post(pd['host'],data=form,files={'file':('myphoto.jpg',f,'image/jpeg')},
                        verify=False,timeout=30)
    log('OSS HTTP %s'%r.status_code)
    if r.status_code in (200,204): photo=pd['host'].rstrip('/')+'/'+form.get('key','')

body={'signInstanceWid':INST,'longitude':p.get('longitude'),'latitude':p.get('latitude'),
      'position':p.get('address'),'isMalposition':0,'abnormalReason':'',
      'signPhotoUrl':photo,'ticket':TICKET,'uaIsCpadaily':True,
      'isNeedExtra':0,'extraFieldItems':[],
      'version':'first_v3','calVersion':'firstv','appVersion':APP}
H={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest',
   'extension':'1','sign':'1','User-Agent':UA}
r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(body),verify=False,timeout=25)
log('submitSign -> %s'%r.text[:400])

time.sleep(2)
lst2=c.list_attendance(); d2=lst2.get('datas') or {}
log('复核: 未签 %d 已签 %d'%(len(d2.get('unSignedTasks') or []),len(d2.get('signedTasks') or [])))
sg=d2.get('signedTasks') or []
if sg: log('已签: %s'%json.dumps(sg[0],ensure_ascii=False)[:400])
