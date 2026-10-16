import json,os,sys,hashlib,urllib.parse
sys.path.insert(0,'.')
from cpdaily import ATT, Cpdaily
from core import aes_encrypt, des_encrypt, md5
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
s=json.load(open('.sign_state.json'))
INST='153407'; WID='200514650'
dd=c.api(ATT+'/detailSignInstance',{'signWid':WID,'signInstanceWid':INST}).get('datas') or {}
p=dd['signPlaceSelected'][4]   # 菏泽职业学院9号楼
lon=str(p['longitude']); lat=str(p['latitude'])
form={'signInstanceWid':INST,'signPhotoUrl':s['photo'],'longitude':lon,'latitude':lat,
      'isMalposition':0,'abnormalReason':'','position':p['address'],
      'uaIsCpadaily':False,'signVersion':'1.0.0','ticket':s.get('ticket','')}
ext={'lon':lon,'model':'iPhone19,7','appVersion':'9.9.24','systemVersion':'27.0',
     'userId':os.environ['CPD_USER'],'systemName':'iOS','lat':lat,
     'deviceId':s.get('device','FD6606AE-0609-430C-A4B1-303B088C637A')}
bs=aes_encrypt(json.dumps(form))
sf=dict(form); sf['bodyString']=bs
data={'version':'first_v3','calVersion':'firstv','bodyString':bs,
      'sign':md5(urllib.parse.urlencode(sf)+'&'+'abcdfe0987612345')}
data.update(ext)
H={'User-Agent':'Mozilla/5.0 (iPhone; CPU iPhone OS 27_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24',
   'CpdailyStandAlone':'0','extension':'1',
   'Cpdaily-Extension':des_encrypt(json.dumps(ext)),
   'Content-Type':'application/json; charset=utf-8','Accept-Encoding':'gzip','Connection':'Keep-Alive'}
r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(data),verify=False,timeout=20)
print('经典方案 uaIsCpadaily=False (first_v3) ->')
print('  ', r.text[:250])
# 再试 first_v4
data['version']='first_v4'
r2=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(data),verify=False,timeout=20)
print('同上但 version=first_v4 ->')
print('  ', r2.text[:250])
