"""查寝全流程自动化
  python sign_auto.py prep            # 建挑战 + 传照片 + 出拼图
  python sign_auto.py go 1 3 4        # 提交验证码 -> 拿 ticket -> submitSign
"""
import json, os, sys, time, uuid, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests
from cpdaily import ATT, Cpdaily
requests.packages.urllib3.disable_warnings()

AK='62de2b14e26afe6487b2587e'; SC='62de32e3e26ac02f3d73f94b'
TID='1020481510696504'; UID=os.environ.get('CPD_USER','20251260291')
PHOTO=os.environ.get('CPD_PHOTO','myphoto.jpg')
FENCE='菏泽职业学院9号楼'
# 真机 UA（从 HAR 抓到的唯一正确版本号）
UA=('Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 '
    '(KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24')
ST='.sign_state.json'

def login():
    c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'登录失败'; return c

def task(c):
    d=(c.list_attendance().get('datas') or {})
    uns=d.get('unSignedTasks') or []
    if not uns: return None,d
    t=uns[0]
    dd=c.api(ATT+'/detailSignInstance',{'signWid':t.get('signWid'),'signInstanceWid':t.get('signInstanceWid')}).get('datas') or {}
    pl=dd.get('signPlaceSelected') or []
    p=next((x for x in pl if x.get('address')==FENCE), pl[0] if pl else {})
    return {'inst':t['signInstanceWid'],'wid':t.get('signWid'),'name':t.get('taskName'),
            'place':p,'isPhoto':dd.get('isPhoto')},d

def upload(c):
    pol=c.api(ATT+'/getUploadPolicy',{'fileType':1}); pd=pol.get('datas') or {}
    if not (pd.get('host') and pd.get('formData')): return ''
    form=dict(pd['formData'])
    with open(PHOTO,'rb') as f:
        r=requests.post(pd['host'],data=form,files={'file':(os.path.basename(PHOTO),f,'image/jpeg')},verify=False,timeout=30)
    return pd['host'].rstrip('/')+'/'+form.get('key','') if r.status_code in (200,204) else ''

def prep():
    c=login(); t,d=task(c)
    if not t: print('!! 当前无未签任务'); print(json.dumps(d,ensure_ascii=False)[:400]); return
    print('任务 = %s  inst=%s'%(t['name'],t['inst']))
    dev=str(uuid.uuid4())
    H={'X-Requested-With':'XMLHttpRequest','deviceId':dev}
    q={'accountKey':AK,'sceneCode':SC,'tenantId':TID,'userId':UID}
    r=c.s.post(c.base+'/captcha-open-api/v1/captcha/create/scenesImage',
               headers=H,files=[(k,(None,v)) for k,v in q.items()],verify=False,timeout=20)
    res=r.json().get('result') or {}
    imgs=res.get('imageInfos') or []
    os.makedirs('cap',exist_ok=True); codes=[]
    for i,im in enumerate(imgs):
        open('cap/%d.jpg'%i,'wb').write(c.s.get(im['path'],verify=False,timeout=20).content)
        codes.append(im['code'])
    from PIL import Image, ImageDraw, ImageOps
    T=260; sh=Image.new('RGB',(T*3+8,T*3+8),(20,20,20)); dr=ImageDraw.Draw(sh)
    for i in range(9):
        im=ImageOps.autocontrast(Image.open('cap/%d.jpg'%i).convert('RGB').resize((T,T),Image.LANCZOS),cutoff=0)
        x,y=(i%3)*(T+4),(i//3)*(T+4); sh.paste(im,(x,y))
        dr.rectangle([x,y,x+64,y+52],fill=(255,235,0)); dr.text((x+18,y+14),str(i),fill=(0,0,0))
    sh.save('cap/answer_sheet.jpg',quality=80,optimize=True)
    photo=upload(c)
    json.dump({'inst':t['inst'],'wid':t['wid'],'place':t['place'],'photo':photo,
               'device':dev,'scene':res.get('code'),'name':res.get('name'),'codes':codes,'ts':time.time()},
              open(ST,'w'),ensure_ascii=False,indent=1)
    print('目标 = %s'%res.get('name'))
    print('拼图 = %s/cap/answer_sheet.jpg'%os.getcwd())
    print('照片 = %s'%('已上传' if photo else '未上传'))
    os.system('open cap/answer_sheet.jpg')

def go(idx):
    c=login(); s=json.load(open(ST))
    age=time.time()-s.get('ts',0)
    print('挑战年龄 %.0f 秒（>150 秒基本必过期）'%age)
    q={'accountKey':AK,'sceneCode':SC,'tenantId':TID,'userId':UID}
    H={'X-Requested-With':'XMLHttpRequest','deviceId':s['device']}
    f=[(k,(None,v)) for k,v in q.items()]+[('scenesImageCode',(None,s['scene']))]
    for i in idx: f.append(('scenesImageCodes',(None,s['codes'][i])))
    r=c.s.post(c.base+'/captcha-open-api/v1/captcha/validate/scenesImage',headers=H,files=f,verify=False,timeout=20)
    j=r.json(); print('validate -> %s'%json.dumps(j,ensure_ascii=False)[:200])
    if j.get('code')!=200: print('!! 验证码未过，重跑 prep'); return
    ticket=j['result']
    p=s['place']
    body={'signInstanceWid':s['inst'],'longitude':p.get('longitude'),'latitude':p.get('latitude'),
          'position':p.get('address'),'isMalposition':0,'abnormalReason':'',
          'signPhotoUrl':s['photo'],'ticket':ticket,'uaIsCpadaily':False,'isNeedExtra':0,'extraFieldItems':[]}
    H2={'Content-Type':'application/json;charset=utf-8','X-Requested-With':'XMLHttpRequest',
        'User-Agent':UA,'extension':'1','sign':'1'}
    r2=c.s.post(ATT+'/submitSign',headers=H2,data=json.dumps(body),verify=False,timeout=25)
    print('submitSign -> %s'%r2.text[:300])
    time.sleep(2)
    d=(c.list_attendance().get('datas') or {})
    print('复核: 未签 %d 已签 %d'%(len(d.get('unSignedTasks') or []),len(d.get('signedTasks') or [])))

if __name__=='__main__':
    a=sys.argv[1:]
    if not a or a[0]=='prep': prep()
    elif a[0]=='go': go([int(x) for x in a[1:]])
    else: print(__doc__)
