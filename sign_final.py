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

def solve_captcha(c, dev, uid=None):
    """仅当 checkValidation.validation==true 时才走（人工报格子号）"""
    uid=uid or UID
    r=c.s.post(c.base+'/captcha-open-api/v1/captcha/create/scenesImage',
        headers={'X-Requested-With':'XMLHttpRequest','deviceId':dev},
        files=[(k,(None,v)) for k,v in {'accountKey':AK,'sceneCode':SC,'tenantId':TID,'userId':uid}.items()],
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
    # Web 控制台是无头子进程，没有 stdin；这里给明确指引而不是抛 EOF 异常
    if not sys.stdin.isatty():
        print('  ❌ 该账号被服务端要求验证码，但当前是非交互环境（Web 控制台）')
        print('     拼图已生成，请改用命令行人工签到：.venv/bin/python sign_final.py')
        return ''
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

FENCE='菏泽职业学院9号楼'

def sign_one(acc, dry=False, numbered=False, wait=False):
    """给单个账号签到。acc: {user,password,photo,device_id?,label?,position?,lon?,lat?}

    numbered=True 时按 `[N] 消息` 输出（Web 适配器按这个格式解析当前步骤）；
    否则输出 `  [别名] 消息`（批量模式更好读）。
    wait=True 时若服务端回「查寝未开始」，每 30 秒重试直到窗口开启（最多 25 分钟）。

    返回 {'ok':bool,'step':str,'error':str?,'detail':str?}
    """
    user=acc['user']; tag=acc.get('label') or user
    uid=acc.get('uid') or user
    dev=acc.get('device_id') or DEVICE_ID
    photo_path=acc.get('photo') or 'myphoto.jpg'
    _n=[0]
    def P(*a):
        msg=' '.join(str(x) for x in a)
        if numbered:
            _n[0]+=1; print('[%d] %s'%(_n[0], msg))
        else:
            print('  [%s] %s'%(tag, msg))

    c=Cpdaily()
    if not c.login(user, acc['password']):
        P('❌ 登录失败'); return {'ok':False,'step':'login','error':'登录失败'}
    P('登录 OK')
    d=(c.list_attendance().get('datas') or {})
    uns=d.get('unSignedTasks') or []
    if not uns:
        P('无未签任务（已签 %d）'%len(d.get('signedTasks') or []))
        return {'ok':True,'step':'none','detail':'无未签任务'}
    t=uns[0]; INST=t['signInstanceWid']
    P('任务=%s inst=%s'%(t.get('taskName'),INST))
    dd=c.api(ATT+'/detailSignInstance',{'signWid':t.get('signWid'),'signInstanceWid':INST}).get('datas') or {}
    pl=dd.get('signPlaceSelected') or []
    p=next((x for x in pl if x.get('address')==FENCE), pl[0] if pl else {})
    # 位置可用账号配置覆盖：真机发的是反地理编码地址，不是围栏名
    if acc.get('position'): p['address']=acc['position']
    if acc.get('lon'):      p['longitude']=acc['lon']
    if acc.get('lat'):      p['latitude']=acc['lat']
    if not (p.get('longitude') and p.get('latitude')):
        P('❌ 无可用围栏坐标'); return {'ok':False,'step':'place','error':'无围栏坐标'}
    P('位置=%s isPhoto=%s'%(p.get('address'),dd.get('isPhoto')))

    photo=upload_photo(c, photo_path) if dd.get('isPhoto')==1 else ''
    if dd.get('isPhoto')==1 and not photo:
        P('❌ 照片上传失败'); return {'ok':False,'step':'photo','error':'照片上传失败'}
    P('照片 OK')

    cv=(c.api(ATT+'/checkValidation',{'deviceId':dev,'qrUuid':''}).get('datas') or {})
    need=bool(cv.get('validation'))
    P('checkValidation -> 需要验证码=%s'%need)
    ticket=solve_captcha(c,str(uuid.uuid4()),uid) if need else ''
    if need and not ticket:
        P('❌ 该账号被服务端要求验证码，需人工识图')
        P('   请用命令行跑：.venv/bin/python sign_final.py')
        return {'ok':False,'step':'captcha',
                'error':'该账号被服务端要求验证码，需人工识图（用命令行跑 sign_final.py）'}

    form={'longitude':float(p['longitude']),'latitude':float(p['latitude']),
          'isMalposition':0,'abnormalReason':'','signPhotoUrl':photo,
          'position':p.get('address',''),'ticket':ticket,'uaIsCpadaily':True,
          'signInstanceWid':INST}
    bs=enc_body(form)
    body={'lon':str(p['longitude']),'lat':str(p['latitude']),'version':'first_v4',
          'calVersion':'firstv','bodyString':bs,'deviceId':dev,'userId':uid,
          'systemName':'iOS','systemVersion':'27.0','appVersion':'9.9.24',
          'model':'iPhone19,7','sign':calc_sign(form,bs)}
    if dry:
        P('[dry] 未提交'); return {'ok':True,'step':'dry','detail':'演练未提交'}
    H={'Content-Type':'application/json','User-Agent':UA,'Accept':'*/*',
       'Accept-Language':'zh-Hans-CN','CpdailyClientType':'CPDAILY','CpdailyStandAlone':'0',
       'deviceType':'2','CacheTimeValue':'0','tenantId':TID}
    # --wait: 任务已发布但窗口未开时轮询等待，最多等到窗口结束（20 分钟）+ 缓冲
    deadline = time.time() + 1500 if wait else 0
    while True:
        r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(body,ensure_ascii=False),
                   verify=False,timeout=30)
        txt=r.text[:250]
        if '查寝未开始' in txt and wait and time.time() < deadline:
            P('窗口未开，30 秒后重试…')
            time.sleep(30)
            continue
        break
    P('submitSign ->',txt)
    time.sleep(2)
    d2=(c.list_attendance().get('datas') or {})
    n_uns=len(d2.get('unSignedTasks') or []); n_sig=len(d2.get('signedTasks') or [])
    ok=('"code":"0"' in txt) or (n_uns==0 and n_sig>0)
    P('复核: 未签 %d / 已签 %d  → %s'%(n_uns,n_sig,'✅ 成功' if ok else '❌ 未确认'))
    return {'ok':ok,'step':'submit','detail':txt}

def load_accounts():
    """账号来源，优先级从高到低：

    1. 环境变量 CPD_USER/CPD_PASS —— Web 适配器走这条，一次只签一个账号
    2. accounts.json —— CLI 批量模式

    环境变量必须优先：适配器按账号逐条传参，若被 accounts.json 盖掉，
    点「立即签到」会变成给所有人签到。
    """
    if os.environ.get('CPD_USER') and os.environ.get('CPD_PASS'):
        return [{
            'label': os.environ.get('CPD_LABEL') or os.environ['CPD_USER'],
            'user': os.environ['CPD_USER'],
            'password': os.environ['CPD_PASS'],
            'photo': os.environ.get('CPD_PHOTO') or 'myphoto.jpg',
            'device_id': os.environ.get('CPD_DEVICE_ID') or None,
            'position': os.environ.get('CPD_POSITION') or None,
            'lon': os.environ.get('CPD_LON') or None,
            'lat': os.environ.get('CPD_LAT') or None,
        }]
    if os.path.exists('accounts.json'):
        return json.load(open('accounts.json', encoding='utf-8'))
    raise SystemExit('未提供账号：设 CPD_USER/CPD_PASS，或创建 accounts.json')

def run(dry=False, wait=False):
    accs=load_accounts()
    single=len(accs)==1          # 单账号时输出 [N] 行，Web 适配器按这个格式解析步骤
    print('=== 批量签到：%d 个账号 ==='%len(accs))
    res=[]
    for i,a in enumerate(accs,1):
        print('\n--- [%d/%d] %s ---'%(i,len(accs),a.get('label') or a.get('user')))
        try:
            r=sign_one(a,dry=dry,numbered=single,wait=wait)
        except Exception as e:
            r={'ok':False,'step':'exception','error':str(e)[:150]}; print('  ❌ 异常:',r['error'])
        r['label']=a.get('label') or a.get('user'); res.append(r)
    print('\n=== 汇总 ===')
    for r in res:
        print('  %-12s %s  %s'%(r['label'],'✅' if r['ok'] else '❌', r.get('error') or r.get('detail','')))
    print('成功 %d / %d'%(sum(1 for r in res if r['ok']),len(res)))
    # 有失败则以非零码退出，供 Worker 判定任务失败
    return 0 if all(r['ok'] for r in res) else 1

if __name__=='__main__':
    argv=sys.argv[1:]
    sys.exit(run(dry='--dry' in argv, wait='--wait' in argv or os.environ.get('CPD_WAIT')=='1'))
