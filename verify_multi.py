"""全链路验证（跳过 submitSign）：用真机抓包里的实例数据走一遍所有代码路径"""
import json,os,sys,base64
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from cpdaily import ATT, Cpdaily
import sign_final as sf

# 用真机抓到的实例 153407 的真实围栏数据
OLD_INST='153407'
print('%-10s %-6s %-8s %-10s %-8s %s'%('账号','登录','详情','照片上传','验证码','bodyString'))
print('-'*88)
for acc in json.load(open('accounts.json',encoding='utf-8')):
    tag=acc['label']; out=[tag]
    c=Cpdaily()
    ok=c.login(acc['user'],acc['password']); out.append('✅' if ok else '❌')
    if not ok: print('%-10s %-6s'%(tag,'❌')); continue
    dd=c.api(ATT+'/detailSignInstance',{'signWid':'200514650','signInstanceWid':OLD_INST}).get('datas') or {}
    out.append('✅' if dd.get('signPlaceSelected') else '❌')
    pl=dd.get('signPlaceSelected') or []
    p=next((x for x in pl if x.get('address')==sf.FENCE), pl[0] if pl else {})
    ph=sf.upload_photo(c, acc['photo']) if dd.get('isPhoto')==1 else ''
    out.append('✅' if ph else ('n/a' if dd.get('isPhoto')!=1 else '❌'))
    cv=(c.api(ATT+'/checkValidation',{'deviceId':acc.get('device_id') or sf.DEVICE_ID,'qrUuid':''}).get('datas') or {})
    out.append('需要' if cv.get('validation') else '不需要')
    form={'longitude':float(p['longitude']),'latitude':float(p['latitude']),'isMalposition':0,
          'abnormalReason':'','signPhotoUrl':ph,'position':p.get('address',''),'ticket':'',
          'uaIsCpadaily':True,'signInstanceWid':OLD_INST}
    bs=sf.enc_body(form)
    out.append('%d 字节 前缀 %s…'%(len(bs),bs[:22]))
    print('%-10s %-6s %-8s %-10s %-8s %s'%tuple(out))
    # 闭环：解密回来核对
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import unpad
    back=json.loads(unpad(AES.new(sf.AES_KEY,AES.MODE_CBC,sf.AES_IV).decrypt(base64.b64decode(bs)),16).decode())
    print('           ↳ 解密闭环: %s  字段=%s'%('✅' if back==form else '❌', list(back.keys())))
