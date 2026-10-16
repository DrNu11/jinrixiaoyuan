import json,os,sys,base64,hashlib,urllib.parse
sys.path.insert(0,'.')
from cpdaily import ATT, Cpdaily
from Crypto.Cipher import AES, DES
KEY=b'SASEoK4Pa5d4SssO'; IV=bytes(range(1,9))+bytes(range(1,9))
def aes_cbc(txt):
    p=16-len(txt)%16; data=txt.encode()+bytes([p])*p
    return base64.b64encode(AES.new(KEY,AES.MODE_CBC,IV).encrypt(data)).decode()
def des_cbc(txt,key='XCE927=='):
    p=8-len(txt)%8; data=txt.encode()+bytes([p])*p
    return base64.b64encode(DES.new(key.encode(),DES.MODE_CBC,b'\x01\x02\x03\x04\x05\x06\x07\x08').encrypt(data)).decode()
c=Cpdaily(); assert c.login(os.environ['CPD_USER'],os.environ['CPD_PASS']),'x'
INST='153407'; WID='200514650'
dd=c.api(ATT+'/detailSignInstance',{'signWid':WID,'signInstanceWid':INST}).get('datas') or {}
p=dd['signPlaceSelected'][4]
lon=str(p['longitude']); lat=str(p['latitude']); addr=p['address']
form={'signInstanceWid':INST,'signPhotoUrl':'','longitude':lon,'latitude':lat,
      'isMalposition':0,'abnormalReason':'','position':addr,
      'uaIsCpadaily':True,'signVersion':'1.0.0','ticket':''}
bs=aes_cbc(json.dumps(form))
ext={'lon':lon,'model':'iPhone19,7','appVersion':'9.9.24','systemVersion':'27.0',
     'userId':os.environ['CPD_USER'],'systemName':'iOS','lat':lat,'deviceId':'FD6606AE-0609-430C-A4B1-303B088C637A'}
sf=dict(form); sf['bodyString']=bs
data={'version':'first_v4','calVersion':'firstv','bodyString':bs,
      'sign':hashlib.md5((urllib.parse.urlencode(sf)+'&'+KEY.decode()).encode()).hexdigest()}
data.update(ext)
UA='Mozilla/5.0 (iPhone; CPU iPhone OS 27_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 cpdaily/9.9.24 wisedu/9.9.24'
H={'Content-Type':'application/json','User-Agent':UA,'Cpdaily-Extension':des_cbc(json.dumps(ext))}
print('--- 全自生成 (AES-CBC SASEoK4Pa5d4SssO + DES XCE927==) ---')
r=c.s.post(ATT+'/submitSign',headers=H,data=json.dumps(data),verify=False,timeout=20)
print('  ', r.text[:200])
print('   判读: code 4 = 失败 | 2210990000 查寝已结束 = 加密全对(仅超时)')
# 对照: 不加密的 extension 是否也行
H2=dict(H); H2['Cpdaily-Extension']=des_cbc(json.dumps(ext))
r2=c.s.post(ATT+'/submitSign',headers=H2,data=json.dumps(data),verify=False,timeout=20)
print('--- 复现确认 ---'); print('  ', r2.text[:200])
