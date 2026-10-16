"""查寝一键签到 —— 登录 → 上传照片 → 验证码 → validate → submitSign

窗口内只需一条命令，唯一人工步骤：看图报格子号。

用法:
    CPD_USER=学号 CPD_PASS=密码 .venv/bin/python auto_sign.py

设计要点（全部经实测确认）:
  1. submitSign 的「版本门」由 body 的 `uaIsCpadaily` 单独触发：
     true → code 4 版本过低；false → 放行到业务校验。故默认发 false。
  2. 验证码挑战 TTL 仅 2–3 分钟 → 建图后必须立刻作答，本脚本内联提示。
  3. ticket 来自 validate 的 result，原样放进 submitSign body。
"""
import json, os, sys, time, uuid
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
from PIL import Image, ImageDraw

# checkValidation 服务端下发的固定凭据（该账号/租户实测值）
AK = '62de2b14e26afe6487b2587e'
SC = '62de32e3e26ac02f3d73f94b'
TID = '1020481510696504'
UID = '20251260291'
OUT = 'cap'

T0 = time.time()
def log(m):
    print('[%.1fs] %s' % (time.time() - T0, m)); sys.stdout.flush()


def upload_photo(c, path='myphoto.jpg'):
    """上传照片到 OSS，返回可提交的 URL"""
    pol = c.api(ATT + '/getUploadPolicy', {'fileType': 1})
    pd = pol.get('datas') or {}
    if not (pd.get('formData') and pd.get('host')):
        raise RuntimeError('getUploadPolicy 无 formData: %s' % json.dumps(pol, ensure_ascii=False)[:200])
    form = dict(pd['formData'])
    with open(path, 'rb') as f:
        r = requests.post(pd['host'], data=form,
                          files={'file': (os.path.basename(path), f, 'image/jpeg')},
                          verify=False, timeout=30)
    if r.status_code not in (200, 204):
        raise RuntimeError('OSS 上传失败 HTTP %s' % r.status_code)
    return pd['host'].rstrip('/') + '/' + form.get('key', '')


def new_challenge(c, device):
    """建挑战 + 下载 9 图 + 生成标注拼图，返回 (scene, name, codes)"""
    base = {'accountKey': AK, 'sceneCode': SC, 'tenantId': TID, 'userId': UID}
    H = {'X-Requested-With': 'XMLHttpRequest', 'deviceId': device}
    r = c.s.post(c.base + '/captcha-open-api/v1/captcha/create/scenesImage',
                 headers=H, files=[(k, (None, v)) for k, v in base.items()],
                 verify=False, timeout=20)
    res = r.json().get('result') or {}
    scene, name, imgs = res.get('code'), res.get('name'), res.get('imageInfos') or []
    os.makedirs(OUT, exist_ok=True)
    codes, paths = [], []
    for i, im in enumerate(imgs):
        ir = c.s.get(im['path'], verify=False, timeout=20)
        p = '%s/%d.jpg' % (OUT, i)
        open(p, 'wb').write(ir.content)
        paths.append(p)
        codes.append(im['code'])
    tile = Image.open(paths[0]).size[0]
    if tile < 200:
        tile *= 2
    sheet = Image.new('RGB', (tile * 3, tile * 3), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    for i, p in enumerate(paths):
        sheet.paste(Image.open(p).resize((tile, tile)), ((i % 3) * tile, (i // 3) * tile))
        x, y = (i % 3) * tile, (i // 3) * tile
        d.rectangle([x, y, x + tile - 1, y + tile - 1], outline=(255, 0, 0), width=2)
        d.rectangle([x, y, x + 26, y + 22], fill=(255, 255, 0))
        d.text((x + 8, y + 5), str(i), fill=(0, 0, 0))
    sheet.save(OUT + '/answer_sheet.jpg', quality=92)
    json.dump({'device': device, 'scene': scene, 'name': name, 'codes': codes},
              open(OUT + '/meta.json', 'w'), ensure_ascii=False, indent=1)
    return scene, name, codes


def validate(c, device, scene, codes, idx):
    """提交选中的图块，返回 ticket（成功）或 None"""
    base = {'accountKey': AK, 'sceneCode': SC, 'tenantId': TID, 'userId': UID}
    H = {'X-Requested-With': 'XMLHttpRequest', 'deviceId': device}
    f = [(k, (None, v)) for k, v in base.items()]
    f.append(('scenesImageCode', (None, scene)))
    for i in idx:
        f.append(('scenesImageCodes', (None, codes[i])))
    r = c.s.post(c.base + '/captcha-open-api/v1/captcha/validate/scenesImage',
                 headers=H, files=f, verify=False, timeout=20)
    j = r.json()
    log('validate -> %s' % json.dumps(j, ensure_ascii=False)[:200])
    return j.get('result') if j.get('code') == 200 else None


def submit(c, inst, lon, lat, position, photo_url, ticket, ua_is_cpadaily=False):
    """前端原始 body 形状 + extension/sign 头"""
    body = {'longitude': float(lon), 'latitude': float(lat), 'isMalposition': 0,
            'abnormalReason': '', 'signPhotoUrl': photo_url, 'position': position,
            'ticket': ticket or '', 'uaIsCpadaily': ua_is_cpadaily,
            'signInstanceWid': inst}
    H = {'extension': '1', 'sign': '1',
         'Content-Type': 'application/json;charset=utf-8',
         'X-Requested-With': 'XMLHttpRequest',
         'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) '
                       'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
                       'cpdaily/9.9.24 wisedu/9.9.24'}
    r = c.s.post(ATT + '/submitSign', headers=H, data=json.dumps(body),
                 verify=False, timeout=20)
    return r.text[:400]


def main():
    c = Cpdaily()
    assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']), 'login failed'
    log('登录 OK')

    d = (c.list_attendance().get('datas') or {})
    uns = d.get('unSignedTasks') or []
    if not uns:
        log('无未签任务（已签 %d）' % len(d.get('signedTasks') or [])); return
    t = uns[0]
    INST, WID = t['signInstanceWid'], t['signWid']
    dd = c.api(ATT + '/detailSignInstance', {'signWid': WID, 'signInstanceWid': INST}).get('datas') or {}
    places = dd.get('signPlaceSelected') or []
    p = places[0]
    log('任务=%s isPhoto=%s isFaceIdentify=%s 围栏=%s' % (
        t.get('taskName'), dd.get('isPhoto'), dd.get('isFaceIdentify'), p.get('address')))

    photo_url = upload_photo(c, os.environ.get('CPD_PHOTO', 'myphoto.jpg')) if dd.get('isPhoto') == 1 else ''
    log('photo_url=%s' % (photo_url[:80] or '(无需照片)'))

    cv = c.api(ATT + '/checkValidation', {'deviceId': str(uuid.uuid4()), 'qrUuid': dd.get('qrUuid') or ''})
    log('checkValidation.validation=%s' % ((cv.get('datas') or {}).get('validation')))

    # --- 验证码：建图 → 人看 → 提交（TTL 2–3 分钟，必须快） ---
    device = str(uuid.uuid4())
    ticket = ''
    for attempt in range(3):
        scene, name, codes = new_challenge(c, device)
        log('挑战目标 = 【%s】  拼图 = %s/answer_sheet.jpg' % (name, OUT))
        print('\n>>> 请打开 %s/answer_sheet.jpg，输入包含【%s】的格子号（0-8，空格分隔）：'
              % (OUT, name))
        try:
            raw = input('格子号: ').strip()
        except EOFError:
            print('（非交互环境，跳过验证码）'); break
        idx = [int(x) for x in raw.replace(',', ' ').split() if x.strip().isdigit()]
        if not idx:
            log('未选择，重试'); device = str(uuid.uuid4()); continue
        ticket = validate(c, device, scene, codes, idx)
        if ticket:
            log('✅ ticket = %s' % ticket); break
        log('❌ 验证失败，换 deviceId 重试'); device = str(uuid.uuid4())

    # --- 提交 ---
    log('提交 submitSign（uaIsCpadaily=false）...')
    out = submit(c, INST, p['longitude'], p['latitude'], p['address'], photo_url, ticket)
    log('响应: %s' % out)
    if '"code":"4"' in out or '"code":4' in out:
        log('命中版本门，改用 uaIsCpadaily=true 再试')
        log('响应: %s' % submit(c, INST, p['longitude'], p['latitude'], p['address'],
                                photo_url, ticket, True))


if __name__ == '__main__':
    main()
