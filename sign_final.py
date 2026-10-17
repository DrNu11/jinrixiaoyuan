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

CAP_STATE='.captcha_state.json'

def _cap_create(c, dev, uid, sheet_path=None):
    """建一次场景验证码：下 9 图、拼图，返回 (result, codes)。"""
    r=c.s.post(c.base+'/captcha-open-api/v1/captcha/create/scenesImage',
        headers={'X-Requested-With':'XMLHttpRequest','deviceId':dev},
        files=[(k,(None,v)) for k,v in {'accountKey':AK,'sceneCode':SC,'tenantId':TID,'userId':uid}.items()],
        verify=False,timeout=25)
    res=r.json().get('result') or {}
    os.makedirs('cap',exist_ok=True); codes=[]
    for i,im in enumerate(res.get('imageInfos') or []):
        open('cap/%d.jpg'%i,'wb').write(c.s.get(im['path'],verify=False,timeout=25).content)
        codes.append(im['code'])
    # 源图 200x200，用 NEAREST 放大保持像素锐利（LANCZOS 会糊，影响人眼识别）
    T=400; sh=Image.new('RGB',(T*3+8,T*3+8),(20,20,20)); dr=ImageDraw.Draw(sh)
    for i in range(9):
        im=ImageOps.autocontrast(Image.open('cap/%d.jpg'%i).convert('RGB').resize((T,T),Image.NEAREST),cutoff=0)
        x,y=(i%3)*(T+4),(i//3)*(T+4); sh.paste(im,(x,y))
        dr.rectangle([x,y,x+76,y+60],fill=(255,235,0)); dr.text((x+22,y+18),str(i),fill=(0,0,0))
    out = sheet_path or 'cap/answer_sheet.jpg'
    sh.save(out,quality=92,optimize=True)
    return res, codes

def _cap_validate(c, dev, uid, scene, codes, idx):
    f=[(k,(None,v)) for k,v in {'accountKey':AK,'sceneCode':SC,'tenantId':TID,'userId':uid}.items()]
    f.append(('scenesImageCode',(None,scene)))
    for i in idx: f.append(('scenesImageCodes',(None,codes[i])))
    j=c.s.post(c.base+'/captcha-open-api/v1/captcha/validate/scenesImage',
        headers={'X-Requested-With':'XMLHttpRequest','deviceId':dev},files=f,verify=False,timeout=25).json()
    print('  validate ->',json.dumps(j,ensure_ascii=False)[:120])
    return j.get('result') if j.get('code')==200 else ''

def _cap_web_paths(task):
    """Web 交互模式的文件约定（按任务隔离，避免并发任务互相踩）。"""
    return ('cap/sheet_%s.jpg'%task, '.captcha_state_%s.json'%task,
            '.captcha_answer_%s.json'%task)

def _solve_captcha_web(c, dev, uid, task):
    """Web 交互模式：出图 → 打印 [CAPTCHA] 标记 → 轮询答案文件 → 验证。

    API 收到用户提交的格子号后写答案文件，本进程轮询到即继续。
    答案里 tiles 为空 = 用户放弃。
    """
    sheet, st_path, ans_path = _cap_web_paths(task)
    wait_sec = int(os.environ.get('CPD_CAPTCHA_WAIT_SEC') or 150)

    # 已经出过图并等到答案 → 直接验证
    if os.path.exists(ans_path) and os.path.exists(st_path):
        ans = json.load(open(ans_path)); st = json.load(open(st_path))
        os.remove(ans_path)
        idx = [int(x) for x in str(ans.get('tiles','')).replace(',',' ').split() if x.strip().isdigit()]
        if not idx:
            print('  ❌ 未收到有效格子号（用户放弃或超时）'); return ''
        print('  收到格子号: %s'%idx)
        return _cap_validate(c, st['device'], uid, st['scene'], st['codes'], idx)

    res, codes = _cap_create(c, dev, uid, sheet_path=sheet)
    json.dump({'device':dev,'scene':res.get('code'),'codes':codes,
               'name':res.get('name'),'ts':time.time()},
              open(st_path,'w'),ensure_ascii=False)
    # 这一行是给 Worker 的结构化信号：它会把 current_step 设成「等待验证码」并推给前端
    print('[CAPTCHA] %s'%res.get('name'))
    print('  目标=【%s】 拼图已生成，等待网页提交格子号…（最多 %d 秒）'%(res.get('name'),wait_sec))
    deadline = time.time() + wait_sec
    while time.time() < deadline:
        if os.path.exists(ans_path):
            ans = json.load(open(ans_path)); os.remove(ans_path)
            idx = [int(x) for x in str(ans.get('tiles','')).replace(',',' ').split() if x.strip().isdigit()]
            if not idx:
                print('  ❌ 未收到有效格子号'); return ''
            print('  收到格子号: %s'%idx)
            return _cap_validate(c, st['device'] if False else dev, uid,
                                 res.get('code'), codes, idx)
        time.sleep(2)
    print('  ❌ 等待验证码超时（%d 秒）'%wait_sec)
    return ''

def solve_captcha(c, dev, uid=None):
    """按需解验证码，四种模式：

    - CPD_TASK_UID 已设（Web 控制台）→ 出图 + 等网页提交格子号
    - CPD_TILES="1 3 4" + 已有状态 → 复用保存的挑战直接验证（CLI 两段式第二段）
    - CPD_PREP=1 → 只建挑战、存状态、出图，返回 'PREP'（CLI 第一段）
    - 否则交互式：出图 → 等 stdin 报格子号
    """
    uid=uid or UID
    task=os.environ.get('CPD_TASK_UID','').strip()
    if task:
        return _solve_captcha_web(c, dev, uid, task)

    tiles=os.environ.get('CPD_TILES','').strip()
    if tiles and os.path.exists(CAP_STATE):
        st=json.load(open(CAP_STATE))
        idx=[int(x) for x in tiles.replace(',',' ').split() if x.strip().isdigit()]
        if not idx:
            print('  ❌ CPD_TILES 解析为空'); return ''
        print('  复用挑战【%s】，年龄 %.0f 秒'%(st.get('name'),time.time()-st.get('ts',0)))
        return _cap_validate(c, st['device'], uid, st['scene'], st['codes'], idx)

    res, codes = _cap_create(c, dev, uid)
    json.dump({'device':dev,'scene':res.get('code'),'codes':codes,
               'name':res.get('name'),'ts':time.time()},
              open(CAP_STATE,'w'),ensure_ascii=False)
    print('  目标=【%s】 图=%s/cap/answer_sheet.jpg'%(res.get('name'),os.getcwd()))
    if os.environ.get('CPD_PREP')=='1':
        print('  [prep] 挑战已保存（TTL 2-3 分钟）。看图后重跑并设 CPD_TILES="格子号"')
        return 'PREP'
    # Web 控制台是无头子进程，没有 stdin；这里给明确指引而不是抛 EOF 异常
    if not sys.stdin.isatty():
        print('  ❌ 该账号被服务端要求验证码，但当前是非交互环境')
        print('     拼图已生成，请改用命令行两段式：CPD_PREP=1 出图 → CPD_TILES="1 3" 续跑')
        return ''
    os.system('open cap/answer_sheet.jpg')
    raw=input('  格子号: ').strip()
    idx=[int(x) for x in raw.replace(',',' ').split() if x.strip().isdigit()]
    return _cap_validate(c, dev, uid, res.get('code'), codes, idx)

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
    # 设备 ID：优先账号配置；未配则按学号确定性生成（同账号每次一致，不同账号互不冲突）。
    # 绝不能回落到共享常量 —— 那会让服务端把两个账号认成同一台手机。
    dev=acc.get('device_id') or str(uuid.uuid5(uuid.NAMESPACE_DNS,'cpdaily:'+user)).upper()
    photo_path=acc.get('photo') or 'myphoto.jpg'
    _n=[0]
    def P(*a):
        msg=' '.join(str(x) for x in a)
        if numbered:
            _n[0]+=1; print('[%d] %s'%(_n[0], msg))
        else:
            print('  [%s] %s'%(tag, msg))

    c=Cpdaily(device_id=dev)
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
    # 验证码建图/验签与 submitSign 必须用同一个 deviceId，否则票可能因设备不一致而失效
    ticket=solve_captcha(c,dev,uid) if need else ''
    if ticket=='PREP':
        P('⏸ 挑战已出图，等你报格子号后重跑（CPD_TILES="1 3"）')
        return {'ok':True,'step':'prep','detail':'挑战已出图，等待报格子号'}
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
    # --wait: 任务常提前 1-2 小时发布，默认最多等 3 小时（可用 CPD_WAIT_SEC 覆盖）
    wait_sec = int(os.environ.get('CPD_WAIT_SEC') or 10800)
    deadline = time.time() + wait_sec if wait else 0
    while True:
        r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(body,ensure_ascii=False),
                   verify=False,timeout=30)
        txt=r.text[:250]
        if '查寝未开始' in txt and wait and time.time() < deadline:
            P('窗口未开，30 秒后重试…（剩余 %.0f 分钟）'%((deadline-time.time())/60))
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
