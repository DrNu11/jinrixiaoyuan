"""PicCheck 挑战：新建 + 下载 9 图 + 生成 contact sheet"""
import json, os, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cpdaily import Cpdaily
from PIL import Image, ImageDraw

AK = '62de2b14e26afe6487b2587e'
SC = '62de32e3e26ac02f3d73f94b'
TID = '1020481510696504'
UID = '20251260291'
OUT = 'cap'


def new_challenge(c, device=None):
    dev = device or str(uuid.uuid4())
    base = {'accountKey': AK, 'sceneCode': SC, 'tenantId': TID, 'userId': UID}
    H = {'X-Requested-With': 'XMLHttpRequest', 'deviceId': dev}
    r = c.s.post(c.base + '/captcha-open-api/v1/captcha/create/scenesImage',
                 headers=H, files=[(k, (None, v)) for k, v in base.items()],
                 verify=False, timeout=20)
    return dev, (r.json().get('result') or {})


def main():
    c = Cpdaily()
    assert c.login(os.environ['CPD_USER'], os.environ['CPD_PASS']), 'login failed'
    dev, res = new_challenge(c)
    scene, name = res.get('code'), res.get('name')
    imgs = res.get('imageInfos') or []
    os.makedirs(OUT, exist_ok=True)
    codes, paths = [], []
    for i, im in enumerate(imgs):
        ir = c.s.get(im['path'], verify=False, timeout=20)
        p = '%s/%d.jpg' % (OUT, i)
        open(p, 'wb').write(ir.content)
        paths.append(p)
        codes.append(im['code'])
    tile = Image.open(paths[0]).size[0]
    scale = 2 if tile < 200 else 1
    tile *= scale
    sheet = Image.new('RGB', (tile * 3, tile * 3), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    for i, p in enumerate(paths):
        im = Image.open(p).resize((tile, tile))
        x, y = (i % 3) * tile, (i // 3) * tile
        sheet.paste(im, (x, y))
        d.rectangle([x, y, x + tile - 1, y + tile - 1], outline=(255, 0, 0), width=2)
        d.rectangle([x, y, x + 26, y + 22], fill=(255, 255, 0))
        d.text((x + 8, y + 5), str(i), fill=(0, 0, 0))
    sheet.save(OUT + '/sheet.png')
    json.dump({'device': dev, 'scene': scene, 'name': name, 'codes': codes},
              open(OUT + '/meta.json', 'w'), ensure_ascii=False, indent=1)
    print('目标 =', name)
    print('scene =', scene)
    print('device =', dev)
    print('sheet =', OUT + '/sheet.png')


if __name__ == '__main__':
    main()
