"""不依赖任务：建挑战 -> 人看图 -> validate 拿 ticket -> 用 ticket 打 submitSign"""
import json,os,sys,time,uuid
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
from PIL import Image, ImageDraw, ImageOps
AK='62de2b14e26afe6487b2587e'; SC='62de32e3e26ac02f3d73f94b'
TID='1020481510696504'; UID='20251260291'
UA=('Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 '
    '(KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24')
ST='.ticket_state.json'

def prep():
    c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
    dev=str(uuid.uuid4())
    H={'X-Requested-With':'XMLHttpRequest','deviceId':dev}
    q={'accountKey':AK,'sceneCode':SC,'tenantId':TID,'userId':UID}
    r=c.s.post(c.base+'/captcha-open-api/v1/captcha/create/scenesImage',
               headers=H,files=[(k,(None,v)) for k,v in q.items()],verify=False,timeout=20)
    res=r.json().get('result') or {}
    os.makedirs('cap',exist_ok=True); codes=[]
    for i,im in enumerate(res.get('imageInfos') or []):
        open('cap/%d.jpg'%i,'wb').write(c.s.get(im['path'],verify=False,timeout=20).content)
        codes.append(im['code'])
    T=300; sh=Image.new('RGB',(T*3+8,T*3+8),(20,20,20)); dr=ImageDraw.Draw(sh)
    for i in range(9):
        im=ImageOps.autocontrast(Image.open('cap/%d.jpg'%i).convert('RGB').resize((T,T),Image.LANCZOS),cutoff=0)
        x,y=(i%3)*(T+4),(i//3)*(T+4); sh.paste(im,(x,y))
        dr.rectangle([x,y,x+64,y+52],fill=(255,235,0)); dr.text((x+18,y+14),str(i),fill=(0,0,0))
    sh.save('cap/answer_sheet.jpg',quality=88,optimize=True)
    json.dump({'device':dev,'scene':res.get('code'),'name':res.get('name'),'codes':codes,'ts':time.time()},
              open(ST,'w'),ensure_ascii=False,indent=1)
    print('目标 = %s'%res.get('name')); print('图 = %s/cap/answer_sheet.jpg'%os.getcwd())
    os.system('open cap/answer_sheet.jpg')

def go(idx):
    c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
    s=json.load(open(ST)); print('挑战年龄 %.0f 秒'%(time.time()-s['ts']))
    q={'accountKey':AK,'sceneCode':SC,'tenantId':TID,'userId':UID}
    H={'X-Requested-With':'XMLHttpRequest','deviceId':s['device']}
    f=[(k,(None,v)) for k,v in q.items()]+[('scenesImageCode',(None,s['scene']))]
    for i in idx: f.append(('scenesImageCodes',(None,s['codes'][i])))
    r=c.s.post(c.base+'/captcha-open-api/v1/captcha/validate/scenesImage',headers=H,files=f,verify=False,timeout=20)
    j=r.json(); print('validate -> %s'%json.dumps(j,ensure_ascii=False)[:200])
    if j.get('code')!=200: print('!! 未过'); return
    ticket=j['result']
    OLD='152635'   # 10-08 未签，窗口已关
    dd=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':OLD}).get('datas') or {}
    pl=dd.get('signPlaceSelected') or [{}]
    p=next((x for x in pl if x.get('address')=='菏泽职业学院9号楼'), pl[0])
    body={'signInstanceWid':OLD,'longitude':p.get('longitude'),'latitude':p.get('latitude'),
          'position':p.get('address'),'isMalposition':0,'abnormalReason':'','signPhotoUrl':'',
          'ticket':ticket,'uaIsCpadaily':False,'isNeedExtra':0,'extraFieldItems':[]}
    H2={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest',
        'User-Agent':UA,'extension':'1','sign':'1'}
    print('\n--- 老实例(10-08 未签/窗口已关) 对照 ---')
    for nm,tk in [('空 ticket',''), ('真 ticket', ticket)]:
        b=dict(body); b['ticket']=tk
        rr=c.s.post(ATT+'/submitSign',headers=H2,data=json.dumps(b),verify=False,timeout=20)
        print('%-10s -> %s'%(nm, rr.text[:220]))

if __name__=='__main__':
    a=sys.argv[1:]
    if not a or a[0]=='prep': prep()
    else: go([int(x) for x in a])
