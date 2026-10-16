import json,os,sys
sys.path.insert(0,'.')
from cpdaily import ATT, Cpdaily
UA=('Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 '
    '(KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24')
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
s=json.load(open('.sign_state.json'))
INST='153407'
dd=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':INST}).get('datas') or {}
p=dd['signPlaceSelected'][0]
H={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest',
   'User-Agent':UA,'extension':'1','sign':'1'}
base={'signInstanceWid':INST,'longitude':p['longitude'],'latitude':p['latitude'],
      'position':p['address'],'isMalposition':0,'abnormalReason':'',
      'signPhotoUrl':s['photo'],'ticket':s.get('ticket',''),'uaIsCpadaily':False,
      'isNeedExtra':0,'extraFieldItems':[]}
def post(name,body):
    r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(body),verify=False,timeout=20)
    print('%-36s -> %s'%(name,r.text[:160]))
post('原样', base)
b=dict(base); b['signPhotoUrl']=''; post('照片置空', b)
b=dict(base); b.pop('uaIsCpadaily'); post('去掉 uaIsCpadaily', b)
b=dict(base); b['uaIsCpadaily']=None; post('uaIsCpadaily=null', b)
b=dict(base); b['isFaceIdentify']=1; post('+isFaceIdentify=1', b)
b=dict(base); b['signType']=dd.get('signType'); b['signMode']=dd.get('signMode'); post('+signType/signMode', b)
b=dict(base); b['isLate']=0; b['supplyFlag']=dd.get('supplyFlag'); post('+isLate/supplyFlag', b)
