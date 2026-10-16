"""今日校园 查寝自动签到 —— 全自动，无需人工识图（2026-10-14 实测验证）

  python sign_final.py          # 全自动签到
  python sign_final.py --dry    # 只打印将提交的内容，不提交

协议要点（9.9.24）：
  bodyString = base64(AES-128-CBC-PKCS7(json(内层表单), key="hru89rwr87Nthifa"))
  IV = 01..09 01..07 ；外层 version=first_v4 / calVersion=firstv
  验证码按需：checkValidation.validation == false 时不需要
"""
import base64, json, os, sys, time, hashlib, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests
from cpdaily import ATT, Cpdaily
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
from PIL import Image, ImageDraw, ImageOps
requests.packages.urllib3.disable_warnings()

AK='62de2b14e26afe6487b2587e'; SC='62de32e3e26ac02f3d73f94b'
TID='1020481510696504'; UID='20251260291'
AES_KEY=b'hru89rwr87Nthifa'
AES_IV=bytes(range(1,10))+bytes(range(1,8))
DEVICE_ID='FD6606AE-0609-430C-A4B1-303B088C637A'    # 真机 deviceId（账号已绑定）
UA=('Mozilla/5.0 (iPhone; CPU iPhone OS 27_0 like Mac OS X) AppleWebKit/605.1.15 '
    '(KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24')
ST='.final_state.json'

def enc_body(form):
    return base64.b64encode(AES.new(AES_KEY,AES.MODE_CBC,AES_IV)
        .encrypt(pad(json.dumps(form,ensure_ascii=False).encode('utf-8'),16))).decode()

def calc_sign(form, body_string):
    return hashlib.md5((''.join(sorted(str(v) for v in form.values()))+body_string
                        +AES_KEY.decode()).encode()).hexdigest()

def login():
    c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'登录失败'; return c

def upload_photo(c, path='myphoto.jpg'):
    """三步：getUploadPolicy -> OSS 上传 -> previewAttachment 换签名 URL"""
    pd=(c.api(ATT+'/getUploadPolicy',{'fileType':1}).get('datas') or {})
    host=pd.get('host'); key=pd.get('fileName') or ''
    if not (host and key): return ''
    key+='.png'
    form=dict(pd.get('formData') or {}); form['key']=key
    with open(path,'rb') as f:
        r=requests.post(host,data=form,files={'file':('myphoto.jpg',f,'image/jpeg')},
                        verify=False,timeout=60)
    if r.status_code not in (200,204):
        print('  OSS 上传失败 %s %s'%(r.status_code,r.text[:120])); return ''
    return c.api(ATT+'/previewAttachment',{'ossKey':key}).get('datas') or ''

def solve_captcha(c, dev):
    """仅当 checkValidation.validation==true 时才走（人工报格子号）"""
    r=c.s.post(c.base+'/captcha-open-api/v1/captcha/create/scenesImage',
        headers={'X-Requested-With':'XMLHttpRequest','deviceId':dev},
        files=[(k,(None,v)) for k,v in {'accountKey':AK,'sceneCode':SC,'tenantId':TID,'userId':UID}.items()],
        verify=False,timeout=25)
    res=r.json().get('result') or {}
    os.makedirs('cap',exist_ok=True); codes=[]
    for i,im in enumerate(res.get('imageInfos') or []):
        open('cap/%d.jpg'%i,'wb').write(c.s.get(im['path'],verify=False,timeout=25).content)
        codes.append(im['code'])
    T=300; sh=Image.new('RGB',(T*3+8,T*3+8),(20,20,20)); dr=ImageDraw.Draw(sh)
    for i in range(9):
        im=ImageOps.autocontrast(Image.open('cap/%d.jpg'%i).convert('RGB').resize((T,T),Image.LANCZOS),cutoff=0)
        x,y=(i%3)*(T+4),(i//3)*(T+4); sh.paste(im,(x,y))
        dr.rectangle([x,y,x+64,y+52],fill=(255,235,0)); dr.text((x+18,y+14),str(i),fill=(0,0,0))
    sh.save('cap/answer_sheet.jpg',quality=88,optimize=True)
    print('  目标=【%s】 图=%s/cap/answer_sheet.jpg'%(res.get('name'),os.getcwd()))
    os.system('open cap/answer_sheet.jpg')
    raw=input('  格子号: ').strip()
    idx=[int(x) for x in raw.replace(',',' ').split() if x.strip().isdigit()]
    f=[(k,(None,v)) for k,v in {'accountKey':AK,'sceneCode':SC,'tenantId':TID,'userId':UID}.items()]
    f.append(('scenesImageCode',(None,res.get('code'))))
    for i in idx: f.append(('scenesImageCodes',(None,codes[i])))
    j=c.s.post(c.base+'/captcha-open-api/v1/captcha/validate/scenesImage',
        headers={'X-Requested-With':'XMLHttpRequest','deviceId':dev},files=f,verify=False,timeout=25).json()
    print('  validate ->',json.dumps(j,ensure_ascii=False)[:120])
    return j.get('result') if j.get('code')==200 else ''

def run(dry=False):
    c=login(); print('[1] 登录 OK')
    d=(c.list_attendance().get('datas') or {})
    uns=d.get('unSignedTasks') or []
    if not uns:
        print('[!] 无未签任务（已签 %d）'%len(d.get('signedTasks') or [])); return
    t=uns[0]; INST=t['signInstanceWid']
    print('[2] 任务=%s inst=%s'%(t.get('taskName'),INST))
    dd=c.api(ATT+'/detailSignInstance',{'signWid':t.get('signWid'),'signInstanceWid':INST}).get('datas') or {}
    pl=dd.get('signPlaceSelected') or []
    p=next((x for x in pl if x.get('address')=='菏泽职业学院9号楼'), pl[0] if pl else {})
    # 允许用环境变量覆盖位置：真机发的是设备反地理编码地址，不是围栏名
    if os.environ.get('CPD_POSITION'): p['address']=os.environ['CPD_POSITION']
    if os.environ.get('CPD_LON'):      p['longitude']=os.environ['CPD_LON']
    if os.environ.get('CPD_LAT'):      p['latitude']=os.environ['CPD_LAT']
    print('[3] 位置=%s isPhoto=%s isFaceIdentify=%s'%(p.get('address'),dd.get('isPhoto'),dd.get('isFaceIdentify')))
    photo=upload_photo(c) if dd.get('isPhoto')==1 else ''
    print('[4] 照片=%s'%(photo[:90] or '(无需)'))
    cv=(c.api(ATT+'/checkValidation',{'deviceId':DEVICE_ID,'qrUuid':''}).get('datas') or {})
    need=bool(cv.get('validation'))
    print('[5] checkValidation -> 需要验证码=%s'%need)
    ticket=solve_captcha(c,str(uuid.uuid4())) if need else ''
    form={'longitude':float(p['longitude']),'latitude':float(p['latitude']),
          'isMalposition':0,'abnormalReason':'','signPhotoUrl':photo,
          'position':p.get('address',''),'ticket':ticket,'uaIsCpadaily':True,
          'signInstanceWid':INST}
    bs=enc_body(form)
    body={'lon':str(p['longitude']),'lat':str(p['latitude']),'version':'first_v4',
          'calVersion':'firstv','bodyString':bs,'deviceId':DEVICE_ID,'userId':UID,
          'systemName':'iOS','systemVersion':'27.0','appVersion':'9.9.24',
          'model':'iPhone19,7','sign':calc_sign(form,bs)}
    print('[6] 内层表单:',json.dumps(form,ensure_ascii=False)[:200])
    if dry: print('[dry] 未提交'); return
    H={'Content-Type':'application/json','User-Agent':UA,'Accept':'*/*',
       'Accept-Language':'zh-Hans-CN','CpdailyClientType':'CPDAILY','CpdailyStandAlone':'0',
       'deviceType':'2','CacheTimeValue':'0','tenantId':TID}
    r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(body,ensure_ascii=False),
               verify=False,timeout=30)
    print('[7] submitSign ->',r.text[:250])
    time.sleep(2)
    d2=(c.list_attendance().get('datas') or {})
    print('[8] 复核: 未签 %d / 已签 %d'%(len(d2.get('unSignedTasks') or []),len(d2.get('signedTasks') or [])))

if __name__=='__main__':
    run(dry='--dry' in sys.argv)
